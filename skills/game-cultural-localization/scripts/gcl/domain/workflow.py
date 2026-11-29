"""Ordered localization workflow shared by the CLI, production runs and exporters."""

from dataclasses import asdict, dataclass
import hashlib
import json

__layer__ = "domain"
__pattern__ = "Specification"
__owns__ = "versioned localization stages and their evidence contracts"

VERSION = 1
RUN_RECORD = "workflow_run.json"


@dataclass(frozen=True, slots=True)
class Stage:
    id: str
    phase: str
    command: str
    input: str
    output: str
    gate: str


STAGES = (
    Stage("intake", "0", "run", "source table and locale", "validated keys", "Unique nonempty keys and source text"),
    Stage("context", "0", "context", "game files and clarified usage", "context map, summaries and role notes",
          "Resolve ambiguous usage with the owner and supply a blind view for target specific guidance"),
    Stage("brief", "0", "run", "verified context and locale playbook", "bible and transcreation ledger",
          "Record audience, register, voices and decisions before translation"),
    Stage("pack", "0", "pack", "locale and available evidence", "trust card", "Report the available evidence level"),
    Stage("calibration", "validation", "pairs / calibrate", "declared reference and contrasts", "jury preference report",
          "Only eligible live full panel calibration can promote a versioned pack"),
    Stage("pass1", "1", "run", "source, writer context and optional drafts or approved memory", "Pass 1 batches",
          "Produce a candidate for every input key"),
    Stage("jury", "2", "run", "blind candidates and neutral context", "jury verdicts",
          "Route by jury policy and record escalations or reuse"),
    Stage("pass2", "2", "run", "routed verdicts and writer context", "final batches and change reports",
          "Validate rewrites and record unresolved keys"),
    Stage("technical", "3", "run / check", "final texts, source and optional fonts", "technical findings and coverage",
          "Apply configured lint, expansion and glyph checks"),
    Stage("decision", "delivery", "report / export", "change reports", "accept or reject decisions",
          "Resolve held changes before claiming delivery"),
    Stage("human_review", "validation", "review", "frozen cohort and two independent reviewers", "agreement and quality rates",
          "Use unseen screens with screenshots for a holdout claim"),
    Stage("export", "delivery", "export", "reviewed batches and game templates", "exported copies and placement counts",
          "Check decisions, parity and key placement outside the game"),
    Stage("cost", "accounting", "budget", "provider usage log", "tokens and estimated spend",
          "Report recorded usage and distinguish live from simulated work"),
    Stage("in_game", "delivery", "attest", "exported copy and playable build", "screen checks and release decision",
          "Check layout and meaning in the build and record defects against keys"),
    Stage("regression", "maintenance", "tm / run / attest", "approved decisions and changed keys", "regression run and retained prior release",
          "Revalidate affected contexts and keep the last approved export for rollback"),
)


def protocol() -> dict:
    return {"workflow_version": VERSION, "stages": [asdict(stage) for stage in STAGES]}


def decisions_digest(report: dict) -> str:
    """Bind editable decisions to the run while allowing only the decision field to change."""
    lines = [{k: v for k, v in line.items() if k != "decision"} for line in report["lines"]]
    content = json.dumps({**report, "lines": lines}, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(content).hexdigest()
