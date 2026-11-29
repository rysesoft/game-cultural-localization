#!/usr/bin/env python3
"""Prepare blind human review packets and measure production jury routing errors offline."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from gcl.application.evaluation.human_review import SLOTS, comparison_cohort, prepare, score
from gcl.aspects.run_files import run_access, update_stages
from gcl.domain.workflow import RUN_RECORD
from gcl.infrastructure.formats.export_decisions import load_finals, recorded_inputs
from gcl.infrastructure.formats.io_utils import game_root
from l10n_common import EXIT_FINDINGS, EXIT_OK, L10nError, __version__, load_json_data, run_main

GUIDE = """Review each candidate independently before discussing any item with the other reviewer.
Read the source, neutral context and supplied screenshot. Rate meaning and naturalness separately.
For meaning, check whether the translation conveys the intended action, facts, speaker and tone.
For naturalness, decide whether a native player would encounter this wording in this situation.
Use pass, fail or unclear for each dimension. Multiple wordings may deserve pass.
Enter your reviewer identifier and fill every rating. Keep the other fields as supplied.
"""

GUIDE_TR = """Her adayı diğer uzmanla konuşmadan, bağımsız olarak değerlendirin.
Kaynağı, kullanım bilgisini ve varsa ekran görüntüsünü okuyun. Anlam ve doğallığı ayrı puanlayın.
meaning alanında Türkçe metnin amaçlanan eylemi, bilgiyi, konuşanı ve tonu doğru aktarıp aktarmadığını değerlendirin.
naturalness alanında bir Türk oyuncunun o durumda bu ifadeyi doğal bulup bulmayacağını değerlendirin.
Her alana uygun için pass, kusurlu için fail, bilgi yetersizse unclear yazın. Birden fazla ifade geçerli olabilir.
reviewer alanına kendi değerlendirici kodunuzu yazın. Her satırın iki alanını doldurup formu koordinatöre iletin.
"""


def _screenshot_assets(cohort: dict, base: Path) -> dict[str, Path]:
    assets = {}
    for row in cohort.get("rows", []):
        if not isinstance(row, dict) or not row.get("screenshot"):
            continue
        if not isinstance(row["screenshot"], str):
            raise L10nError("screenshot must be a local image path")
        path = base / row["screenshot"]
        if not path.is_file() or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            raise L10nError("screenshot must be a readable PNG, JPEG or WebP file")
        name = hashlib.sha256(path.read_bytes()).hexdigest() + path.suffix.lower()
        row["screenshot"] = "screens/" + name
        assets[name] = path
    return assets


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_study(source: Path, output: Path, seed: int, run: Path | None = None) -> int:
    if output.exists() or game_root(output):
        raise L10nError("choose a new study directory outside the game project")
    cohort = load_json_data(source)
    if not isinstance(cohort, dict) or not isinstance(cohort.get("rows"), list):
        raise L10nError("expected a study cohort with a rows list")
    if "purpose" in cohort:
        raise L10nError("study purpose is assigned by the review command")
    if run is not None:
        if not (run / RUN_RECORD).is_file():
            raise L10nError("compare needs a completed jury workflow directory")
        with run_access(run):
            record = load_json_data(run / RUN_RECORD)
            finals, _ = recorded_inputs(run, cohort.get("locale"), [])
            sources = {}
            targets = load_finals(finals, record["locale"], None, "key", sources, record["source_field"])
        cohort = comparison_cohort(cohort, record, targets, sources)
    assets = _screenshot_assets(cohort, source.parent)
    study, packets = prepare(cohort, seed)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp) / "study"
        root.mkdir()
        _write_json(root / "private.json", study)
        for slot in SLOTS:
            folder = root / f"reviewer-{slot}"
            folder.mkdir()
            guide = GUIDE_TR if study["locale"].lower().split("-")[0] == "tr" else GUIDE
            (folder / "instructions.txt").write_text(guide, encoding="utf-8")
            _write_json(folder / "review.json", packets[slot])
            if assets:
                (folder / "screens").mkdir()
                for name, path in assets.items():
                    dest = folder / "screens" / name
                    shutil.copyfile(path, dest)
                    if hashlib.sha256(dest.read_bytes()).hexdigest() != dest.stem:
                        raise L10nError("screenshot changed during preparation")
        root.rename(output)
    if run is not None:
        update_stages(run, study["run_id"], {"human_review": "awaiting_two_reviewers"}, {"study_id": study["study_id"]})
    print(f"Prepared {len(study['cases'])} {study['design']} cases for two reviewers in {output}")
    return EXIT_OK


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"review_decisions {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("prepare", help="Freeze the cohort and write two blinded packets")
    make.add_argument("cohort", type=Path)
    make.add_argument("directory", type=Path)
    make.add_argument("--seed", type=int, default=1234)
    compare = commands.add_parser("compare", help="Blind normal pipeline outputs and published reference candidates for two reviewers")
    compare.add_argument("cohort", type=Path)
    compare.add_argument("run", type=Path)
    compare.add_argument("directory", type=Path)
    compare.add_argument("--seed", type=int, default=1234)
    report = commands.add_parser("score", help="Compare two completed packets with private jury decisions")
    report.add_argument("manifest", type=Path)
    report.add_argument("review_a", type=Path)
    report.add_argument("review_b", type=Path)
    report.add_argument("--run", type=Path, help="Attach the paired measurement to its originating run record")
    args = parser.parse_args()
    if args.command in ("prepare", "compare"):
        return write_study(args.cohort, args.directory, args.seed, getattr(args, "run", None))
    study = load_json_data(args.manifest)
    result = score(study, load_json_data(args.review_a), load_json_data(args.review_b))
    if args.run:
        if "run_id" not in study or not (args.run / RUN_RECORD).is_file():
            raise L10nError("attaching a score requires the originating comparison run")
        update_stages(args.run, study["run_id"], {"human_review": "scored"}, {"review": result}, {"study_id": study["study_id"]})
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("purpose") == "final_comparison":
        return EXIT_FINDINGS if result["paired_outcomes"]["inconclusive"] else EXIT_OK
    findings = result["bad_accepted"]["count"] + result["good_sent_to_rewrite"]["count"] + result["no_consensus"]
    return EXIT_FINDINGS if findings else EXIT_OK


if __name__ == "__main__":
    run_main(main)
