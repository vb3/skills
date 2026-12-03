#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os.path
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory, mkdtemp


ROOT = Path(__file__).resolve().parents[1]
MANAGED_MARKER = ".vb3-skills-managed"


def git(repo: Path, *args: str, capture: bool = False) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    ).stdout or ""


def stage_skills(repo: Path, commit: str, selectors: list[str], stage: Path, *, strict: bool = False) -> list[Path]:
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
        message = f"No skills match {', '.join(sorted(unmatched))} at {commit}"
        if strict:
            raise ValueError(message)
        print(f"Warning: {message}", file=sys.stderr)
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


def is_managed(skill: Path) -> bool:
    if skill.is_symlink() or skill.is_junction() or not skill.is_dir():
        return False
    marker = skill / MANAGED_MARKER
    return not marker.is_symlink() and marker.is_file() and marker.read_bytes() == skill.name.encode()


def replace_skills(skills: dict[str, Path], destination: Path, to_backup: set[str]) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    work = Path(mkdtemp(prefix=".skills-bootstrap-", dir=destination.parent))
    backup = work / "previous"
    try:
        replacement = work / "replacement"
        replacement.mkdir()
        for name, source in sorted(skills.items()):
            staged = replacement / name
            shutil.copytree(source, staged)
            with (staged / MANAGED_MARKER).open("xb") as marker:
                marker.write(name.encode())

        if not destination_exists(destination):
            replacement.rename(destination)
            return

        backup.mkdir()
        try:
            for name in sorted(to_backup):
                (destination / name).rename(backup / name)
            for name in sorted(skills):
                target = destination / name
                if target.exists(follow_symlinks=False):
                    raise FileExistsError(f"Refusing to overwrite an unplanned entry: {target}")
                (replacement / name).rename(target)
        except (OSError, KeyboardInterrupt):
            for name in skills:
                if not (replacement / name).exists():
                    (destination / name).rename(replacement / name)
            for previous in backup.iterdir():
                previous.rename(destination / previous.name)
            backup.rmdir()
            raise
        shutil.rmtree(backup)
    finally:
        # If restoration fails, keep the backups in the staging directory.
        if not backup.exists():
            shutil.rmtree(work)


def install(skills: dict[str, Path], destination: Path, *, dry_run: bool) -> None:
    existing = {path.name for path in destination.iterdir()} if destination_exists(destination) else set()
    additions = skills.keys() - existing
    replacements = skills.keys() & existing
    removals = {name for name in existing - skills.keys() if is_managed(destination / name)}
    for name in additions:
        target = destination / name
        if target.exists(follow_symlinks=False):
            # A different spelling can resolve to the same entry on this filesystem.
            entry = target.lstat()
            if not any(os.path.samestat(entry, (destination / old).lstat()) for old in removals):
                raise ValueError(f"Skill {name!r} conflicts with an existing entry in {destination}")
    print(f"Destination: {destination}")
    for action, names in (("add", additions), ("replace", replacements), ("remove", removals)):
        for name in sorted(names):
            print(f"  {action:<8}  {name}")
    if not dry_run and (skills or removals):
        replace_skills(skills, destination, replacements | removals)
    print(f"{'Would install' if dry_run else 'Installed'} {len(additions)} skill(s).")
    print(f"{'Would replace' if dry_run else 'Replaced'} {len(replacements)} skill(s).")
    print(f"{'Would remove' if dry_run else 'Removed'} {len(removals)} skill(s).")


def resolve_skills(root: Path, manifest: dict, work: Path, *, strict: bool = False) -> tuple[dict[str, Path], dict[str, str]]:
    skills, revisions = {}, {}
    for index, (repository, selectors) in enumerate([("local", manifest["local"]), *manifest["external"].items()]):
        repo, ref = root, "HEAD"
        if repository != "local":
            repo, ref = work / f"source-{index}", "FETCH_HEAD"
            repo.mkdir()
            git(repo, "init", "--quiet")
            git(repo, "fetch", "--quiet", "--depth=1", "--no-tags", f"https://github.com/{repository}.git", "HEAD")
        commit = git(repo, "rev-parse", ref, capture=True).strip()
        revisions[repository] = commit
        print(f"{repository} @ {commit}", flush=True)
        for skill in stage_skills(repo, commit, selectors, work / f"bundle-{index}", strict=strict):
            if skill.name in skills:
                raise ValueError(f"Duplicate skill name {skill.name!r} from {repository}")
            skills[skill.name] = skill
    return skills, revisions


def snapshot(root: Path, destination: Path) -> None:
    """Publish a new, run-scoped catalog without touching either repository or home skills."""
    manifest = (root / "skills-manifest.json").read_bytes()
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"Snapshot already exists: {destination}")
    with TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp)
        skills, revisions = resolve_skills(root, json.loads(manifest), work, strict=True)
        if not skills:
            raise ValueError("The manifest selected no skills")
        catalog = work / "catalog"
        (catalog / "skills").mkdir(parents=True)
        for name, source in skills.items():
            shutil.copytree(source, catalog / "skills" / name)
        (catalog / "sources.json").write_text(json.dumps({
            "manifestSha256": hashlib.sha256(manifest).hexdigest(),
            "revisions": revisions, "skills": sorted(skills),
        }, indent=2) + "\n", encoding="utf-8")
        catalog.rename(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync the skills in skills-manifest.json.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="Preview without writing any skills.")
    modes.add_argument("--snapshot", type=Path, metavar="DIRECTORY",
                       help="Export skills/ and sources.json to a new directory instead of syncing personal skills.")
    args = parser.parse_args()

    try:
        if args.snapshot is not None:
            snapshot(ROOT, args.snapshot)
            print(f"Exported skill snapshot to {args.snapshot}")
            return 0
        manifest = json.loads((ROOT / "skills-manifest.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix="copilot-skills-") as temp:
            skills, _ = resolve_skills(ROOT, manifest, Path(temp))
            install(skills, Path.home() / ".copilot" / "skills", dry_run=args.dry_run)
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
