---
name: dd-check-daily-dev
description: "Check the health of the Daily-Dev installation for Claude Code: prerequisites, the local repo, config and pending migrations, installed skills, settings, and optional hooks and rules. Reports every problem, then offers to fix the fixable ones. Use when the user asks to \"check daily-dev\", \"daily-dev doctor\", \"is daily-dev set up correctly\", \"why is a daily-dev skill missing\", \"verify my daily-dev install\", or \"diagnose daily-dev\"."
---

# Check Daily-Dev

Check the Daily-Dev installation for Claude Code and report what is missing, outdated, or misconfigured. Checking changes nothing; fixes run only for the problems the user picks. The local repo's [`SETUP.md`](../../SETUP.md) (at `~/.daily-dev/repo/claude/SETUP.md`) is the reference for what a complete installation looks like, and each fix follows the matching setup step.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Run the checks
2. Report
3. Fix the chosen problems

## Step 1: Run the Checks

Run each check read-only and record the result as **ok**, **problem** (with the evidence and the setup step that fixes it), or **skipped** (with the reason).

1. **Prerequisites:** `git`, `jq`, and `gh` are on the `PATH`, and `gh auth status` succeeds. `codex` is on the `PATH` (recommended: peer review uses it), unless `~/.daily-dev/bin/dd-config get peerReview.mode` reports `peerReview.mode` (default `auto`) as `off`; then it is not needed.
2. **Local repo:** `~/.daily-dev/repo` is a git repository with the remote that `repoMode` in `~/.daily-dev/config.json` implies. Note how far `claude.lastUpdateHead` is behind the repo's `HEAD`.
3. **Config:** `~/.daily-dev/config.json` parses with `jq`, and `claude.configVersion` equals the highest version in `~/.daily-dev/repo/claude/MIGRATION.md`. A lower version means migrations are pending.
4. **Skills:** every skill folder in `~/.daily-dev/repo/claude/skills/`, minus `claude.excludeSkills`, exists in `~/.claude/skills/`. Count installed copies that differ from the repo (`diff -rq`), which are customized or outdated. List leftover folders whose names match a Daily-Dev skill without the `dd-` prefix, from before the skills were renamed.
5. **Settings:** `~/.claude/settings.json` parses and sets `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` to `"1"`. Every `##` section of `~/.daily-dev/repo/claude/ADDITIONS.md` appears as a section in `~/.claude/CLAUDE.md`.
6. **Optional hooks and rules:** for each feature enabled in the config (`claude.secretProtection`, `claude.taskContinuation`, `claude.permissionPresets`), its scripts exist and are executable in `~/.daily-dev/hooks/claude/`, its hooks are registered in `~/.claude/settings.json`, and every managed rule recorded in the config is still in the settings. A feature the config does not mention has not been offered yet.
7. **Global gitignore:** the file that `git config --global core.excludesfile` names ignores `.daily-dev`.
8. **Daily-Dev settings:** `~/.daily-dev/bin/dd-config` and `~/.daily-dev/bin/config.schema.json` exist and match `~/.daily-dev/repo/config/` (`cmp`). `~/.daily-dev/bin/dd-config validate`, run from the current repository so that its team and local layers are read too, reports no problems. Git must not track, and must ignore, every file under the main checkout's `.daily-dev/` that the resolver uses: `bin/dd-config`, `bin/config.schema.json`, and `config.local.json`. A tracked one is a problem, because anyone who can push could change it, and the resolver refuses to run a tracked project copy. A project copy that differs from the user copy is a note, not a problem: the repository pinned an older resolver on purpose.

## Step 2: Report

Output a table of the checks with their results, then list each problem with its evidence and fix. Lead with problems that break skills: missing skills, missing prerequisites, and pending migrations. If every check passes, say so, mark the remaining task deleted with `TaskUpdate`, and skip to the TaskList line at the end of Step 3.

## Step 3: Fix the Chosen Problems

Use `AskUserQuestion` with `multiSelect` to ask which problems to fix, listing the fixable ones; problems that need the user, such as installing a prerequisite or signing in to `gh`, are listed in the report with the command to run instead. If `~/.daily-dev/repo` does not exist, Daily-Dev is not installed through its setup guide, so there is nothing to repair step by step: tell the user to run the setup from the Daily-Dev repository's root README (which clones the repo to `~/.daily-dev/repo`), and offer only the fixes that do not depend on the repo. Otherwise fix each chosen problem by following the matching step in `~/.daily-dev/repo/claude/SETUP.md`:

- Missing skills: copy each one from the repo, as in the setup step that installs skills.
- Pending migrations or an outdated install: run the `/dd-update-daily-dev` skill, which runs the migrations and updates the skills together.
- Settings, additions, hooks, rules, and the gitignore entry: the corresponding setup step.
- Daily-Dev settings (check 8): a missing or outdated resolver, by the "Install the Settings Resolver" block in setup Step 1. Invalid settings, by the `/dd-config` skill, which sets or unsets them. A tracked file, by `git rm --cached` on it after the user agrees. A pinned project copy the user wants refreshed, by `/dd-config init`.
- Leftover unprefixed folders: remove them, to the system trash where one is available, after confirming each one is an old copy of a Daily-Dev skill and not a skill of the user's own.

After the fixes, re-run the checks for the problems that were fixed and report the result.

Then use the TaskList tool and proceed to any remaining task.

## Rules

- Steps 1 and 2 change nothing.
- Fix only the problems the user chose, and never overwrite a customized skill without asking.
