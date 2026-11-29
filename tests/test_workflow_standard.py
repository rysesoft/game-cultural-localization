"""Full workflow evidence, reference eligibility and paired final quality."""

import json
import unittest

from tests._helpers import ROOT, TempDir, run_cli, write_json
from unittest.mock import patch
import orchestrator_stub as orchestrator
from providers import Router, load_providers_config
from gcl.application.evaluation.human_review import comparison_cohort, prepare, score
from gcl.aspects.run_files import run_access
from gcl.domain.evidence import bounded_interval, measured
from gcl.domain.errors import L10nError
from gcl.infrastructure.formats.export_decisions import apply_decisions, recorded_inputs


def cli(*args):
    return run_cli(str(ROOT / "gcl.py"), *map(str, args), env_extra={"GCL_OFFLINE": "1"})


class WorkflowStandardTests(unittest.TestCase):
    def test_live_preconditions_and_isolated_memo_using_fake_transport(self):
        with TempDir() as td:
            job = td / "job"
            source = write_json(td / "src.json", [{"key": "menu", "en": "Open the game menu"}])
            context = td / "CONTEXT_MAP.md"
            context.write_text("The player is on the main menu.", encoding="utf-8")
            fake = Router(load_providers_config(), dry_run=True)
            live = Router(load_providers_config(), dry_run=False)
            orchestrator.run_jury_pipeline(source, "tr-TR", job, fake, context_map=context)
            with patch.object(live, "_instantiate", side_effect=fake._instantiate):
                with self.assertRaisesRegex(L10nError, "completed locale bible"):
                    orchestrator.run_jury_pipeline(source, "tr-TR", job, live, context_map=context)
                (job / "tr-TR_BIBLE.md").write_text("Use the informal register in menu actions.", encoding="utf-8")
                write_json(job / "transcreation_ledger.json", [])
                with self.assertRaisesRegex(L10nError, "neutral context notes"):
                    orchestrator.run_jury_pipeline(source, "tr-TR", job, live, context_map=context)
                self.assertFalse(live.budget.records)
                write_json(td / "line_notes.jury.json", {"menu": {"screen": "game/menu"}})
                result = orchestrator.run_jury_pipeline(source, "tr-TR", job, live, context_map=context)
                self.assertEqual(result["workflow"]["stages"]["brief"], "supplied")
                self.assertEqual(result["workflow"]["neutral_notes"], 1)
                self.assertTrue(live.budget.records)
            self.assertTrue((job / "live_v1_model_items.json").is_file())
            template = write_json(td / "template.json", [{"key": "menu", "en": "Open the game menu", "tr-TR": ""}])
            export = ("export", job, "--locale", "tr-TR", "--template", template, "--out", td / "export")
            self.assertEqual(cli(*export)[0], 0)
            for stage in ("in_game", "regression"):
                self.assertEqual(cli("attest", job, stage, "--reviewer", "tester", "--evidence", template)[0], 0)
            self.assertEqual(json.loads(cli("status", job, "--json")[1])["stages"]["regression"], "attested")
            self.assertEqual(cli(*export)[0], 0)
            self.assertIsNone(json.loads(cli("status", job, "--json")[1])["in_game"])

    def test_ui_budget_survives_translation(self):
        with TempDir() as td:
            source = write_json(td / "s.json", [{"key": "a", "en": "Open the large station market", "max_chars": 2}])
            job = td / "job"
            code, out, err = cli("run", source, "--locale", "tr-TR", "--workdir", job, "--dry-run", "--json")
            self.assertEqual(code, 1, out + err)
            self.assertGreater(json.loads(out)["summary"]["high"], 0)
            with self.assertRaisesRegex(L10nError, "technical gate"):
                recorded_inputs(job, "tr-TR", [])

    def test_contract_and_live_preflight(self):
        code, out, err = cli("protocol", "--json")
        self.assertEqual(code, 0, err)
        stages = json.loads(out)["stages"]
        self.assertEqual(len({s["id"] for s in stages}), len(stages))
        self.assertTrue(all(s["input"] and s["output"] and s["gate"] for s in stages))
        with TempDir() as td:
            src = write_json(td / "s.json", [{"key": "a", "en": "Save the current game"}])
            code, _, err = cli("run", src, "--locale", "tr-TR", "--workdir", td / "job", "--live")
            self.assertEqual(code, 2)
            self.assertIn("context-map", err)
            self.assertFalse((td / "job/budget.jsonl").exists())

    def test_record_reuse_and_invalidated_batches(self):
        with TempDir() as td:
            source, job = td / "source.json", td / "job"
            rows = [{"id": k, "english": "Open a new game menu", "translation": ""} for k in ("a", "b")]
            args = ("run", source, "--locale", "tr-TR", "--workdir", job, "--batch-size", "1", "--dry-run",
                    "--src-field", "english", "--key-field", "id", "--json")
            for subset in (rows, rows[:1]):
                write_json(source, subset)
                code, out, err = cli(*args)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(json.loads(out)["workflow"]["input_rows"], len(subset))
            finals, reports = recorded_inputs(job, "tr-TR", [])
            self.assertEqual(len(finals), 1)
            self.assertTrue((job / "final_batch_02.json").is_file())
            code, out, err = cli("export", job, "--locale", "tr-TR", "--key-field", "id", "--dst-field", "translation",
                                 "--template", source, "--out", td / "export", "--json")
            self.assertEqual(code, 0, err + out)
            self.assertEqual(json.loads(out)["placed"], 1)
            self.assertEqual(json.loads(cli("status", job, "--json")[1])["stages"]["export"], "completed")
            self.assertEqual(cli("attest", job, "in_game", "--reviewer", "qa", "--evidence", source)[0], 2)
            with run_access(job):
                self.assertEqual(cli(*args)[0], 2)
            report = json.loads(reports[0].read_text(encoding="utf-8"))
            write_json(reports[0], {**report, "locale": "another"})
            with self.assertRaises(L10nError):
                recorded_inputs(job, "tr-TR", [])
            write_json(source, [rows[0], rows[0]])
            self.assertEqual(cli(*args)[0], 2)
            self.assertEqual(json.loads(cli("status", job, "--json")[1])["status"], "failed")
            with self.assertRaises(L10nError):
                recorded_inputs(job, "tr-TR", [])

    def test_scientific_units_and_ineligible_calibration(self):
        key_bound = bounded_interval(.85, list(map(str, range(100))), "key")
        screen_bound = bounded_interval(.85, ["a"] * 90 + ["b"] * 10, "screen")
        self.assertLess(screen_bound["lower"], key_bound["lower"])
        self.assertAlmostEqual(screen_bound["effective_clusters"], 1 / .82)
        self.assertIsNone(bounded_interval(.85, ["one"] * 10, "screen")["lower"])
        members = [{"tier": t, "family": f, "model": t + f} for t in ("J1", "J2", "J3") for f in "abc"]
        ref = {"kind": "studio_approved", "source_sha256": "f" * 64, "simulated": False}
        gate = {"correct": 153, "comparisons": 180, "pairwise_min": .85, "passed": True}
        cal = {"locale": "tr-TR", "langpack_version": "v", "dry_run": False, "context_map": "map",
               "members": members, "pairs": 20, "context_lines": 20, "gate": gate, "reference": ref}
        self.assertTrue(measured(cal, "tr-TR", "v"))
        for change in ({"members": members[:3]}, {"dry_run": True}, {"langpack_version": "old"},
                       {"reference": {**ref, "kind": "community"}}, {"reference": {**ref, "simulated": True}},
                       {"gate": {**gate, "correct": 152}}):
            self.assertFalse(measured({**cal, **change}, "tr-TR", "v"))

    def test_paired_production_outcomes_and_inconclusive_denominator(self):
        rows = [{"key": str(i), "target": "Baseline", "source": str(i), "context": "Shop", "screen": str(i)} for i in range(5)]
        cohort = {"rows": rows, "locale": "tr-TR", "design": "pilot", "reference_kind": "community"}
        record = {"locale": "tr-TR", "mode": "simulation", "run_id": "r", "input_sha256": "h"}
        sources = {r["key"]: r["source"] for r in rows}
        candidates = dict.fromkeys(sources, "Output")
        frozen, packets = prepare(comparison_cohort(cohort, record, candidates, sources), 4)
        for slot, packet in packets.items():
            packet["reviewer"] = slot
            for row in packet["rows"]:
                self.assertNotIn("origin", row)
                case = frozen["cases"][row["id"]]
                idx, origin = case["pair"], case["origin"]
                good = idx == "0" or (idx, origin) in {("1", "pipeline"), ("2", "baseline")}
                row.update(meaning="pass" if good else "fail", naturalness="pass")
                if idx == "4" and slot == "B":
                    row["meaning"] = "unclear"
        result = score(frozen, *packets.values())
        self.assertEqual(list(result["paired_outcomes"].values()), [1, 1, 1, 1, 1])
        self.assertEqual(result["agreed_pairs"], 4)
        self.assertEqual(result["pipeline_acceptable"]["rate"], .5)
        self.assertEqual(result["paired_difference"], 0)
        self.assertEqual(result["conditional_interval"]["clusters"], 4)
        for packet in packets.values():
            for row in packet["rows"]:
                row.update(meaning="unclear", naturalness="unclear")
        undecided = score(frozen, *packets.values())
        self.assertIsNone(undecided["paired_difference"])
        self.assertIsNone(undecided["pipeline_acceptable"]["rate"])
        self.assertEqual(undecided["paired_outcomes"]["inconclusive"], 5)
        with self.assertRaises(L10nError):
            comparison_cohort(cohort, {**record, "draft_field": "target"}, candidates, sources)
        with self.assertRaises(L10nError):
            comparison_cohort(cohort, record, candidates, {**sources, "0": "other"})

    def test_unresolved_unchanged_is_held_until_reviewed(self):
        with TempDir() as td:
            candidate = {"x": "Old"}
            line = {"key": "x", "status": "unresolved", "old": "Old", "new": "Old"}
            path = write_json(td / "changes.json", {"lines": [line]})
            self.assertEqual(apply_decisions(candidate, [path])["undecided"], ["x"])
            self.assertEqual(candidate, {})
            write_json(path, {"lines": [{**line, "decision": "reject"}]})
            candidate = {"x": "Old"}
            self.assertEqual(apply_decisions(candidate, [path])["rejected"], 1)
            self.assertEqual(candidate["x"], "Old")
