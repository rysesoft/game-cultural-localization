"""Freeze a screen cohort and compare production routing with two independent ratings."""

import hashlib
import json
import random
from collections import Counter
from typing import Any

from gcl.application.rewrite.tournament import DEFAULT_STATUSES
from gcl.domain.errors import L10nError
from gcl.domain.evidence import REFERENCE_KINDS, bounded_interval
from gcl.domain.models import LineStatus

__layer__ = "application"
__pattern__ = "Application Service"
__owns__ = "blinded reviewer packets, cohort integrity and production routing error denominators"

AXES = ("meaning", "naturalness")
RATINGS = ("pass", "fail", "unclear")
SLOTS = ("A", "B")


def _required(row: dict, field: str) -> str:
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise L10nError(f"expected a nonempty {field}")
    return value.strip()


def _digest(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def prepare(cohort: dict, seed: int) -> tuple[dict, dict[str, dict]]:
    if not isinstance(cohort, dict) or cohort.get("design") not in ("pilot", "holdout"):
        raise L10nError("design must be pilot or holdout")
    locale = _required(cohort, "locale")
    rows, prior = cohort.get("rows"), cohort.get("development_screens", [])
    if not isinstance(rows, list) or not rows or not all(isinstance(r, dict) for r in rows):
        raise L10nError("rows must be a nonempty list of objects")
    if not isinstance(prior, list) or not all(isinstance(s, str) and s.strip() for s in prior):
        raise L10nError("development_screens must list qualified game and screen identifiers")
    if cohort["design"] == "holdout" and not prior:
        raise L10nError("holdout requires the inventory of previously used screens")
    keys = [_required(row, "key") for row in rows]
    if len(set(keys)) != len(rows):
        raise L10nError("duplicate candidate key")
    prior_ids = {s.strip().casefold() for s in prior}
    public, private = [], {}
    for i, row in enumerate(random.Random(seed).sample(rows, len(rows))):
        key, screen = (_required(row, f) for f in ("key", "screen"))
        comparison = cohort.get("purpose") == "final_comparison"
        status = None if comparison else _required(row, "status")
        if not comparison and status not in LineStatus:
            raise L10nError(f"unknown jury status for {key}")
        if cohort["design"] == "holdout" and (screen.casefold() in prior_ids or not row.get("screenshot")):
            raise L10nError(f"holdout needs an unused screen and a screenshot for {key}")
        rid = f"v{i:05d}"
        content = {f: _required(row, f) for f in ("source", "target", "context")}
        content["screenshot"] = row.get("screenshot", "")
        public.append({"id": rid, **content, "meaning": "", "naturalness": ""})
        private[rid] = {"key": key, "status": status, "screen": screen,
                        "length": "short" if len(content["source"].split()) <= 3 else "long",
                        "content_hash": _digest(content)}
        if comparison:
            private[rid].update(pair=row["pair"], origin=row["origin"])
    study = {"version": 1, "locale": locale, "design": cohort["design"], "cases": private,
             "development_screens": sorted(prior_ids)}
    if cohort.get("purpose") == "final_comparison":
        study.update(purpose="final_comparison", mode=cohort["mode"], reference_kind=cohort["reference_kind"],
                     run_input_sha256=cohort["run_input_sha256"], run_id=cohort["run_id"])
    study_id = _digest(study)
    packets = {}
    for slot in SLOTS:
        sheets = random.Random(f"{seed}/{slot}").sample(public, len(public))
        packets[slot] = {"study_id": study_id, "locale": locale, "slot": slot, "reviewer": "",
                         "rows": [row.copy() for row in sheets]}
    return {**study, "study_id": study_id}, packets


def _ratings(packet: dict, study: dict) -> dict[str, tuple[str, str]]:
    if not isinstance(packet, dict) or packet.get("study_id") != study["study_id"]:
        raise L10nError("review belongs to a different study")
    rows = packet.get("rows")
    if not isinstance(rows, list):
        raise L10nError("review rows must be a list")
    labels = {}
    for row in rows:
        if not isinstance(row, dict):
            raise L10nError("expected a review row")
        rid = _required(row, "id")
        if rid in labels or rid not in study["cases"]:
            raise L10nError(f"unexpected or duplicate review item {rid}")
        if _digest({k: row.get(k) for k in ("source", "target", "context", "screenshot")}) != study["cases"][rid]["content_hash"]:
            raise L10nError(f"review content changed for {rid}")
        label = tuple(row.get(axis) for axis in AXES)
        if any(value not in RATINGS for value in label):
            raise L10nError(f"both ratings for {rid} must be pass, fail or unclear")
        labels[rid] = label
    if labels.keys() != study["cases"].keys():
        raise L10nError("review does not cover the complete frozen cohort")
    return labels


def _quality(label: tuple[str, str]) -> str:
    if "fail" in label:
        return "bad"
    return "unclear" if "unclear" in label else "good"


def _rate(errors: int, total: int) -> dict:
    return {"count": errors, "denominator": total, "rate": errors / total if total else None}


def _metrics(counts: Counter) -> dict:
    return {"cases": counts.total(), "agreed_bad": counts["bad_pass"] + counts["bad_rewrite"],
            "agreed_good": counts["good_pass"] + counts["good_rewrite"], "no_consensus": counts["uncertain"],
            "bad_accepted": _rate(counts["bad_pass"], counts["bad_pass"] + counts["bad_rewrite"]),
            "good_sent_to_rewrite": _rate(counts["good_rewrite"], counts["good_pass"] + counts["good_rewrite"])}


def comparison_cohort(cohort: dict, record: dict, candidates: dict, sources: dict) -> dict:
    """Pair the same source in a frozen reference cohort with the output of a normal run."""
    if record.get("locale") != cohort.get("locale") or record.get("draft_field"):
        raise L10nError("comparison requires a matching locale and a normal run from source without supplied drafts")
    if cohort.get("reference_kind") not in REFERENCE_KINDS:
        raise L10nError("declare reference_kind for the baseline")
    if cohort.get("design") == "holdout" and (record.get("used_tm") or record.get("writer_appendix")):
        raise L10nError("use a clean holdout run without translation memory or a target reference appendix")
    paired, seen = [], set()
    for i, row in enumerate(cohort["rows"]):
        if not isinstance(row, dict):
            raise L10nError("expected a comparison row")
        key = _required(row, "key")
        if key in seen or key not in candidates or sources.get(key) != row.get("source"):
            raise L10nError(f"duplicate, missing or mismatched comparison key {key}")
        seen.add(key)
        for origin, target in (("baseline", row.get("target")), ("pipeline", candidates[key])):
            paired.append({**row, "key": f"{i}/{origin}", "pair": key, "origin": origin, "target": target})
    return {**cohort, "rows": paired, "mode": record["mode"], "purpose": "final_comparison",
            "run_input_sha256": record["input_sha256"], "run_id": record["run_id"]}


def _compare(study: dict, a: dict, b: dict) -> dict:
    pairs, groups = {}, {}
    for rid, case in study["cases"].items():
        left, right = _quality(a[rid]), _quality(b[rid])
        pairs.setdefault(case["pair"], {})[case["origin"]] = left if left == right else "unclear"
        groups[case["pair"]] = case["screen"]
    table = dict.fromkeys(("both_good", "pipeline_only", "baseline_only", "both_bad", "inconclusive"), 0)
    screens = []
    for key, pair in pairs.items():
        if "unclear" in pair.values():
            table["inconclusive"] += 1
            continue
        screens.append(groups[key])
        good = [origin for origin, result in pair.items() if result == "good"]
        cell = "both_good" if len(good) == 2 else (good[0] + "_only" if good else "both_bad")
        table[cell] += 1
    n = len(screens)
    delta = (table["pipeline_only"] - table["baseline_only"]) / n if n else None
    return {"study_id": study["study_id"], "purpose": study["purpose"], "locale": study["locale"],
            "design": study["design"], "mode": study["mode"], "reference_kind": study["reference_kind"],
            "pairs": len(pairs), "agreed_pairs": n, "paired_outcomes": table,
            "pipeline_acceptable": _rate(table["both_good"] + table["pipeline_only"], n),
            "baseline_acceptable": _rate(table["both_good"] + table["baseline_only"], n),
            "paired_difference": delta, "conditional_interval": bounded_interval(delta or 0, screens, "screen", -1, 1),
            "exact_reviewer_agreement": {axis: _rate(sum(a[r][i] == b[r][i] for r in a), len(a)) for i, axis in enumerate(AXES)}}


def score(study: dict, first: dict, second: dict) -> dict:
    if not isinstance(study, dict) or _digest({k: v for k, v in study.items() if k != "study_id"}) != study.get("study_id"):
        raise L10nError("study manifest changed")
    a, b = _ratings(first, study), _ratings(second, study)
    if {first.get("slot"), second.get("slot")} != set(SLOTS):
        raise L10nError("expected one review from each slot")
    if _required(first, "reviewer").casefold() == _required(second, "reviewer").casefold():
        raise L10nError("two distinct reviewer identifiers are required")
    if study.get("purpose") == "final_comparison":
        return _compare(study, a, b)
    counts, by_length, by_status = Counter(), {}, {}
    agreement = Counter()
    for rid, case in study["cases"].items():
        left, right = _quality(a[rid]), _quality(b[rid])
        route = "rewrite" if case["status"] in DEFAULT_STATUSES else "pass"
        result = f"{left}_{route}" if left == right and left != "unclear" else "uncertain"
        counts[result] += 1
        by_length.setdefault(case["length"], Counter())[result] += 1
        by_status.setdefault(case["status"], Counter())[result] += 1
        for i, axis in enumerate(AXES):
            agreement[axis] += a[rid][i] == b[rid][i]
    return {"study_id": study["study_id"], "design": study["design"], "locale": study["locale"],
            "screens": len({c["screen"] for c in study["cases"].values()}), **_metrics(counts),
            "by_source_length": {k: _metrics(v) for k, v in by_length.items()},
            "by_jury_status": {k: _metrics(v) for k, v in by_status.items()},
            "exact_reviewer_agreement": {axis: _rate(agreement[axis], len(a)) for axis in AXES}}
