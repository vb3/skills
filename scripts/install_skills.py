#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory, mkdtemp


ROOT = Path(__file__).resolve().parents[1]


def git(repo: Path, *args: str, capture: bool = False) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout or ""


def stage_skills(repo: Path, commit: str, selectors: list[str], stage: Path) -> list[Path]:
    if not isinstance(selectors, list) or not all(isinstance(s, str) and s for s in selectors):
        raise ValueError("Skill selectors must be a list of non-empty directory paths")
    if not selectors:
        return []

    dirs = sorted({selector.removesuffix("/*") for selector in selectors})
    files = git(repo, "ls-tree", "-r", "--name-only", "-z", commit, "--", *dirs, capture=True)
    selected = set(selectors)
    unmatched = selected.copy()
    bundles: set[str] = set()
    for path in map(PurePosixPath, files.split("\0")):
        if path.name != "SKILL.md":
            continue
        bundle = path.parent.as_posix()
        if matches := selected & {bundle, f"{path.parent.parent.as_posix()}/*"}:
            bundles.add(bundle)
            unmatched.difference_update(matches)
    if unmatched:
        print(f"Warning: No skills match {', '.join(sorted(unmatched))} at {commit}", file=sys.stderr)
    if not bundles:
        return []

    stage.mkdir()
    archive_path = stage / "skills.tar"
    git(repo, "archive", "--format=tar", f"--output={archive_path}", commit, "--", *sorted(bundles))
    with tarfile.open(archive_path) as archive:
        members = archive.getmembers()
        if any(not (member.isfile() or member.isdir()) for member in members):
            raise ValueError(f"Skill bundles must not contain links or special files ({commit})")
        archive.extractall(stage, members=members, filter="data")

    skills = [stage / path for path in sorted(bundles)]
    for skill in skills:
        if not (skill / "SKILL.md").is_file():
            raise ValueError(f"Missing SKILL.md in archived bundle {skill.name} at {commit}")
    return skills


def destination_exists(destination: Path) -> bool:
    if destination.is_symlink() or destination.is_junction():
        raise ValueError(f"Refusing to replace a linked skills directory: {destination}")
    if destination.exists() and not destination.is_dir():
        raise ValueError(f"Not a regular skills directory: {destination}")
    return destination.is_dir()


def replace_skills(skills: dict[str, Path], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(prefix=".skills-bootstrap-", dir=destination.parent))
    backup = work / "previous"
    try:
        replacement = work / "replacement"
        replacement.mkdir()
        for name, source in sorted(skills.items()):
            shutil.copytree(source, replacement / name)

        try:
            if destination_exists(destination):
                destination.rename(backup)
            replacement.rename(destination)
        except (OSError, KeyboardInterrupt):
            if backup.exists() and not destination.exists():
                backup.rename(destination)
            raise
        if backup.exists():
            shutil.rmtree(backup)
    finally:
        # If restoration fails, keep the previous copy in the staging directory.
        if not backup.exists():
            shutil.rmtree(work)


def install(skills: dict[str, Path], destination: Path, *, dry_run: bool) -> None:
    existing = {path.name for path in destination.iterdir()} if destination_exists(destination) else set()
    additions = skills.keys() - existing
    replacements = skills.keys() & existing
    removals = existing - skills.keys()
    print(f"Destination: {destination}")
    for action, names in (("add", additions), ("replace", replacements), ("remove", removals)):
        for name in sorted(names):
            print(f"  {action:<8}  {name}")
    if not dry_run:
        replace_skills(skills, destination)
    print(f"{'Would install' if dry_run else 'Installed'} {len(additions)} skill(s).")
    print(f"{'Would replace' if dry_run else 'Replaced'} {len(replacements)} skill(s).")
    print(f"{'Would remove' if dry_run else 'Removed'} {len(removals)} skill(s).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync the skills in skills-manifest.json.")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing any skills.")
    args = parser.parse_args()

    try:
        manifest = json.loads((ROOT / "skills-manifest.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="copilot-skills-") as temp:
            work = Path(temp)
            commit = git(ROOT, "rev-parse", "HEAD", capture=True).strip()
            print(f"Local checkout @ {commit}", flush=True)
            local = stage_skills(ROOT, commit, manifest["local"], work / "local")
            skills = {skill.name: skill for skill in local}
            if len(skills) != len(local):
                raise ValueError("Duplicate skill names in the local selection")
            for index, (repository, selectors) in enumerate(manifest["external"].items()):
                repo = work / f"source-{index}"
                repo.mkdir()
                git(repo, "init", "--quiet")
                git(
                    repo, "fetch", "--quiet", "--depth=1", "--no-tags",
                    f"https://github.com/{repository}.git", "HEAD",
                )
                commit = git(repo, "rev-parse", "FETCH_HEAD", capture=True).strip()
                print(f"{repository} @ {commit}", flush=True)
                for skill in stage_skills(repo, commit, selectors, work / f"bundle-{index}"):
                    if skill.name in skills:
                        raise ValueError(f"Duplicate skill name {skill.name!r} from {repository}")
                    skills[skill.name] = skill
            install(skills, Path.home() / ".copilot" / "skills", dry_run=args.dry_run)
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
