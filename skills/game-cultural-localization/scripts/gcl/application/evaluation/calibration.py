"""Contrastive critic calibration metrics, blind evaluation orchestration and kappa computation."""

import hashlib
import json
import random
import re
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gcl.application.evaluation.calibration_protocol import (
    PROTOCOL, agreement_summary, opaque_items, order_diagnostic, reverse_sample, weighted_kappa,
)
from gcl.application.tasks.concrete_tasks import pairwise_choices, score_entries
from gcl.application.tasks.prompts import INSTRUCTIONS
from gcl.domain.errors import L10nError
from gcl.domain.evidence import PAIRWISE_MIN, bounded_interval
from gcl.ports.storage import MemoRepository

__layer__ = "application"
__pattern__ = "Application Service and Strategy"
__owns__ = "weighted kappa, contrastive pair splitting, blind seat calibration and summary gates"

NATIVE_MEAN_MIN = 4.5
ROBOT_MEAN_MAX = 3.0
DEFAULT_SEED = 1234
DEFAULT_SHOTS = 6
_LATIN_WORD = re.compile(r"[A-Za-z]{3,}")
SHORT_WORDS = 3


@dataclass(frozen=True, slots=True)
class CriticEvalOptions:
    """Parameter object encapsulating critic calibration inputs and injected factories."""

    pairs: Sequence[dict[str, Any]]
    shots_pairs: Sequence[dict[str, Any]]
    warmup: bool
    seed: int
    pairwise_min: float
    langpack_version: str | None
    system_prompt: str
    warmup_lines: int = 0
    workers: int = 1
    store: Path | None = None
    memo: MemoRepository | None = None
    context: Any = None
    include_unknown: bool = False
    pairwise_fn: Callable[..., Any] | None = None
    score_fn: Callable[..., Any] | None = None
    position_sample: int = 0


def mixed_robot(pair: dict[str, Any]) -> bool:
    """True when robot text kept a quarter or more English source words verbatim."""
    src = {w.lower() for w in _LATIN_WORD.findall(str(pair.get("en", "")))}
    native = {w.lower() for w in _LATIN_WORD.findall(pair["native"])}
    robot = [w.lower() for w in _LATIN_WORD.findall(pair["robot"])]
    kept = [w for w in robot if w in src and w not in native]
    return len(kept) >= 3 and len(kept) >= 0.25 * max(1, len(robot))


def is_short(pair: dict[str, Any]) -> bool:
    return len(str(pair.get("en", "")).split()) <= SHORT_WORDS


