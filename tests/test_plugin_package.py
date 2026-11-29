"""Verify the installable plugin works on its own outside the source tree."""

import json
import os
import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

from tools import package_plugin
from tests._helpers import TempDir

ROOT = Path(__file__).resolve().parents[1]


class DistributionTests(unittest.TestCase):
    def test_release_rejects_internal_files_and_modified_corpora(self):
        with TempDir() as root:
            (root / "tools").mkdir()
            (root / "tools/release_inventory.json").write_text("{}", encoding="utf-8")
            data = root / "warmup.jsonl"
            data.write_text("private example", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "inventory differs"):
                package_plugin.release_inventory(root, {"agents/internal.md": data})
            name = f"{package_plugin.SKILL}/langpack/tr-TR/warmup.jsonl"
            with self.assertRaisesRegex(ValueError, "reviewed public data"):
                package_plugin.release_bytes(name, data, "0" * 64)

    def test_extracted_plugin_without_checkout_or_game_workspace(self):
        with TempDir() as folder:
            # Use repository configuration instead of inherited command-scoped Git overrides.
            git_env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_CONFIG_")}
            build = subprocess.run([sys.executable, str(ROOT / "tools/package_plugin.py"), "--out-dir", str(folder)],
                                   capture_output=True, env=git_env)
            self.assertEqual(build.returncode, 0, build.stderr)
            archive, = folder.glob("*.zip")
            with zipfile.ZipFile(archive) as package:
                paths = [Path(name) for name in package.namelist()]
                private = {".git", ".agents", "loc_work", "local", "audit", ".cache", "__pycache__", "dev", "tests"}
                self.assertFalse([p for p in paths if private.intersection(p.parts)])
                package.extractall(folder)
            plugin = folder / "game-cultural-localization"
            meta = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
            self.assertTrue((plugin / meta["logo"]).is_file())
            self.assertTrue((plugin / "agents" / "game-culturalizer.md").is_file())
            table = plugin / "examples" / "sample.csv"
            job = folder / "external job"
            job.mkdir()
            runner = [sys.executable, "-B", str(plugin / "gcl.py")]
            env = {**os.environ, "GCL_OFFLINE": "1", "PYTHONUTF8": "1"}
            scripts = plugin / package_plugin.SKILL / "scripts"
            for tool in ("eval_critic.py", "review_decisions.py"):
                version = subprocess.run([sys.executable, "-E", "-B", str(scripts / tool), "--version"],
                                         cwd=job, env=env, capture_output=True, text=True)
                self.assertEqual(version.returncode, 0, version.stderr)
                self.assertIn(meta["version"], version.stdout)
            for args in (
                ["protocol", "--json"],
                ["check", str(table), "--locale", "tr-TR", "--src-field", "en", "--dst-field", "tr-TR", "--fail-on-error"],
                ["run", str(table), "--locale", "tr-TR", "--draft-field", "tr-TR", "--context-map", str(job / "CONTEXT_MAP.md"),
                 "--workdir", "trial", "--dry-run"],
                ["budget", "trial/budget.jsonl"],
                ["export", "trial", "--locale", "tr-TR", "--template", str(table), "--dst-field", "tr-TR", "--out", "export"],
                ["status", "trial", "--json"],
            ):
                if args[0] == "run":
                    (job / "CONTEXT_MAP.md").write_text("The menu starts a game. The radio plays music.", encoding="utf-8")
                result = subprocess.run([*runner, *args], cwd=job, env=env, capture_output=True)
                self.assertEqual(result.returncode, 0, (args[0], result.stdout[-1200:], result.stderr))
            self.assertTrue((job / "export" / table.name).is_file())
