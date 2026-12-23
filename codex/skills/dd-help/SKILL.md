---
name: dd-help
description: "Recommend the next Daily-Dev skill from where the work stands (branch, uncommitted changes, open PR, plans, specs, handoffs) or from a stated goal, tell apart skills that sound alike, and point to fixes for common Daily-Dev problems. Recommends without running any skill. Use when the user asks \"which skill should I use\", \"what should I run next\", \"dd help\", \"what does daily-dev have for X\", or \"which dd skill does X\", or \"how do I use daily-dev\"."
---

# Daily-Dev Help

Recommend the Daily-Dev skill that fits where the work stands, as one ready-to-run invocation, without running it: many skills launch subagents or other models, so starting one is the user's call.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

Optional: the invocation input (the text after the skill name, from the user or a calling skill) holds the user's goal or question.

## Step 1: Read the Skill Catalog

Find the installed skills folder first. Look for the `daily-dev` command-line tool: `command -v daily-dev`, then `"$(uv tool dir --bin)/daily-dev"` when that file is executable. Below, `daily-dev` means the one found. With it, run `daily-dev status --json`: `installs.codex` is the install that applies here, with its `skills` folder and its `record`. When `installs.codex` is null and the output has no `warnings`, Daily-Dev is not installed for Codex here: say so, recommend `$dd-check-daily-dev`, and recommend no other skill.

When the tool is missing, the command fails, or its `warnings` say it could not read an install, find the folder by hand. For a Repository install of the current repository, it is `<root>/.agents/skills/`: such an install is a file in `~/.daily-dev/projects/` whose `codex.root` is the repository's top level (`git rev-parse --show-toplevel`) or, in a linked worktree, its main checkout (the parent of `git rev-parse --path-format=absolute --git-common-dir`, or, in a bare repository (first `git worktree list --porcelain` entry marked `bare`), the current worktree's own top-level, since a bare repository has no checkout at that parent). Otherwise the folder is `~/.agents/skills/`. The record is that project file for a Repository install, and `~/.daily-dev/config.json` otherwise.

Read the live index rather than relying on memory: `~/.daily-dev/repo/codex/SKILL-INDEX.md` when it exists, otherwise the `description` lines of the installed `dd-*/SKILL.md` files in that folder. Recommend only skills installed in that folder; for a skill listed in the index but not installed, name it and say it needs installing first (for an excluded skill, remove it from `codex.excludeSkills` in that install's record and run `$dd-update-daily-dev`).

## Step 2: Read Where the Work Stands

Skip this step when the question is only about what a skill does or how two skills differ.

Run these read-only checks:

- the current branch, the default branch, and uncommitted changes (`git status --short`);
- the open PR for the branch (`gh pr list --head <branch> --state open --json number,url,reviewDecision`); a failing call means the PR state is unknown, not that there is no PR;
- for an open PR, its checks (`gh pr checks <N>`, which exits 8 while checks are pending and non-zero when one fails, so read its output rather than its exit code) and its recent comments and reviews (`gh pr view <N> --json comments,reviews`);
- the newest handoff in `.daily-dev/handoff/` (handoffs never move to the artifact root), the `status:` frontmatter of each plan in `<artifacts>/plans/`, the specs in `<artifacts>/specs/`, which shells in `<artifacts>/shells/` have no plan of the same name, and whether `<artifacts>/improvements.md` has entries.

## Step 3: Recommend

Read [references/state-map.md](references/state-map.md). Match the question against it:

- **A next-step question:** place the work with the "Where the Work Stands" table.
- **A capability question:** find the skill in the catalog whose description covers it, and use the "Skills That Sound Alike" table when two could fit.
- **A problem:** use the "Troubleshooting" table.
- **Where team rules go:** a question about where the team's rules for planning, implementing, testing, reviewing, or shipping belong, or how to make every teammate's agent follow them, gets `$dd-playbook`: `init` when `<artifacts>/playbook/PLAYBOOK.md` does not exist, `add` when it does, and `check` when it exists but the root `CLAUDE.md` or `AGENTS.md` lacks its `## Playbook` pointer.

Answer with:

1. The recommended invocation, ready to paste, with the user's goal filled in, for example `$dd-planning add rate limiting to the upload endpoint`.
2. One sentence on why it fits, naming the state that decided it.
3. At most two alternatives, each with the condition under which it fits better.

When no Daily-Dev skill fits, say so plainly rather than stretching one. Do not run the recommended skill; when the user asks for it, invoke it as a new request.

Then update or check the active plan and proceed to any remaining task.
