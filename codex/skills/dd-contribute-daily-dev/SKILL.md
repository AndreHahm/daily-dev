---
name: dd-contribute-daily-dev
description: "Submit daily-dev skill improvements back to the upstream repo. Adapts to repo mode: fork mode creates a PR, source mode pushes directly. Use when the user asks to \"contribute to daily-dev\", \"submit daily-dev changes\", \"PR my skill changes\", \"contribute back\", or \"upstream my changes\"."
---

# Contribute Daily-Dev

Submit daily-dev skill improvements from `~/.daily-dev/repo/` back to the upstream repo. The workflow adapts based on `repoMode` in `~/.daily-dev/config.json`. The `daily-dev` command-line tool does the mechanical steps when it is installed; each step also gives the manual path for when it is missing.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Verify contributor status
2. Mirror installed skill changes
3. Check cross-edition sync
4. Review pending changes
5. Validate skill quality
6. Craft contribution context
7. Run `$dd-commit-rules` skill
8. Create branch and commit
9. Push
10. Report completion

Some steps end the workflow early (for example, clone mode in Step 1). When that happens, call `update_plan` with a shortened step list that omits the remaining steps.

## Step 1: Verify Contributor Status

Look for the tool: `command -v daily-dev`, then `"$(uv tool dir --bin)/daily-dev"` when that file is executable. Below, `daily-dev` means the one found.

### With the CLI

Run `daily-dev repo --json`. It prints `repoMode`, the clone's remotes with each one's `defaultBranch`, and `warnings`. On exit 3, quote the refusal; when it says the clone does not exist, tell the user to run the Daily-Dev setup first. Stop. When a warning says the remote the mode updates from is missing, or that remote's `defaultBranch` is null, report it and stop, as the manual path below does.

- `"fork"` or `"source"`: go to Step 2. `contribute submit` in Step 9 works out the upstream, its default branch, and the fork's owner itself.
- `"clone"`: contributions require a fork, which must already exist on GitHub. Use `request_user_input` to offer **Switch to a fork** (Recommended) and **Stop**. To switch, run `daily-dev repo mode fork --json`. It renames `origin` to `upstream` and adds the user's fork as `origin`.
  - It refuses a clone with local changes or commits on no remote, and a fork git cannot reach: quote the refusal and stop. The user creates a missing fork first.
  - When it exits 4, it asks for the GitHub user who owns the fork. Ask in text, or with `request_user_input` offering the question's `default` (the user `gh` is signed in as) when it has one. Write `{"githubUser": "<user>"}` to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"`, and run it again with `--answers <file>`.
  - Report the remotes before and after and any `warnings`, then go to Step 2.

### Without the CLI

Read `~/.daily-dev/config.json` and check `repoMode`:

- `"fork"` or `"source"` — proceed
- `"clone"` — tell the user that contributions require a fork. Offer to help convert their clone to a fork (add their fork as origin, rename current origin to upstream). Stop.
- Missing config or repo — tell the user to run the Daily-Dev setup first. Stop.

Verify the repo exists and has the expected remotes:

```bash
git -C ~/.daily-dev/repo remote -v
```

Work out where the contribution goes from these remotes, never from a fixed repository or branch name. The upstream remote, called `<upstream-remote>` below, is `upstream` in fork mode and `origin` in source mode. In fork mode, if there is no `upstream` remote, tell the user to add one that points at the repository their fork came from, as the Fork section of `~/.daily-dev/repo/codex/SETUP.md` shows, and stop.

Read the upstream's default branch, called `<base>` below:

```bash
git -C ~/.daily-dev/repo ls-remote --symref <upstream-remote> HEAD
```

The first line reads `ref: refs/heads/<base>	HEAD`; `<base>` is the part after `refs/heads/` (git 2.56.1, checked 2026-12-15). If the command fails or prints no `ref:` line, stop and report the error.

In fork mode, also read the upstream repository and the fork's owner, called `<upstream-repo>` and `<user>` below. Only the fork-mode PR in Step 9 uses them. `gh repo view` accepts a remote's HTTPS or SSH URL (gh 2.106.1, checked 2026-12-15):

