"""Production preflight and evidence collected by the jury pipeline."""

import csv
import hashlib
import json
from pathlib import Path

from gcl.domain.errors import L10nError
from gcl.domain.workflow import STAGES, decisions_digest

__layer__ = "application"
__pattern__ = "Application Service"
__owns__ = "project ledger preflight and stage coverage for normal jury runs"

LEDGER_FIELDS = {"key", "source", "type", "decision", "rationale", "status"}


def working_rows(batch, source_field: str, locale: str, targets: dict) -> list[dict]:
    """Keep the row constraints needed again by Phase 3 without copying draft or reference columns."""
    fields = ("register", "archetype", "max_chars", "max_width", "max_length", "maxLength", "maxChars", "char_limit", "lqa_ignore")
    return [{"key": r.key, "category": r.meta.get("category", ""), "speaker": r.meta.get("speaker", ""),
             **{f: r.meta[f] for f in fields if f in r.meta},
             source_field: r.src, locale: targets[r.key]} for r in batch]


def load_ledger(folder: Path, keys: set[str], locale: str) -> tuple[str | None, list[dict]]:
    paths = [p for p in (folder / "transcreation_ledger.csv", folder / "transcreation_ledger.json") if p.is_file()]
    if not paths:
        return None, []
    if len(paths) != 1:
        raise L10nError("supply one transcreation ledger in the run directory")
    path = paths[0]
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            if path.suffix == ".json":
                rows = json.load(stream)
            else:
                reader = csv.DictReader(stream)
                if not LEDGER_FIELDS.issubset(reader.fieldnames or ()):
                    raise L10nError("missing required transcreation ledger columns")
                rows = list(reader)
    except (ValueError, csv.Error) as exc:
        raise L10nError(f"invalid transcreation ledger in {path.name}") from exc
    if not isinstance(rows, list):
        raise L10nError("transcreation ledger must contain a list of rows")
    decisions = []
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(f), str) and row[f].strip() for f in LEDGER_FIELDS):
            raise L10nError("incomplete transcreation ledger row")
        if row["status"] not in ("open", "verified", "locked"):
            raise L10nError("unknown transcreation ledger status")
        if row["key"] in keys or row["key"].startswith("group:"):
            decisions.append({k: row[k] for k in ("key", "type", "status", "decision", locale) if row.get(k)})
    return path.name, decisions


def coverage(env, result: dict) -> dict:
    context = env.prompts.bctx
    notes = sum(bool(context.line_fields(r.key)) for r in env.rows) if context else 0
    completed = not result["halted"]
    stage_status = dict.fromkeys((s.id for s in STAGES), "separate_step")
    stage_status.update(intake="validated", context="loaded" if context else "missing",
                        cost="recorded",
                        brief="supplied" if env.state.bible and env.state.ledger else "incomplete",
                        pack=env.level, pass1="completed" if completed else "partial",
                        jury="completed" if completed else "halted", pass2="completed" if completed else "partial",
                        technical=("passed" if result["summary"]["passed"] else "findings") if completed else "skipped",
                        decision="pending" if any(b.get("decisions", 0) for b in result["batches"]) else
                        ("none_required" if completed else "pending"))
    artifacts = []
    for b in result["batches"]:
        if "final" in b:
            change = env.workdir / f"changes_{env.locale}_{b['batch']:02d}.json"
            report = json.loads(change.read_text(encoding="utf-8"))
            artifacts.append({"final_sha256": hashlib.sha256((env.workdir / b["final"]).read_bytes()).hexdigest(),
                              "report_sha256": decisions_digest(report)})
    return {"status": "completed" if completed else "halted", "stages": stage_status, "input_rows": len(env.rows),
            "context_map": context.source_name if context else None, "neutral_notes": notes, "ledger": env.state.ledger,
            "used_tm": env.tm is not None, "writer_appendix": bool(env.prompts.wctx and env.prompts.wctx.has_appendix),
            "glyphs_checked": bool(result["summary"].get("glyphs_checked")), "technical_passed": result["summary"]["passed"],
            "unresolved": result["unresolved"], "batches": len(result["batches"]), "artifacts": artifacts}
