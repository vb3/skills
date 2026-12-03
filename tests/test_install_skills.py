from __future__ import annotations

import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.install_skills import git, install, stage_skills


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


class BootstrapTests(unittest.TestCase):
    def test_stages_selected_skills_and_groups_with_supporting_files(self):
        with TemporaryDirectory() as temp:
            work = Path(temp)
            repo = work / "repo"
            repo.mkdir()
            git(repo, "init", "--quiet")
            write(repo / "skills/engineering/demo/SKILL.md", "active")
            write(repo / "skills/engineering/demo/scripts/run.sh", "#!/bin/sh\n").chmod(0o755)
            write(repo / "skills/engineering/nested/unselected/SKILL.md", "too deep")
            write(repo / "skills/productivity/selected/SKILL.md", "selected")
            write(repo / "skills/productivity/omitted/SKILL.md", "omitted")
            write(repo / "skills/in-progress/draft/SKILL.md", "beta")
            write(repo / "skills/deprecated/retired/SKILL.md", "deprecated")
            git(repo, "add", "skills")
            tree = git(repo, "write-tree", capture=True).strip()
            write(repo / "skills/engineering/demo/SKILL.md", "uncommitted edit")

            with redirect_stderr(StringIO()) as warnings:
                skills = stage_skills(
                    repo, tree, ["skills/engineering/*", "skills/productivity/selected", "skills/removed"],
                    work / "stage",
                )

            self.assertEqual([skill.name for skill in skills], ["demo", "selected"])
            self.assertEqual((skills[0] / "SKILL.md").read_text(), "active")
            self.assertTrue((skills[0] / "scripts/run.sh").stat().st_mode & 0o100)
            self.assertIn("No skills match skills/removed", warnings.getvalue())

    def test_dry_run_leaves_a_fresh_home_untouched(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()) as output:
            work = Path(temp)
            source = write(work / "source/demo/SKILL.md", "skill").parent
            destination = work / ".copilot/skills"

            install({"demo": source}, destination, dry_run=True)

            self.assertFalse(destination.parent.exists())
            self.assertIn("Would install 1 skill(s).", output.getvalue())

    def test_sync_mirrors_selection_and_preserves_siblings(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()) as output:
            work = Path(temp)
            new = write(work / "new/demo/SKILL.md", "version 2").parent
            added = write(work / "new/added/SKILL.md", "new skill").parent
            destination = work / ".copilot/skills"
            target = destination / "demo"
            write(target / "SKILL.md", "manual copy")
            write(target / "old-reference.md", "obsolete")
            removed = write(destination / "removed/SKILL.md", "not selected")
            config = write(destination.parent / "config.json", "leave alone")

            selection = {"demo": new, "added": added}
            install(selection, destination, dry_run=True)
            self.assertIn("Would replace 1 skill(s).", output.getvalue())
            self.assertIn("Would remove 1 skill(s).", output.getvalue())
            self.assertEqual((target / "SKILL.md").read_text(), "manual copy")
            self.assertFalse((destination / "added").exists())
            self.assertTrue(removed.exists())

            install(selection, destination, dry_run=False)

            self.assertEqual((target / "SKILL.md").read_text(), "version 2")
            self.assertFalse((target / "old-reference.md").exists())
            self.assertEqual((destination / "added/SKILL.md").read_text(), "new skill")
            self.assertEqual({path.name for path in destination.iterdir()}, {"demo", "added"})
            self.assertEqual(config.read_text(), "leave alone")
            self.assertEqual({path.name for path in destination.parent.iterdir()}, {"config.json", "skills"})

    def test_failed_swap_restores_old_directory(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()):
            work = Path(temp)
            source = write(work / "source/add/SKILL.md", "new").parent
            destination = work / "installed"
            existing = write(destination / "old/SKILL.md", "keep on failure")
            rename = Path.rename

            def fail_publish(path: Path, target: Path) -> Path:
                if path.name == "replacement":
                    raise OSError("swap failed")
                return rename(path, target)

            with patch.object(Path, "rename", fail_publish):
                with self.assertRaisesRegex(OSError, "swap failed"):
                    install({"add": source}, destination, dry_run=False)

            self.assertEqual(existing.read_text(), "keep on failure")
            self.assertEqual(list(destination.iterdir()), [existing.parent])
            self.assertEqual({path.name for path in work.iterdir()}, {"installed", "source"})