```bash
gh repo view "$(git -C ~/.daily-dev/repo remote get-url upstream)" --json nameWithOwner --jq .nameWithOwner
gh repo view "$(git -C ~/.daily-dev/repo remote get-url origin)" --json owner --jq .owner.login
```

If either command fails or prints nothing, stop and report the error.

## Step 2: Mirror Installed Skill Changes

The installed skills folder `<skills>` is `<root>/.agents/skills` when the current repository has a Repository install of Daily-Dev (a file in `~/.daily-dev/projects/` whose `codex.root` is the repository's top level (`git rev-parse --show-toplevel`) or, in a linked worktree, its main checkout (the parent of `git rev-parse --path-format=absolute --git-common-dir`, or, in a bare repository (first `git worktree list --porcelain` entry marked `bare`), the current worktree's own top-level, since a bare repository has no checkout at that parent)), and `~/.agents/skills` otherwise. `<cfg>` is that install's record: the Repository install's file, or `~/.daily-dev/config.json`.

Port session corrections from `<skills>/<name>/` (where edits land first) into `~/.daily-dev/repo/codex/skills/<name>/` (the basis for the contribution), leaving any persistent local customizations in the installed copy untouched.

Detect drifted skills. With the CLI, run `daily-dev contribute status --edition codex --json`: each entry of `installs` names an install and its `skills` that differ from the version the install came from (the source tree at its recorded `ref`, or the clone for a link-mode install), each with its `installed`, `base` (that version), and `clone` folders, the files `added`, `changed`, and `removed` in the installed copy, and `clonePending`, the clone copy's uncommitted changes. Classify the differences between `installed` and `base`, and mirror the corrections into `clone`, which may be newer than `base`. Without it, compare with the skills at the install's recorded `codex.ref`; a link-mode install, or one whose `ref` the clone lacks, is compared with the clone, and then the comparison may include upstream changes:

```bash
skills=~/.agents/skills   # or <root>/.agents/skills for a Repository install
cfg=~/.daily-dev/config.json   # or the Repository install's record, <cfg>
repo=~/.daily-dev/repo
ref=$(jq -r 'if .codex.linkSkills == true then "" else .codex.ref // "" end' "$cfg")
base=$repo/codex/skills
if [ -n "$ref" ] && git -C "$repo" cat-file -e "$ref^{commit}" 2>/dev/null; then
  tree=$(mktemp -d "${TMPDIR:-/tmp}/daily-dev-contribute.XXXXXX")
  git -C "$repo" archive "$ref" codex/skills | tar -x -C "$tree" && base=$tree/codex/skills
fi
[ "$base" = "$repo/codex/skills" ] && echo "comparing with the clone; the comparison may include upstream changes"
for skill in "$skills"/*/; do
  name=$(basename "$skill")
  [ -L "${skill%/}" ] && continue
  [ -d "$base/$name" ] || continue
  diff -rq "$skill" "$base/$name" >/dev/null 2>&1 && continue
  echo "$name"
done
```

Classify against `$base/<name>`, and mirror the corrections into `~/.daily-dev/repo/codex/skills/<name>/`, which may be newer.

For each drifted skill, first check whether the repo copy already has unstaged changes for it (`clonePending`, or without the CLI `git -C ~/.daily-dev/repo status --porcelain codex/skills/<name>/`). If it does, use `request_user_input` to ask the user how to proceed before mirroring — those changes will conflate with mirrored corrections in Step 3 if not resolved.

Then read both versions of every changed file and classify each hunk:

- **Correction** — a session edit meant to improve the skill upstream. For modified files and new files, mirror the change into the repo copy with `apply_patch`. For files deleted from the installed copy, remove the repo copy with `rm`.
- **Customization** — a persistent local addition that does not belong upstream (extra workflow steps, personal paths, machine-specific notes, internal references). Leave it in the installed copy; do not propagate.
- **Ambiguous** — use `request_user_input` to confirm classification before applying.

## Step 3: Check Cross-Edition Sync

Before staging, check whether the Codex paths drifted in Step 2 have parallel files in the Claude edition that should be updated alongside them:

