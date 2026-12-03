# skills

Personal AI agent skills.

Each active skill lives in its own directory under `skills/`, containing a `SKILL.md`
that describes when and how the agent should use it, plus any supporting files
(scripts, templates, references).

## Sync skills

With Git and Python 3.12+, run from this repository's checkout:

```bash
python3 scripts/install_skills.py --dry-run
python3 scripts/install_skills.py
```

[`skills-manifest.json`](skills-manifest.json) selects which skills this
installer manages in `~/.copilot/skills`:

- `local` selects skills from this checkout's committed `HEAD`. `skills/*`
  includes every skill directly under `skills/`.
- `external` lists GitHub repositories and which skills to install from the
  latest commit on each repository's default branch. A path like
  `skills/diagram-design` selects one skill; `skills/engineering/*` selects
  every skill directly in that group.

The manifest includes Ponytail, Matt Pocock's `engineering`, `productivity`,
and `misc` skills (not the deprecated or in-progress groups), diagram-design,
Kent C. Dodds's `friction-log`, and Microsoft's core Azure, Azure Cost,
Azure Observability, and Foundry IQ skill packs. Edit the manifest to change
what a new environment gets.

**Sync leaves unrelated skills, files, and links alone.** If the manifest
selects an existing name, sync replaces that entry with a fresh copy, overwriting
any local edits. It replaces a same-name link, not its target. Sync refuses to
run if `~/.copilot/skills` itself is a link.

Each installed bundle contains a `.vb3-skills-managed` marker recording its
name. On rerun, sync removes a marked bundle if the manifest no longer selects
it, including when a `/*` selector loses a skill upstream. Older installs have
no marker: the first sync adopts matching names and leaves unmatched ones
alone. If a selector matches nothing, the script warns and treats it as empty.
Use `--dry-run` to preview additions, replacements, and removals without
changing anything.

The script does not run bundled scripts, install plugins or hooks, or change
project configuration. It does not check for copies installed elsewhere, so
avoid installing the same skill through both this manifest and a plugin or
extension. For example, GitHub Copilot for Azure installs skills in
`~/.agents/skills`, which this script does not touch. Start a new Copilot session
after installing or updating so it discovers the changes.

## Export a skill snapshot

Use `--snapshot` when another tool needs the manifest-selected skills without
changing your personal install:

```bash
python3 scripts/install_skills.py --snapshot /path/to/new-catalog
```

The parent directory must exist and `new-catalog` must not. The command creates
`skills/<name>/` with each bundle's supporting files and `sources.json` with
the manifest SHA-256, resolved Git revisions, and skill names. Local skills
come from this checkout's committed `HEAD` regardless of the caller's working
directory. A snapshot fails if a selector is unmatched or no skills are
selected; a failed export doesn't publish a partial catalog.

## Skills

| Skill | What it does |
| --- | --- |
| [`azure-fastapi-easy-auth`](skills/azure-fastapi-easy-auth/) | Scaffold, secure, deploy, and troubleshoot FastAPI on Azure Functions or App Service behind Microsoft Entra Easy Auth. Covers authsettingsV2 Bicep, azd deployment, delegated vs app-only access, and 401 or 403 triage. |
| [`local-hve-core`](skills/local-hve-core/) | Wire or unwire a project-local HVE-Core clone for VS Code and Copilot CLI without installing the marketplace extension or registering components globally. |
| [`skill-authoring`](skills/skill-authoring/) | Author, review, and debug the skills in this repo. Decides what belongs in a bundled script versus prose, keeps descriptions triggerable, and validates structure. |
| [`tdd-with-agents`](skills/tdd-with-agents/) | Decide whether test-first work is worth it when an agent writes the code, and run the workflow that replaces it. Covers where the human checkpoint goes and how to tell if agent-written tests are a real safety net. |

`azure-fastapi-easy-auth`, `local-hve-core`, and `skill-authoring` bundle
executable scripts with unit tests, because their work is deterministic.
`tdd-with-agents` is a judgment skill and stays prose.

## Deprecated skills

- [`model-routing`](deprecated/model-routing/): Use the harness's automatic model
  selection for routine work. Pin a model only when required or when measurements
  justify an override.

## Structure

```
skills/
  <skill-name>/
    SKILL.md        # name, description, and instructions
    ...             # optional supporting files
```

## Adding a skill

1. Create a directory under `skills/` named for the skill (kebab-case).
2. Add a `SKILL.md` with a clear name, a description of when to use it, and steps.
3. Add `evals/evals.json` with realistic prompts, expected outputs, and
   objective expectations. Include representative success cases and difficult
   edge cases, then compare runs with and without the skill using
   `skill-creator`.
4. Keep skills tool-agnostic where possible so they work across agents.
5. Run the structural validator before committing:

   ```bash
   python3 skills/skill-authoring/scripts/validate_skill.py skills/*/
   ```

See [`skill-authoring`](skills/skill-authoring/) for the guidance behind these
steps, including when a procedure should become a script instead of prose.
