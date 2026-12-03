from __future__ import annotations

import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.install_skills import git, install, stage_skills


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class BootstrapTests(unittest.TestCase):
    def test_stages_only_active_bundles_and_their_supporting_files(self):
        with TemporaryDirectory() as temp:
            work = Path(temp)
            repo = work / "repo"
            repo.mkdir()
            git(repo, "init", "--quiet")
            write(repo / "skills/engineering/demo/SKILL.md", "active")
            write(repo / "skills/engineering/demo/scripts/run.sh", "#!/bin/sh\n").chmod(0o755)
            write(repo / "skills/in-progress/draft/SKILL.md", "beta")
            write(repo / "skills/deprecated/retired/SKILL.md", "deprecated")
            git(repo, "add", "skills")
            tree = git(repo, "write-tree", capture=True).strip()
            write(repo / "skills/engineering/demo/SKILL.md", "uncommitted edit")

            skills = stage_skills(repo, tree, ["skills/engineering"], work / "stage")

            self.assertEqual([skill.name for skill in skills], ["demo"])
            self.assertEqual((skills[0] / "SKILL.md").read_text(), "active")
            self.assertTrue((skills[0] / "scripts/run.sh").stat().st_mode & 0o100)

    def test_dry_run_and_rerun_leave_existing_skills_untouched(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()) as output:
            work = Path(temp)
            source = write(work / "source/demo/SKILL.md", "skill").parent
            destination = work / "installed"
            unrelated = write(destination / "other/SKILL.md", "keep")

            install({"demo": source}, destination, dry_run=True)
            self.assertFalse((destination / "demo").exists())
            install({"demo": source}, destination, dry_run=False)
            installed = destination / "demo/SKILL.md"
            self.assertEqual(installed.read_text(), "skill")
            install({"demo": source}, destination, dry_run=False)

            self.assertIn("unchanged demo", output.getvalue())
            self.assertEqual(unrelated.read_text(), "keep")

    def test_conflict_prevents_any_install(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()):
            work = Path(temp)
            first = write(work / "source/add/SKILL.md", "new").parent
            second = write(work / "source/conflict/SKILL.md", "skill").parent
            destination = work / "installed"
            existing = write(destination / "conflict/SKILL.md", "edited")

            with self.assertRaisesRegex(ValueError, "nothing was installed"):
                install({"add": first, "conflict": second}, destination, dry_run=False)

            self.assertFalse((destination / "add").exists())
            self.assertEqual(existing.read_text(), "edited")
