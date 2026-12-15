---
name: dd-check-daily-dev
description: "Check the health of the Daily-Dev installation for Codex: prerequisites, the local repo, config and pending migrations, installed skills, Codex settings, and the optional hooks. Reports every problem, then offers to fix the fixable ones. Use when the user asks to \"check daily-dev\", \"daily-dev doctor\", \"is daily-dev set up correctly\", \"why is a daily-dev skill missing\", \"verify my daily-dev install\", or \"diagnose daily-dev\"."
---

# Check Daily-Dev

Check the Daily-Dev installation for Codex and report what is missing, outdated, or misconfigured. Checking changes nothing; fixes run only for the problems the user picks. The local repo's [`SETUP.md`](../../SETUP.md) (at `~/.daily-dev/repo/codex/SETUP.md`) is the reference for what a complete installation looks like, and each fix follows the matching setup step.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Run the checks
2. Report
3. Fix the chosen problems

## Step 1: Run the Checks

Run each check read-only and record the result as **ok**, **problem** (with the evidence and the setup step that fixes it), **off (optional)** for an optional setting the user has not enabled, or **skipped** (with the reason).

1. **Prerequisites:** `git`, `jq`, and `gh` are on the `PATH`, and `gh auth status` succeeds. `claude` is on the `PATH` (recommended: peer review uses it), unless `~/.daily-dev/bin/dd-config get peerReview.mode` reports `peerReview.mode` (default `auto`) as `off`; then it is not needed.
2. **Local repo:** `~/.daily-dev/repo` is a git repository with the remote that `repoMode` in `~/.daily-dev/config.json` implies. Note how far `codex.lastUpdateHead` is behind the repo's `HEAD`.
3. **Config:** `~/.daily-dev/config.json` parses with `jq`, and `codex.configVersion` equals the highest version in `~/.daily-dev/repo/codex/MIGRATION.md`. A lower version means migrations are pending.
4. **Skills:** every skill folder in `~/.daily-dev/repo/codex/skills/`, minus `codex.excludeSkills`, exists in `~/.agents/skills/`. Count installed copies that differ from the repo (`diff -rq`), which are customized or outdated. List leftover folders whose names match a Daily-Dev skill without the `dd-` prefix, from before the skills were renamed.
5. **Codex settings in `~/.codex/config.toml`:** `tools.update_plan.enabled` is `true` (required: workflow skills track their steps with it). The optional settings from the setup guide, `default_mode_request_user_input` under `[features]` and `agents.max_threads`, are reported as on or off. Every section of `~/.daily-dev/repo/codex/ADDITIONS.md` appears in `~/.codex/AGENTS.md` or in the project's `AGENTS.md`.
6. **Optional hooks:** if `codex.secretProtection.enabled` is `true`, its scripts exist and are executable in `~/.daily-dev/hooks/codex/`, they are registered in `~/.codex/hooks.json`, and `hooks.state` in `~/.codex/config.toml` has a trusted entry for each; an untrusted hook does not run. If the config does not mention `codex.secretProtection`, the feature has not been offered yet.
7. **Global gitignore:** the file that `git config --global core.excludesfile` names ignores `.daily-dev`.
8. **Daily-Dev settings:** `~/.daily-dev/bin/dd-config` and `~/.daily-dev/bin/config.schema.json` exist and match `~/.daily-dev/repo/config/` (`cmp`). `~/.daily-dev/bin/dd-config validate`, run from the current repository so that its team and local layers are read too, reports no problems. Git must not track, and must ignore, every file under the main checkout's `.daily-dev/` that the resolver uses: `bin/dd-config`, `bin/config.schema.json`, and `config.local.json`. A tracked one is a problem, because anyone who can push could change it, and the resolver refuses to run a tracked project copy. A project copy that differs from the user copy is a note, not a problem: the repository pinned an older resolver on purpose.

## Step 2: Report

Output a table of the checks with their results, then list each problem with its evidence and fix. Lead with problems that break skills: missing skills, a disabled plan tool, missing prerequisites, and pending migrations. If every check passes, say so, call `update_plan` with a shortened step list that omits the remaining step, and skip to the continuation line at the end of Step 3.

## Step 3: Fix the Chosen Problems

Use `request_user_input` to ask which problems to fix, listing the fixable ones; problems that need the user, such as installing a prerequisite, signing in to `gh`, or trusting a hook in `/hooks`, are listed in the report with what to do instead. If `~/.daily-dev/repo` does not exist, Daily-Dev is not installed through its setup guide, so there is nothing to repair step by step: tell the user to run the setup from the Daily-Dev repository's root README (which clones the repo to `~/.daily-dev/repo`), and offer only the fixes that do not depend on the repo. Otherwise fix each chosen problem by following the matching step in `~/.daily-dev/repo/codex/SETUP.md`:

- Missing skills: copy each one from the repo, as in the setup step that installs skills.
- Pending migrations or an outdated install: run the `$dd-update-daily-dev` skill, which runs the migrations and updates the skills together.
- Codex settings, additions, hooks, and the gitignore entry: the corresponding setup step.
- Daily-Dev settings (check 8): a missing or outdated resolver, by the "Install the Settings Resolver" block in setup Step 1. Invalid settings, by the `$dd-config` skill, which sets or unsets them. A tracked file, by `git rm --cached` on it after the user agrees. A pinned project copy the user wants refreshed, by `$dd-config init`.
- Leftover unprefixed folders: remove them, to the system trash where one is available, after confirming each one is an old copy of a Daily-Dev skill and not a skill of the user's own.

After the fixes, re-run the checks for the problems that were fixed and report the result.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Steps 1 and 2 change nothing.
- Fix only the problems the user chose, and never overwrite a customized skill without asking.