- `codex/skills/<name>/` ↔ `claude/skills/<name>/`
- `codex/SKILL-INDEX.md` ↔ `claude/SKILL-INDEX.md`
- `codex/SKILL-CONVENTIONS.md` ↔ `claude/SKILL-CONVENTIONS.md`
- `codex/ADDITIONS.md` ↔ `claude/ADDITIONS.md`
- `codex/SETUP.md` ↔ `claude/SETUP.md`
- `codex/UPDATE.md` ↔ `claude/UPDATE.md`
- `codex/MIGRATION.md` ↔ `claude/MIGRATION.md`

For each Codex path with pending changes, check whether the Claude sibling exists in `~/.daily-dev/repo/claude/` and whether the local repo already has matching changes for it (`git -C ~/.daily-dev/repo status --porcelain claude/<path>`). If a Claude sibling exists but has no matching changes, use `request_user_input`:

> The change to `codex/<path>` touches the Codex edition, but `claude/<path>` exists and has no matching change. Does the Claude sibling need the same update?

Options:

- **Yes, I need to update the Claude sibling** — Stop. The user manually edits `~/.daily-dev/repo/claude/<path>` (vocabulary differs; only behavioral parity is required) and re-runs this skill.
- **No, this is Codex-specific** — Continue.

If any sibling-update answer is "Yes", stop the workflow. Nothing has been staged yet, so there is no state to clean up before re-running.

## Step 4: Review Pending Changes

Check what changes exist in the local repo:

```bash
git -C ~/.daily-dev/repo diff --name-only
git -C ~/.daily-dev/repo diff --cached --name-only
```

With the CLI, skip the staging: Step 9 commits what the clone's folders of the chosen skills hold, in both editions, and nothing outside them. In fork mode it leaves other pending changes out of the commit; in source mode it refuses while any are pending, including deselected skills, so the user commits or stashes them before Step 9. Without the CLI, if there are unstaged changes to skill files, stage the specific skill directories that changed (both editions, when sibling updates landed in Step 3):

```bash
git -C ~/.daily-dev/repo add codex/skills/<name>/
git -C ~/.daily-dev/repo add claude/skills/<name>/   # if a sibling was updated
```

If there are no changes at all, tell the user there is nothing to contribute and stop.

Present the changes in a summary table:

```
| # | Skill | Change Summary |
|---|-------|----------------|
| 1 | $dd-evaluate-findings | Added handling for security-default findings |
| 2 | $dd-self-improve | Clarified routing for trusted reviewer feedback |
```

Use `request_user_input` to confirm which changes to include. If the user deselects some, unstage those files, or with the CLI leave those skills out of Step 9 (in source mode, after the user commits or stashes them).

## Step 5: Validate Skill Quality

Read `~/.daily-dev/repo/codex/SKILL-CONVENTIONS.md` for the daily-dev project's skill conventions. These conventions supplement `$dd-create-skill`'s general best practices with daily-dev-specific patterns.

For each confirmed skill, if `$dd-create-skill` has not been invoked for it in this session, run `$dd-create-skill` to review and refine the skill. Any improvements from the review become part of the contribution.

## Step 6: Craft Contribution Context

For each change, construct a "why" explanation. The goal: the daily-dev maintainer should understand what happened and why the existing instructions were insufficient, without learning anything about the contributor's project.

Use this template:

> During [general workflow description], the skill's instructions [what was missing or wrong]. This caused [what happened]. The change [what it does] so that [benefit].

**Example:**

> During a code review session, the dd-evaluate-findings skill encountered a finding with `security-default` severity. The existing instructions only handled `critical`, `high`, `medium`, and `low` severities, causing the finding to be silently dropped. The change adds `security-default` to the severity handling table so these findings are properly triaged.

### Privacy Filter

Before finalizing, verify each "why" description contains none of the following:

- Project or repo names
- File paths from the user's project
- Company or product names
- API keys, URLs, or credentials
- Business logic or domain-specific terminology that identifies the project
- User names beyond the contributor's GitHub handle

Output the drafted context as text. Then use `request_user_input` for approval. The user must approve the contribution message before proceeding.

## Step 7: Run `$dd-commit-rules` Skill

Run `$dd-commit-rules` to load commit message rules and technical constraints.

## Step 8: Create Branch and Commit

With the CLI, Step 9 creates the branch, commits, and pushes in one run: mark this step completed in the active plan and go to Step 9. In fork mode, run Step 9 once per independent group of skills; in source mode, submit all chosen skills in one run.

