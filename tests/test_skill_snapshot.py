import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.install_skills import git


class SkillSnapshotTests(unittest.TestCase):
    def test_snapshot_uses_manifest_checkout_head_and_never_partially_publishes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            source.mkdir()
            git(source, "init", "-q")
            scripts = source / "scripts"
            scripts.mkdir()
            cli = scripts / "install_skills.py"
            shutil.copyfile(Path(__file__).resolve().parents[1] / "scripts/install_skills.py", cli)
            home = root / "home"
            home.mkdir()

            def export(dest):
                return subprocess.run([sys.executable, cli, "--snapshot", dest], cwd=root,
                                      env={**os.environ, "HOME": str(home)}, text=True, capture_output=True)

            skill = source / "skills/demo"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("committed")
            git(source, "add", "skills")
            git(source, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "commit", "-qm", "seed")
            (skill / "SKILL.md").write_text("local edit")
            manifest = source / "skills-manifest.json"
            manifest.write_text('{"local":["skills/*"],"external":{}}')
            dest = root / "run"
            result = export(dest)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((dest / "skills/demo/SKILL.md").read_text(), "committed")
            sources = json.loads((dest / "sources.json").read_text())
            self.assertEqual(sources["skills"], ["demo"])
            self.assertEqual(sources["revisions"]["local"], git(source, "rev-parse", "HEAD", capture=True).strip())
            self.assertNotEqual(export(dest).returncode, 0)
            manifest.write_text('{"local":["skills/missing"],"external":{}}')
            failed = export(root / "incomplete")
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("No skills match", failed.stderr)
            self.assertFalse((root / "incomplete").exists())
            self.assertFalse((home / ".copilot").exists())