def split_shots(pairs: Sequence[dict[str, Any]], shots: int, limit: int, seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Hold out shots pairs for few-shot block and sample up to limit evaluation pairs."""
    rng = random.Random(seed)
    order = list(range(len(pairs)))
    rng.shuffle(order)
    shots = min(shots, max(0, len(pairs) - 1))
    held = sorted(order[:shots])
    rest = sorted(order[shots:])
    if limit and limit < len(rest):
        rest = sorted(rng.sample(rest, limit))
    return [pairs[i] for i in held], [pairs[i] for i in rest]


def build_items(
    pairs: Sequence[dict[str, Any]], seed: int, *, include_unknown: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, str], list[dict[str, Any]], dict[str, tuple[str, str]]]:
    """Build pairwise comparisons and shuffled absolute-score entries."""
    rng = random.Random(seed)
    pw: list[dict[str, Any]] = []
    native_side: dict[str, str] = {}
    entries: list[dict[str, Any]] = []
    meta: dict[str, tuple[str, str]] = {}
    for p in pairs:
        if rng.random() < 0.5:
            pw.append({"id": p["key"], "a": p["native"], "b": p["robot"]})
            native_side[p["key"]] = "a"
        else:
            pw.append({"id": p["key"], "a": p["robot"], "b": p["native"]})
            native_side[p["key"]] = "b"
        lines = [("native", p["native"]), ("robot", p["robot"])]
        if include_unknown:
            for model, text in sorted((p.get("unknown") or {}).items()):
                if isinstance(text, str) and text.strip():
                    lines.append((f"unknown:{model}", text))
        for kind, text in lines:
            eid = f"e{len(entries):05d}"
            entries.append({"key": eid, "target": text, "register": p.get("register", "")})
            meta[eid] = (kind, p["key"])
    rng.shuffle(entries)
    return pw, native_side, entries, meta


def _mean(xs: Sequence[float]) -> float | None:
    return round(sum(xs) / len(xs), 4) if xs else None


def _seat_signature(model: str, tier: str, system: str, pw: Sequence[dict[str, Any]], entries: Sequence[dict[str, Any]], dry_run: bool) -> str:
    blob = json.dumps(
        {"protocol": PROTOCOL, "model": model, "tier": tier, "system": system, "pairs": list(pw), "entries": list(entries),
         "instructions": [INSTRUCTIONS["pairwise"], INSTRUCTIONS["jury"]], "dry_run": dry_run},
        ensure_ascii=False, sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _load_stored_map(store: Path | None) -> dict[str, Any]:
    if store is None or not Path(store).is_file():
        return {}
    data = json.loads(Path(store).read_text(encoding="utf-8-sig"))
    return data if isinstance(data, dict) else {}


def _run_stage(models: Sequence[str], run: Callable[[str], None], opts: CriticEvalOptions) -> None:
    """Finish independent models and report any provider failures after all checkpoints are saved."""
    def one(model: str) -> str | None:
        try:
            run(model)
        except Exception as exc:  # noqa: BLE001
            return f"{model} ({type(exc).__name__}: {exc})"
        return None

    if opts.workers > 1 and len(models) > 1:
        with ThreadPoolExecutor(max_workers=len(models)) as ex:
            outcomes = list(ex.map(one, models))
    else:
        outcomes = [one(model) for model in models]
    failed = [error for error in outcomes if error]
    if failed:
        hint = (f" Finished stages are kept in {opts.store.name}, run the same command again to resume."
                if opts.store is not None else " Pass --cache FILE to keep finished stages for a rerun.")
        raise L10nError("calibration failed for " + ", ".join(failed) + "." + hint)


def _jury_gate(results: dict[str, dict[str, Any]], native_side: dict[str, str], minimum: float) -> tuple[dict[str, Any], set[str]]:
    """Every distinct model judges the same pairs, so pooled accuracy is their unweighted mean."""
    correct = 0
    disagreements = set()
    for key, side in native_side.items():
        hits = sum(seat["choices"][key] == side for seat in results.values())
        correct += hits
        if hits == 0:
            disagreements.add(key)
    comparisons = len(native_side) * len(results)
    if not comparisons:
        raise L10nError("calibration requires at least one pair and one jury model")
    mean = correct / comparisons
    return {"pairwise_min": minimum, "pairwise_mean": mean, "correct": correct, "comparisons": comparisons,
            "models": len(results), "passed": mean >= minimum}, disagreements


def _calibrate_models(
    router: Any, locale: str, seats: dict[str, tuple[str, Any]], pw: Sequence[dict[str, Any]],
    entries: Sequence[dict[str, Any]], opts: CriticEvalOptions, native_side: dict[str, str],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], set[str], dict[str, Any]]:
    stored = _load_stored_map(opts.store)
    signatures = {model: _seat_signature(model, tier, opts.system_prompt, pw, entries, router.dry_run)
                  for model, (tier, _) in seats.items()}
    results = {model: stored.get(sig, {}) for model, sig in signatures.items()}
    lock = threading.Lock()
    kwargs = {"system": opts.system_prompt, "workers": opts.workers, "memo": opts.memo}
    wire_pairs, pair_keys = opaque_items(pw, "id", "p")
    wire_entries, score_keys = opaque_items(entries, "key", "s")
    swapped, swap_keys = reverse_sample(pw, opts.position_sample, opts.seed)
    swap_field = "reversed/" + hashlib.sha256(json.dumps(list(swap_keys.values())).encode()).hexdigest()

    def save(model: str, field: str, value: dict[str, Any]) -> None:
        with lock:
            results[model][field] = value
            if opts.store is not None:
                stored[signatures[model]] = results[model]
                tmp = opts.store.with_suffix(".tmp")
                tmp.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(json.dumps(stored, ensure_ascii=False) + "\n", encoding="utf-8")
                tmp.replace(opts.store)

    def compare(model: str, reverse: bool = False) -> None:
        tier, member = seats[model]
        try:
            provider = router.for_model(member.alias, tier, task_role="pairwise") if hasattr(router, "for_model") else member.provider
        except TypeError:
            provider = member.provider
        items, keys = (swapped, swap_keys) if reverse else (wire_pairs, pair_keys)
        choices = (opts.pairwise_fn or pairwise_choices)(provider, items, locale, **kwargs)
        save(model, swap_field if reverse else "choices", {key: choices[alias] for alias, key in keys.items()})

    def score(model: str) -> None:
        tier, member = seats[model]
        votes = (opts.score_fn or score_entries)(member.provider, wire_entries, locale, tier=tier, **kwargs)
        save(model, "scores", {key: votes[alias]["score"] for alias, key in score_keys.items()})

    _run_stage([model for model in seats if "choices" not in results[model]], compare, opts)
    gate, disagreements = _jury_gate(results, native_side, opts.pairwise_min)
    if gate["passed"]:
        _run_stage([model for model in seats if "scores" not in results[model]], score, opts)
    if swapped:
        _run_stage([m for m in seats if swap_field not in results[m]], lambda m: compare(m, True), opts)
    diagnostics = {m: order_diagnostic(r["choices"], r[swap_field], native_side)
                   for m, r in results.items()} if swapped else {}
    return results, gate, disagreements, diagnostics


def _member_metrics(
    tiers: Sequence[str], router: Any, cache: dict[str, dict[str, Any]],
    native_side: dict[str, str], meta: dict[str, tuple[str, str]], pairs: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    short_ids = [p["key"] for p in pairs if is_short(p)]
    long_ids = [p["key"] for p in pairs if not is_short(p)]
    members: list[dict[str, Any]] = []
    for tier in tiers:
        for m in router.jury(tier):
            res = cache[m.model]
            hit = {pid: res["choices"][pid] == side for pid, side in native_side.items()}
            by_kind: dict[str, list[int]] = {"native": [], "robot": [], "unknown": []}
            for eid, (kind, _key) in meta.items():
                by_kind["unknown" if kind.startswith("unknown:") else kind].append(res["scores"][eid])
            members.append({
                "tier": tier, "family": m.family, "model": m.model, "alias": m.alias,
                "pairwise_accuracy": round(sum(hit.values()) / len(native_side), 4),
                "pairwise_short": round(sum(hit[k] for k in short_ids) / len(short_ids), 4) if short_ids else None,
                "pairwise_long": round(sum(hit[k] for k in long_ids) / len(long_ids), 4) if long_ids else None,
                "native_mean": _mean(by_kind["native"]), "robot_mean": _mean(by_kind["robot"]),
                "unknown_mean": _mean(by_kind["unknown"]), "n": len(native_side),
                "unknown_distribution": {str(s): by_kind["unknown"].count(s) for s in range(1, 6)} if by_kind["unknown"] else {},
            })
    return members


def run_critic_evaluation(router: Any, locale: str, tiers: Sequence[str], opts: CriticEvalOptions) -> dict[str, Any]:
    """Run blind calibration across distinct jury models and compute agreement gates."""
    pw, native_side, entries, meta = build_items(opts.pairs, opts.seed, include_unknown=opts.include_unknown)
    if len(native_side) != len(pw) or opts.position_sample < 0:
        raise L10nError("calibration requires unique pair keys and a nonnegative position sample")
    context_lines = 0
    ctx = opts.context
    if ctx is not None and ctx.text:
        context_lines = ctx.enrich(pw, "id")
        for e in entries:
            cfields = ctx.line(meta[e["key"]][1])
            if cfields:
                e["context"] = cfields
    unique: dict[str, tuple[str, Any]] = {}
    for tier in tiers:
        for m in router.jury(tier):
            unique.setdefault(m.model, (tier, m))
    cache, gate, disagreements, position = _calibrate_models(router, locale, unique, pw, entries, opts, native_side)
    screens = [str(p.get("screen_id") or p.get("screen") or "").strip() for p in opts.pairs]
    if all(screens):
        groups, unit = screens, "screen"
    elif any(screens) or (ctx and any(ctx.line(p["key"]).get("screen") for p in opts.pairs)):
        groups, unit = ["unknown"] * len(screens), "incomplete_screen_inventory"
    else:
        groups, unit = list(native_side), "key"
    gate["uncertainty"] = bounded_interval(gate["pairwise_mean"], groups, unit)
    passed = gate["passed"]
    members = _member_metrics(tiers, router, cache, native_side, meta if passed else {}, opts.pairs)
    secondary = all(
        (m["native_mean"] or 0) > NATIVE_MEAN_MIN and (m["robot_mean"] if m["robot_mean"] is not None else 5) < ROBOT_MEAN_MAX
        for m in members
    ) if passed else None
    return {
        "locale": locale, "dry_run": router.dry_run, "langpack_version": opts.langpack_version, "warmup": opts.warmup and opts.warmup_lines > 0,
        "warmup_lines": opts.warmup_lines, "shots": len(opts.shots_pairs), "seed": opts.seed, "members": members,
        "context_map": ctx.source if ctx is not None and ctx.text else None, "context_lines": context_lines,
        **agreement_summary(members, cache, sorted(meta) if passed else ()),
        "protocol": PROTOCOL, "position_check": position,
        "gate": gate,
        "unanimous_disagreements": [
            {"key": p["key"], "native": p["native"], "robot": p["robot"], "context": item.get("context", {})}
            for p, item in zip(opts.pairs, pw, strict=True) if p["key"] in disagreements
        ],
        "secondary": {"native_mean_min": NATIVE_MEAN_MIN, "robot_mean_max": ROBOT_MEAN_MAX, "passed": secondary, "skipped": not passed},
    }
