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

1. **Prerequisites:** `git`, `jq`, and `gh` are on the `PATH`, and `gh auth status` succeeds. `claude` is on the `PATH` (recommended: peer review uses it), unless `.daily-dev/bin/dd-config get peerReview.mode` from the repository root reports `peerReview.mode` (default `auto`) as `off`; then it is not needed. Never run it while git tracks a file in `.daily-dev/bin` (`git ls-files .daily-dev/bin` prints a path): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` first; when the restore fails, as it does outside a git repository, take the default.
2. **Local repo:** `~/.daily-dev/repo` is a git repository with the remote that `repoMode` in `~/.daily-dev/config.json` implies. Note how far `codex.lastUpdateHead` is behind the repo's `HEAD`.
3. **Config:** `~/.daily-dev/config.json` parses with `jq`, and `codex.configVersion` equals the highest version in `~/.daily-dev/repo/codex/MIGRATION.md`. A lower version means migrations are pending.
4. **Skills:** every skill folder in `~/.daily-dev/repo/codex/skills/`, minus `codex.excludeSkills`, exists in `~/.agents/skills/`. Count installed copies that differ from the repo (`diff -rq`), which are customized or outdated. List leftover folders whose names match a Daily-Dev skill without the `dd-` prefix, from before the skills were renamed.
5. **Codex settings in `~/.codex/config.toml`:** `tools.update_plan.enabled` is `true` (required: workflow skills track their steps with it). The optional settings from the setup guide, `default_mode_request_user_input` under `[features]` and `agents.max_threads`, are reported as on or off. Every section of `~/.daily-dev/repo/codex/ADDITIONS.md` appears in `~/.codex/AGENTS.md` or in the project's `AGENTS.md`.
6. **Optional hooks:** if `codex.secretProtection.enabled` is `true`, its scripts exist and are executable in `~/.daily-dev/hooks/codex/`, they are registered in `~/.codex/hooks.json`, and `hooks.state` in `~/.codex/config.toml` has a trusted entry for each; an untrusted hook does not run. If the config does not mention `codex.secretProtection`, the feature has not been offered yet.
7. **Gitignore:** the file that `git config --global core.excludesfile` names ignores `.daily-dev`. A repository may track `.daily-dev/` on purpose; then this is a note, not a problem, as long as the repository ignores every path that must stay out of git: `bin/`, `config.local.json`, `handoff/`, `retro-ledger.jsonl`, and the transient folders (`pr/`, `rounds/`, `watch-pr/`, `screenshots/`, `oracle/`, `optimize/`, `codex/`, `claude/`). Check them with `git check-ignore`. Handoffs and the retro ledger can hold personal data or secrets, so one that is tracked or not ignored is a problem.
8. **Daily-Dev settings:** the user copy `~/.daily-dev/bin/` holds `dd-config`, `config.schema.json`, and `SHA256SUMS`, and they match `~/.daily-dev/repo/config/` (`cmp`). Run `~/.daily-dev/bin/dd-config bin status` from the current repository: it checks both copies against their `SHA256SUMS`, compares the current worktree's project copy in `.daily-dev/bin/` with the user copy, and lists the project files git tracks or does not ignore. Each entry under `problems` is a problem; entries under `notes`, such as a project copy that does not exist yet, are notes. A tracked project copy is a problem, because skills run it and anyone who can push could change it. A missing project copy is a problem only in a repository whose skills read settings. `.daily-dev/bin/dd-config validate`, run from the repository root so that its team and local layers are read too, reports no problems.

## Step 2: Report

Output a table of the checks with their results, then list each problem with its evidence and fix. Lead with problems that break skills: missing skills, a disabled plan tool, missing prerequisites, and pending migrations. If every check passes, say so, call `update_plan` with a shortened step list that omits the remaining step, and skip to the continuation line at the end of Step 3.

## Step 3: Fix the Chosen Problems

Use `request_user_input` to ask which problems to fix, listing the fixable ones; problems that need the user, such as installing a prerequisite, signing in to `gh`, or trusting a hook in `/hooks`, are listed in the report with what to do instead. If `~/.daily-dev/repo` does not exist, Daily-Dev is not installed through its setup guide, so there is nothing to repair step by step: tell the user to run the setup from the Daily-Dev repository's root README (which clones the repo to `~/.daily-dev/repo`), and offer only the fixes that do not depend on the repo. Otherwise fix each chosen problem by following the matching step in `~/.daily-dev/repo/codex/SETUP.md`:

- Missing skills: copy each one from the repo, as in the setup step that installs skills.
- Pending migrations or an outdated install: run the `$dd-update-daily-dev` skill, which runs the migrations and updates the skills together.
- Codex settings, additions, hooks, and the gitignore entry: the corresponding setup step.
- Daily-Dev settings (check 8): a missing or outdated resolver, by the "Install the Settings Resolver" block in setup Step 1. Invalid settings, by the `$dd-config` skill, which sets or unsets them. A tracked file, by `git rm --cached` on it after the user agrees. A missing or differing project copy, or one that fails its checksums, by `$dd-config sync`, which restores it from the user copy. A tracked or unignored handoff or retro ledger (check 7), by `git rm --cached` and an ignore entry, after the user agrees.
- Leftover unprefixed folders: remove them, to the system trash where one is available, after confirming each one is an old copy of a Daily-Dev skill and not a skill of the user's own.

After the fixes, re-run the checks for the problems that were fixed and report the result.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Steps 1 and 2 change nothing.
- Fix only the problems the user chose, and never overwrite a customized skill without asking.
