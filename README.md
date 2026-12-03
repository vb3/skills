# skills

Personal AI agent skills.

Each active skill lives in its own directory under `skills/`, containing a `SKILL.md`
that describes when and how the agent should use it, plus any supporting files
(scripts, templates, references).

## Bootstrap a new environment

With Git and Python 3.12+, run from this repository's checkout:

```bash
python3 scripts/install_skills.py --dry-run
python3 scripts/install_skills.py
```

This installs standalone skills into `~/.copilot/skills`, available across local
repositories. It takes the personal skills under `skills/` from the checkout's
committed `HEAD`, plus Ponytail, Matt Pocock's `engineering`, `productivity`,
and `misc` skills, and diagram-design at the pinned commits in
[`profiles/personal.json`](profiles/personal.json). Deprecated and
in-progress folders are outside the selected skill roots.

The preview fetches the same pinned bundles but writes nothing to the skills
directory. Both commands leave unrelated skills and identical bundles alone
and stop before installing anything if a selected name conflicts. Neither runs
bundled scripts, installs plugins or hooks, nor changes project configuration.
Review upstream changes before editing the pins. On an existing environment,
remove or move a conflicting copy deliberately before reinstalling; avoid
installing the same skills through both a plugin and this profile.
Start a new Copilot session after installing so it discovers the new skills.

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