When multiple skills were changed, batch related changes into a single branch and commit. Create separate branches only when changes are independent and unrelated.

### Fork mode

Record the current branch as `<start-branch>`, so Step 9 can return to it, then create a feature branch:

```bash
git -C ~/.daily-dev/repo branch --show-current
git -C ~/.daily-dev/repo checkout -b improve/<skill-name>-<short-desc>
```

Commit with a message matching the daily-dev repo style (check `git -C ~/.daily-dev/repo log -n 10 --oneline`). Incorporate the "why" context in the commit message.

### Source mode

Check that the current branch is `<base>` (`git -C ~/.daily-dev/repo branch --show-current`). If it is not, stop and tell the user which branch is checked out, without switching, because the staged changes would move with the switch. Otherwise commit directly with the same message style.

## Step 9: Push

### With the CLI

In fork mode, first run `$dd-github-voice` to load writing style rules. Write the commit title, one line under the rules from Step 7 and matching the daily-dev repo style (check `git -C ~/.daily-dev/repo log -n 10 --oneline`), and write the body to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-body.XXXXXX"`. The body is both the commit body and, in fork mode, the PR body, in the PR body format below. Run:

```bash
daily-dev contribute submit --skill <name> [--skill <name>...] --title "<title>" --body-file <file> --json
```

It exits 4 with one user-only question whose text lists the files and diff stat it would commit. Output that list as text, then use `request_user_input` with the question's options, the one marked `recommended` first and labeled "(Recommended)". Write the answer as `{"<id>": "<value>"}` to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"` and run the same command again with `--answers <file> --confirm-user-answers`. Pass `--confirm-user-answers` only when the user picked the answer. Report the output's `warnings`, such as a failed switch back to the start branch.

- Cancel: when the user cancels, it exits 0 and changes nothing. Report that, and call `update_plan` with a shortened step list that omits the remaining steps.
- Fork mode: it commits on a new `improve/` branch started from upstream's default branch, pushes it to the fork, opens the PR, and switches back to the start branch. Report `pullRequest` and `branch`.
- Source mode: it commits on the default branch and pushes when `origin` has nothing new. Report `pushed`. Otherwise it rebases onto `origin`, reports `heldBack: true`, and pushes nothing: run `daily-dev contribute submit --push-only --json` and report its `pushed`. Either way the installs stay at their recorded ref: the change arrives with the next release, or now through `daily-dev update --to <sha>` with the pushed commit.
- Exit 2: a usage error, such as a title with a line break or an unknown skill. Fix what it names and run it again.
- Exit 3: it refused, for example because the branch exists already, the clone has other changes, or the push or PR failed. Quote the problem and follow it: it says whether a commit was made or a branch pushed, and what to run next, such as `--push-only` or the `gh pr create` command it gives.

### Fork mode, without the CLI

Run `$dd-github-voice` to load writing style rules.

Push and create a PR:

```bash
git -C ~/.daily-dev/repo push -u origin improve/<skill-name>-<short-desc>
```

Create the PR against the upstream repo:

```bash
gh pr create --repo <upstream-repo> --base <base> --head <user>:improve/<skill-name>-<short-desc> --title "..." --body "..."
```

PR body format:

```markdown
## Summary
- [1-3 bullet points]

## Context
[The crafted "why" explanation from Step 6]
```

Return to `<start-branch>` after creating the PR:

```bash
git -C ~/.daily-dev/repo checkout <start-branch>
```

Report the PR URL.

### Source mode, without the CLI

Pull and rebase before pushing to incorporate any upstream changes:

```bash
git -C ~/.daily-dev/repo pull --rebase origin <base>
```

Then push:

```bash
git -C ~/.daily-dev/repo push origin <base>
```

Report the pushed commit hash.

## Step 10: Report Completion

Leave `<cfg>` (Step 2) as it is, with or without the CLI. In source mode the installs stay at their recorded `codex.ref` after the push. The change arrives with the next release, through `$dd-update-daily-dev`, or now through `daily-dev update --to <sha>` with the pushed commit; the update finds the installed copies already current. In fork mode the upstream has not changed until the PR is merged.

Report that the contribution is complete.

Then update or check the active plan and proceed to any remaining task.
