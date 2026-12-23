---
name: dd-pick-next-shell
description: "Pick the next shell whose dependencies are satisfied and carry it through planning: expand, refine, self-improve, halt. Use when the user asks to \"pick next shell\", \"next shell\", \"continue project\", \"what's next\", \"next implementation step\", or \"continue with the plan\"."
---

# Pick Next Shell

Pick the next shell from `<artifacts>/shells/` whose dependencies are satisfied, then carry it through the planning pipeline: expand → refine → self-improve → halt.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Scan shells and pick next
2. Run `$dd-expand-shell` skill
3. Run `$dd-refine-plan` skill
4. Run `$dd-self-improve` skill
5. Mark plan ready
6. Summarize and halt

## Step 1: Scan Shells and Pick Next

Check terminal conditions first:

- **No shells and no plans** — nothing to pick; stop
- **No shells, but plans exist with `status: done` for all** — the project is complete; stop
- **No shells, but plans exist with a non-`done` status** — there are unfinished plans; stop

If shells exist in `<artifacts>/shells/`, glob `<artifacts>/shells/*.md` and read each file's YAML frontmatter. A shell's `depends_on` entry is satisfied when `<artifacts>/plans/<dep-slug>.md` exists with `status: done` in its frontmatter.

- **Candidates** — shells whose `depends_on` are all satisfied
- **Blocked** — shells with one or more unsatisfied `depends_on`

If there are no candidates (everything is blocked), report which shells are blocked and which dependencies they're waiting on, then stop.

If multiple candidates exist, pick the one with the lowest shell number (from the `NN-` prefix `$dd-draft-shells` gives each file). If ambiguous, use `request_user_input` to let the user choose.

State the picked shell path and its dependencies before continuing.

## Step 2: Run `$dd-expand-shell` Skill

Run the `$dd-expand-shell` skill, passing the shell file path. Capture the resulting plan path for Step 3.

## Step 3: Run `$dd-refine-plan` Skill

Run the `$dd-refine-plan` skill with the plan path from Step 2.

## Step 4: Run `$dd-self-improve` Skill

Run the `$dd-self-improve` skill to compound planning learnings.

## Step 5: Mark Plan Ready

Update the plan's YAML frontmatter to `status: ready`.

## Step 6: Summarize and Halt

Present a brief summary of the finished plan: the essence of what it builds and the key decisions behind it, short enough to read at a glance so the user does not have to open the full plan file. When the plan delivers user-facing value, also present a short list of user stories capturing what someone gains from it. Skip the stories for changes with no user-facing gain, such as internal refactors or infrastructure work. Fit both to the plan rather than a fixed template.

Then halt with this message:

> Plan ready at `<plan path>`.
>
> Planning context is likely full, and the plan is comprehensive enough to continue fresh. Start a fresh Codex session with `/new`, then run `$dd-implement-plan <slug>` to implement. After that, run `$dd-pick-next-shell` again for the next shell.

## Rules

- Do not edit plan files directly. Revisions go through `$dd-refine-plan`.
- Never modify the spec file.
- Do not attempt to auto-implement. The user drives implementation with `$dd-implement-plan` in a fresh session.
- If a shell file is missing or has invalid frontmatter, halt and report.
