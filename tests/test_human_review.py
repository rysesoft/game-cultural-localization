"""Blind review of production decisions against independent native speaker labels."""

import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import TempDir, run_cli, write_json
from gcl.application.evaluation.human_review import prepare, score
from gcl.domain.errors import L10nError


def cohort():
    return {"design": "pilot", "locale": "tr-TR", "rows": [
        {"key": f"secret.{i}", "status": status, "screen": "game/shop", "source": "Buy now",
         "target": f"Al {i}", "context": "Purchase button", "votes": ["private rationale"]}
        for i, status in enumerate(("pass", "critical", "rewrite_light", "pass", "unresolved"))
    ]}


def filled(study, packets):
    for slot, packet in packets.items():
        packet["reviewer"] = f"expert {slot}"
        for row in packet["rows"]:
            key = study["cases"][row["id"]]["key"]
            row["meaning"] = "fail" if key in ("secret.0", "secret.1") else "pass"
            row["naturalness"] = "unclear" if key == "secret.4" and slot == "A" else "pass"


class HumanReviewTests(unittest.TestCase):
    def test_blinding_counts_and_denominators(self):
        study, packets = prepare(cohort(), 44)
        for packet in packets.values():
            payload = json.dumps(packet)
            self.assertFalse(any(token in payload for token in ("secret.", "rewrite_light", "private rationale")))
            self.assertEqual(len(packet["rows"]), 5)
        filled(study, packets)
        result = score(study, *packets.values())
        self.assertEqual(result["cases"], 5)
        self.assertEqual(result["no_consensus"], 1)
        for error in ("bad_accepted", "good_sent_to_rewrite"):
            self.assertEqual(result[error], {"count": 1, "denominator": 2, "rate": .5})
        self.assertEqual(result["exact_reviewer_agreement"]["naturalness"]["rate"], .8)
        self.assertEqual(result["by_source_length"]["short"]["cases"], 5)
        self.assertIsNone(result["by_jury_status"]["unresolved"]["bad_accepted"]["rate"])

    def test_incomplete_mixed_duplicate_or_modified_packets_fail(self):
        study, packets = prepare(cohort(), 5)
        with self.assertRaises(L10nError):
            score(study, *packets.values())
        filled(study, packets)
        valid, other = packets.values()
        for mutate in (
            lambda p: p.update(study_id="another"), lambda p: p.update(reviewer=valid["reviewer"]),
            lambda p: p.update(slot=valid["slot"]), lambda p: p["rows"].pop(),
            lambda p: p["rows"].append(p["rows"][0]), lambda p: p["rows"][0].update(target="changed"),
            lambda p: p["rows"][0].update(meaning=""), lambda p: p["rows"][0].update(id="new"),
        ):
            modified = copy.deepcopy(other)
            mutate(modified)
            with self.assertRaises(L10nError):
                score(study, valid, modified)
        study["cases"]["v00000"]["status"] = "other"
        with self.assertRaises(L10nError):
            score(study, *packets.values())

    def test_holdout_and_cli(self):
        data = cohort()
        data["design"] = "holdout"
        with TempDir() as td:
            root, source = td / "packets", td / "cohort.json"
            def make():
                write_json(source, data)
                return run_cli("review_decisions.py", "prepare", str(source), str(root))
            self.assertEqual(make()[0], 2)
            data["development_screens"] = ["game/menu"]
            self.assertEqual(make()[0], 2)
            for row in data["rows"]:
                row["screenshot"] = "screen.png"
            self.assertEqual(make()[0], 2)
            (td / "screen.png").write_bytes(b"test image bytes")
            data["development_screens"].append("GAME/shop")
            self.assertEqual(make()[0], 2)
            data["development_screens"].pop()
            code, _, err = make()
            self.assertEqual(code, 0, err)
            self.assertEqual(make()[0], 2)
            paths = [root / f"reviewer-{s}" / "review.json" for s in ("A", "B")]
            command = ["review_decisions.py", "score", str(root / "private.json"), *map(str, paths)]
            self.assertEqual(run_cli(*command)[0], 2)
            for path in paths:
                packet = json.loads(path.read_text(encoding="utf-8"))
                packet["reviewer"] = packet["slot"]
                for row in packet["rows"]:
                    self.assertEqual((path.parent / row["screenshot"]).read_bytes(), b"test image bytes")
                    row.update(meaning="pass", naturalness="pass")
                write_json(path, packet)
            code, out, err = run_cli(*command)
            self.assertEqual(code, 1, err)
            self.assertEqual(json.loads(out)["good_sent_to_rewrite"]["count"], 3)
            for path in paths:
                packet = json.loads(path.read_text(encoding="utf-8"))
                for row in packet["rows"]:
                    if row["target"] in ("Al 1", "Al 2", "Al 4"):
                        row.update(meaning="fail")
                write_json(path, packet)
            self.assertEqual(run_cli(*command)[0], 0)
