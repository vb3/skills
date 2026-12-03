#!/usr/bin/env python3
from __future__ import annotations

import argparse
import filecmp
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]


def git(repo: Path, *args: str, capture: bool = False) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout or ""


def stage_skills(repo: Path, commit: str, roots: list[str], stage: Path) -> list[Path]:
    files = git(repo, "ls-tree", "-r", "--name-only", "-z", commit, "--", *roots, capture=True)
    paths: dict[str, list[str]] = {}
    for path in map(PurePosixPath, files.split("\0")):
        root = path.parent.parent.as_posix()
        if path.name == "SKILL.md" and root in roots:
            paths.setdefault(root, []).append(path.parent.as_posix())
    if missing := set(roots) - paths.keys():
        raise ValueError(f"No skills found under {', '.join(sorted(missing))} at {commit}")

    bundles = sorted(path for group in paths.values() for path in group)
    stage.mkdir()
    archive_path = stage / "skills.tar"
    git(repo, "archive", "--format=tar", f"--output={archive_path}", commit, "--", *bundles)
    with tarfile.open(archive_path) as archive:
        members = archive.getmembers()
        if any(not (member.isfile() or member.isdir()) for member in members):
            raise ValueError(f"Skill bundles must not contain links or special files ({commit})")
        archive.extractall(stage, members=members, filter="data")

    skills = [stage / path for path in bundles]
    for skill in skills:
        if not (skill / "SKILL.md").is_file():
            raise ValueError(f"Missing SKILL.md in archived bundle {skill.name} at {commit}")
    return skills


def matches(source: Path, target: Path) -> bool:
    if target.is_symlink():
        return False
    if source.is_file():
        return (
            target.is_file()
            and (source.stat().st_mode & 0o111) == (target.stat().st_mode & 0o111)
            and filecmp.cmp(source, target, shallow=False)
        )
    return (
        target.is_dir()
        and {child.name for child in source.iterdir()} == {child.name for child in target.iterdir()}
        and all(matches(child, target / child.name) for child in source.iterdir())
    )


def install(skills: dict[str, Path], destination: Path, *, dry_run: bool) -> None:
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise ValueError(f"Not a regular skills directory: {destination}")

    pending = []
    conflicts = []
    print(f"Destination: {destination}")
    for name, source in sorted(skills.items()):
        target = destination / name
        if not target.is_symlink() and not target.exists():
            pending.append((source, target))
            print(f"  add       {name}")
        elif matches(source, target):
            print(f"  unchanged {name}")
        else:
            conflicts.append(name)
            print(f"  conflict  {name}")

    if conflicts:
        raise ValueError("Skill destinations differ or are symlinks; nothing was installed")
    if not dry_run and pending:
        destination.mkdir(parents=True, exist_ok=True)
        for source, target in pending:
            shutil.copytree(source, target)
    print(f"{'Would install' if dry_run else 'Installed'} {len(pending)} skill(s).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the personal Copilot skills profile.")
    parser.add_argument("--dry-run", action="store_true", help="Preview without installing skills.")
    args = parser.parse_args()

    try:
        profile = json.loads((ROOT / "profiles/personal.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="copilot-skills-") as temp:
            work = Path(temp)
            commit = git(ROOT, "rev-parse", "HEAD", capture=True).strip()
            print(f"vb3/skills (local HEAD) @ {commit}", flush=True)
            personal = stage_skills(ROOT, commit, ["skills"], work / "personal")
            skills = {skill.name: skill for skill in personal}
            for index, (repository, source) in enumerate(profile.items()):
                commit = source["commit"]
                if not re.fullmatch(r"[0-9a-f]{40}", commit):
                    raise ValueError(f"{repository} must be pinned to a full commit SHA")
                print(f"{repository} @ {commit}", flush=True)
                repo = work / f"source-{index}"
                repo.mkdir()
                git(repo, "init", "--quiet")
                git(
                    repo, "fetch", "--quiet", "--depth=1", "--no-tags",
                    f"https://github.com/{repository}.git", commit,
                )
                for skill in stage_skills(repo, commit, source["roots"], work / f"bundle-{index}"):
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
