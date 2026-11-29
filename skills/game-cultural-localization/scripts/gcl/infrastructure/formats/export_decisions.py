"""Export final translation loading, decision application and parity hold back workflow."""

from pathlib import Path
import hashlib
from collections.abc import Sequence
from typing import Any

from gcl.domain.errors import L10nError
from gcl.domain.workflow import RUN_RECORD, VERSION, decisions_digest
from gcl.infrastructure.tokens.rich_tags import parity_problems
from gcl.ports.formats import TableLoadOptions

from .io_utils import load_json_data
from .registry import TableFormatRegistry, DEFAULT_FORMAT_REGISTRY

__layer__ = "infrastructure"
__pattern__ = "Export Service"
__owns__ = "final batch loading, developer decision application and parity hold back"

DECISIONS = ("accept", "reject", "")


def recorded_inputs(folder: Path, locale: str, changes: Sequence[str]) -> tuple[list[Path], list[Path]]:
    record = load_json_data(folder / RUN_RECORD)
    if not isinstance(record, dict) or record.get("workflow_version") != VERSION or record.get("locale") != locale:
        raise L10nError("workflow version or locale does not match")
    if record.get("status") != "completed" or record.get("technical_passed") is not True:
        raise L10nError("run must complete and pass its technical gate before delivery")
    artifacts = record.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts or len(artifacts) != record.get("batches"):
        raise L10nError("incomplete run artifact inventory")
    if changes and len(changes) != len(artifacts):
        raise L10nError("supply one current change report per batch in batch order")
    finals, reports = [], []
    for i, expected in enumerate(artifacts, 1):
        final = folder / f"final_batch_{i:02d}.json"
        report = Path(changes[i - 1]) if changes else folder / f"changes_{locale}_{i:02d}.json"
        data = load_json_data(report)
        if not isinstance(data, dict) or not isinstance(data.get("lines"), list) or not all(isinstance(l, dict) for l in data["lines"]):
            raise L10nError("invalid workflow change report")
        if (not isinstance(expected, dict) or not final.is_file()
                or hashlib.sha256(final.read_bytes()).hexdigest() != expected.get("final_sha256")
                or decisions_digest(data) != expected.get("report_sha256")):
            raise L10nError("batch or change report differs from the completed workflow")
        finals.append(final)
        reports.append(report)
    return finals, reports


def collect_inputs(inp: Path, locale: str, changes: Sequence[str]) -> tuple[list[Path], list[Path]]:
    """Collect final_batch_*.json files and corresponding change report JSONs."""
    if inp.is_dir():
        if (inp / RUN_RECORD).exists():
            return recorded_inputs(inp, locale, changes)
        finals = sorted(inp.glob("final_batch_*.json"))
        if not finals:
            raise L10nError(f"{inp}: no final_batch_*.json in this folder")
        reports = [Path(c) for c in changes] if changes else sorted(inp.glob(f"changes_{locale}_*.json"))
    elif inp.is_file():
        finals, reports = [inp], [Path(c) for c in changes]
    else:
        raise L10nError(f"input not found: {inp}")
    for r in reports:
        if not r.is_file():
            raise L10nError(f"--changes file not found: {r}")
    return finals, reports


def load_finals(
    paths: Sequence[Path],
    locale: str,
    dst_field: str | None,
    key_field: str,
    sources: dict[str, str] | None = None, src_field: str = "en",
) -> dict[str, str]:
    """Merge key -> target texts across final files while collecting optional source lines."""
    out: dict[str, str] = {}
    for p in paths:
        rows = None
        for col in ([dst_field] if dst_field else [locale, "dst", "target"]):
            try:
                rows = DEFAULT_FORMAT_REGISTRY.get(p).read_rows(p, TableLoadOptions(src_field=src_field, dst_field=col, key_field=key_field, target_only=True))
                break
            except L10nError:
                continue
        if rows is None:
            raise L10nError(f"{p}: no target column (tried {dst_field or ', '.join((locale, 'dst', 'target'))}), pass --dst-field")
        for r in rows:
            if r.key in out and out[r.key] != r.dst:
                raise L10nError(f"{p}: key '{r.key}' has two different final texts")
            out[r.key] = r.dst
            src = r.src or str((r.meta or {}).get(src_field) or "")
            if sources is not None and src.strip():
                sources[r.key] = src
    return out


def apply_decisions(final: dict[str, str], reports: Sequence[Path]) -> dict[str, Any]:
    """Apply developer accept/reject decisions to final (mutating final for caller compatibility)."""
    stats: dict[str, Any] = {"accepted": 0, "rejected": 0, "undecided": [], "unknown": []}
    for path in reports:
        rep = load_json_data(path)
        lines = rep.get("lines") if isinstance(rep, dict) else None
        if not isinstance(lines, list):
            raise L10nError(f"{path}: not a change report of report_changes.py (no 'lines' list)")
        for line in lines:
            key = str(line.get("key", ""))
            decision = str(line.get("decision") or "").strip().lower()
            if decision not in DECISIONS:
                raise L10nError(f"{path}: line '{key}' has the decision '{decision}', use accept, reject or leave it empty")
            if key not in final:
                stats["unknown"].append(key)
                continue
            old, new = str(line.get("old", "")), str(line.get("new", ""))
            if decision == "accept":
                if not new.strip() or (line.get("rewrite_valid") is False and new != old):
                    raise L10nError(f"cannot accept an empty or invalid rewrite for {key}")
                final[key] = new
                stats["accepted"] += 1
            elif decision == "reject":
                final[key] = old
                stats["rejected"] += 1
            elif line.get("status") == "unresolved":
                del final[key]
                stats["undecided"].append(key)
            elif new != old:
                final[key] = old
                stats["undecided"].append(key)
    return stats


def hold_back_broken(final: dict[str, str], sources: dict[str, str], ph_style: str, tag_style: str) -> dict[str, list[str]]:
    """Remove keys whose target placeholders or tags differ from source and return reasons."""
    held: dict[str, list[str]] = {}
    for key in list(final):
        problems = parity_problems(sources.get(key, ""), final[key], ph_style, tag_style)
        if problems:
            held[key] = problems
            del final[key]
    return held


def dispatch_non_unity_export(
    registry: TableFormatRegistry,
    templates: Sequence[Path],
    final: dict[str, str],
    out_dir: Path,
    *,
    dst_field: str,
    key_field: str,
) -> tuple[list[str], int, set]:
    """Export all non-Unity templates through the Strategy Registry."""
    files: list[str] = []
    placed = 0
    placed_keys: set = set()
    for t in templates:
        if t.suffix.lower() in (".asset", ".yaml", ".yml"):
            continue
        res = registry.get(t).write_export(final, t, out_dir, dst_field=dst_field, key_field=key_field)
        files.extend(res.files)
        placed += res.placed
        placed_keys.update(res.keys)
    return files, placed, placed_keys
