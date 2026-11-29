"""Public command line entry point for the Game Cultural Localization plugin."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

COMMANDS = {
    "protocol": (None, "Show the ordered workflow, required inputs, outputs and gates"),
    "status": (None, "Read the persisted stage evidence for a jury run"),
    "attest": (None, "Record an in-game check or regression signoff against an exported live run"),
    "providers": ("providers_check.py", "Check configured model roles"),
    "tm": ("tm.py", "Manage approved translation memory"),
    "fonts": ("font_glyph_scanner.py", "Check glyph coverage"),
    "ui": ("ui_expansion_checker.py", "Check text expansion"),
    "context": ("build_context_map.py", "Collect game context and build role specific views"),
    "pack": ("build_language_pack.py", "Build a versioned locale pack"),
    "pairs": ("build_contrastive_set.py", "Freeze a reference comparison set"),
    "calibrate": ("eval_critic.py", "Measure jury preference on the comparison set"),
    "review": ("review_decisions.py", "Prepare or score an independent human review"),
    "report": ("report_changes.py", "Report jury decisions and rewrites"),
    "run": ("orchestrator_stub.py", "Translate or review a table using the jury"),
    "check": ("lqa_linter.py", "Check an existing translation for language and technical issues"),
    "export": ("export_translations.py", "Apply review decisions to a copy of the game's table"),
    "budget": ("budget_report.py", "Read model usage and estimated cost from a run"),
}


SCRIPTS = Path(__file__).resolve().parent / "skills" / "game-cultural-localization" / "scripts"


def attest(options, record, parser) -> int:
    from gcl.aspects.run_files import update_stages
    from gcl.domain.errors import L10nError

    stage = options.stage
    previous, required = ("export", "completed") if stage == "in_game" else ("in_game", "attested")
    if record.get("mode") != "live" or record.get("stages", {}).get(previous) != required:
        parser.error(f"attestation requires a live run with {previous} {required}")
    try:
        with options.evidence.open("rb") as stream:
            if not options.evidence.stat().st_size or not options.reviewer.strip():
                parser.error("supply a reviewer identifier and a nonempty evidence file")
            proof = {"reviewer": options.reviewer.strip(), "evidence_sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
        update_stages(options.directory, record["run_id"], {stage: "attested"}, {stage: proof},
                      {"delivery_id": record["delivery_id"]})
    except (OSError, L10nError) as exc:
        parser.error(str(exc))
    print(json.dumps({stage: proof}) if options.json else f"{stage} attestation recorded")
    return 0


def workflow_command(selected: str, args: list[str]) -> int:
    from gcl.domain.workflow import RUN_RECORD, VERSION, protocol

    parser = argparse.ArgumentParser(prog=f"gcl.py {selected}", description=COMMANDS[selected][1])
    if selected != "protocol":
        parser.add_argument("directory", type=Path)
    if selected == "attest":
        parser.add_argument("stage", choices=("in_game", "regression"))
        parser.add_argument("--reviewer", required=True)
        parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--json", action="store_true")
    options = parser.parse_args(args)
    contract = protocol()
    if selected == "protocol":
        if options.json:
            print(json.dumps(contract, indent=2))
        else:
            for number, stage in enumerate(contract["stages"], 1):
                print(f"{number:2}. {stage['id']}  [{stage['phase']}]  {stage['command']}")
                print(f"    {stage['input']} -> {stage['output']}. {stage['gate']}.")
        return 0
    try:
        record = json.loads((options.directory / RUN_RECORD).read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if not isinstance(record, dict) or record.get("workflow_version") != VERSION:
        parser.error("unsupported workflow record")
    if selected == "attest":
        return attest(options, record, parser)
    stages = record.get("stages", {})
    if options.json:
        print(json.dumps(record, indent=2))
    else:
        print(f"{record['locale']}  {record['mode']}  {record['status']}")
        for stage in contract["stages"]:
            print(f"  {stage['id']:14} {stages.get(stage['id'], 'unverified')}")
    clean = (record.get("status") == "completed" and record.get("technical_passed")
             and stages.get("decision") != "pending" and stages.get("export") != "findings")
    return 0 if clean else 1


def main(args: list[str]) -> int:
    help_text = "\n".join(f"  {name:10} {details[1]}" for name, details in COMMANDS.items())
    parser = argparse.ArgumentParser(description=__doc__, epilog=help_text, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    selected = parser.parse_args(args[:1]).command
    script, _ = COMMANDS[selected]
    if script is None:
        sys.path.insert(0, str(SCRIPTS))
        return workflow_command(selected, args[1:])
    return subprocess.call([sys.executable, "-B", str(SCRIPTS / script), *args[1:]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
