"""Public command line entry point for the Game Cultural Localization plugin."""

import argparse
import subprocess
import sys
from pathlib import Path

COMMANDS = {
    "run": ("orchestrator_stub.py", "Translate or review a table using the jury"),
    "check": ("lqa_linter.py", "Check an existing translation for language and technical issues"),
    "export": ("export_translations.py", "Apply review decisions to a copy of the game's table"),
    "budget": ("budget_report.py", "Read model usage and estimated cost from a run"),
}


def main(args: list[str]) -> int:
    help_text = "\n".join(f"  {name:8} {details[1]}" for name, details in COMMANDS.items())
    parser = argparse.ArgumentParser(description=__doc__, epilog=help_text, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("command", choices=COMMANDS)
    selected = parser.parse_args(args[:1]).command
    scripts = Path(__file__).resolve().parent / "skills" / "game-cultural-localization" / "scripts"
    return subprocess.call([sys.executable, "-B", str(scripts / COMMANDS[selected][0]), *args[1:]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
