---
name: dd-contribute-daily-dev
description: "Submit daily-dev skill improvements back to the upstream repo. Adapts to repo mode: fork mode creates a PR, source mode pushes directly. Use when the user asks to \"contribute to daily-dev\", \"submit daily-dev changes\", \"PR my skill changes\", \"contribute back\", or \"upstream my changes\"."
---

# Contribute Daily-Dev

Submit staged daily-dev skill improvements from `~/.daily-dev/repo/` back to the upstream repo. The workflow adapts based on `repoMode` in `~/.daily-dev/config.json`.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Verify contributor status
2. Mirror installed skill changes
3. Check cross-edition sync
4. Review pending changes
5. Validate skill quality
6. Craft contribution context
7. Run `/dd-commit-rules` skill
8. Create branch and commit
9. Push
10. Update config

Some steps end the workflow early (for example, clone mode in Step 1). When that happens, mark the remaining tasks as deleted via `TaskUpdate`.

## Step 1: Verify Contributor Status

Read `~/.daily-dev/config.json` and check `repoMode`:

- `"fork"` or `"source"` — proceed
- `"clone"` — tell the user that contributions require a fork. Offer to help convert their clone to a fork (add their fork as origin, rename current origin to upstream). Stop.
- Missing config or repo — tell the user to run the Daily-Dev setup first. Stop.

Verify the repo exists and has the expected remotes:

```bash
git -C ~/.daily-dev/repo remote -v
```

## Step 2: Mirror Installed Skill Changes

Port session corrections from `~/.claude/skills/<name>/` (where edits land first) into `~/.daily-dev/repo/claude/skills/<name>/` (the basis for the contribution), leaving any persistent local customizations in the installed copy untouched.

Detect drifted skills:

```bash
for skill in ~/.claude/skills/*/; do
  name=$(basename "$skill")
  repo_dir=~/.daily-dev/repo/claude/skills/"$name"
  [ -d "$repo_dir" ] || continue
  diff -rq "$skill" "$repo_dir" >/dev/null 2>&1 && continue
  echo "$name"
done
```

For each drifted skill, first check whether the repo copy already has unstaged changes for it (`git -C ~/.daily-dev/repo status --porcelain claude/skills/<name>/`). If it does, use `AskUserQuestion` to ask the user how to proceed before mirroring — those changes will conflate with mirrored corrections in Step 3 if not resolved.

Then read both versions of every changed file and classify each hunk:

- **Correction** — a session edit meant to improve the skill upstream. For modified files, apply each correction hunk with the Edit tool. For new files in the installed copy, create the matching file in the repo copy with the Write tool. For files deleted from the installed copy, remove the repo copy with `rm`.
- **Customization** — a persistent local addition that does not belong upstream (extra workflow steps, personal paths, machine-specific notes, internal references). Leave it in the installed copy; do not propagate.
- **Ambiguous** — use `AskUserQuestion` to confirm classification before applying.

## Step 3: Check Cross-Edition Sync

Before staging, check whether the Claude paths drifted in Step 2 have parallel files in the Codex edition that should be updated alongside them:

- `claude/skills/<name>/` ↔ `codex/skills/<name>/`
- `claude/SKILL-INDEX.md` ↔ `codex/SKILL-INDEX.md`
- `claude/SKILL-CONVENTIONS.md` ↔ `codex/SKILL-CONVENTIONS.md`
- `claude/ADDITIONS.md` ↔ `codex/ADDITIONS.md`
- `claude/SETUP.md` ↔ `codex/SETUP.md`
- `claude/UPDATE.md` ↔ `codex/UPDATE.md`
- `claude/MIGRATION.md` ↔ `codex/MIGRATION.md`

For each Claude path with pending changes, check whether the Codex sibling exists in `~/.daily-dev/repo/codex/` and whether the local repo already has matching changes for it (`git -C ~/.daily-dev/repo status --porcelain codex/<path>`). If a Codex sibling exists but has no matching changes, use `AskUserQuestion`:

> The change to `claude/<path>` touches the Claude edition, but `codex/<path>` exists and has no matching change. Does the Codex sibling need the same update?

Options:

- **Yes, I need to update the Codex sibling** — Stop. The user manually edits `~/.daily-dev/repo/codex/<path>` (vocabulary differs; only behavioral parity is required) and re-runs this skill.
- **No, this is Claude-specific** — Continue.

If any sibling-update answer is "Yes", stop the workflow. Nothing has been staged yet, so there is no state to clean up before re-running.

## Step 4: Review Pending Changes

Check what changes exist in the local repo:

```bash
git -C ~/.daily-dev/repo diff --name-only
git -C ~/.daily-dev/repo diff --cached --name-only
```

If there are unstaged changes to skill files, stage the specific skill directories that changed (both editions, when sibling updates landed in Step 3):

```bash
git -C ~/.daily-dev/repo add claude/skills/<name>/
git -C ~/.daily-dev/repo add codex/skills/<name>/   # if a sibling was updated
```

If there are no changes at all, tell the user there is nothing to contribute and stop.

Present the changes in a summary table:

```
| # | Skill | Change Summary |
|---|-------|----------------|
| 1 | /dd-evaluate-findings | Added handling for security-default findings |
| 2 | /dd-self-improve | Clarified routing for trusted reviewer feedback |
```

Use `AskUserQuestion` to confirm which changes to include. If the user deselects some, unstage those files.

## Step 5: Validate Skill Quality

Read `~/.daily-dev/repo/claude/SKILL-CONVENTIONS.md` for the daily-dev project's skill conventions. These conventions supplement `/dd-create-skill`'s general best practices with daily-dev-specific patterns.

For each confirmed skill, if `/dd-create-skill` has not been invoked for it in this session, run `/dd-create-skill` to review and refine the skill. Any improvements from the review become part of the contribution.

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

Output the drafted context as text. Then use `AskUserQuestion` for approval. The user must approve the contribution message before proceeding.

## Step 7: Run `/dd-commit-rules` Skill

Run `/dd-commit-rules` to load commit message rules and technical constraints.

## Step 8: Create Branch and Commit

When multiple skills were changed, batch related changes into a single branch and commit. Create separate branches only when changes are independent and unrelated.

### Fork mode

Create a feature branch:

```bash
git -C ~/.daily-dev/repo checkout -b improve/<skill-name>-<short-desc>
```

Commit with a message matching the daily-dev repo style (check `git -C ~/.daily-dev/repo log -n 10 --oneline`). Incorporate the "why" context in the commit message.

### Source mode

Stay on main. Commit directly with the same message style.

## Step 9: Push

### Fork mode

Run `/dd-github-voice` to load writing style rules.

Push and create a PR:

```bash
git -C ~/.daily-dev/repo push -u origin improve/<skill-name>-<short-desc>
```

Create the PR against the upstream repo:

```bash
gh pr create --repo AndreHahm/daily-dev --head <user>:improve/<skill-name>-<short-desc> --title "..." --body "..."
```

PR body format:

```markdown
## Summary
- [1-3 bullet points]

## Context
[The crafted "why" explanation from Step 6]
```

Return to main after creating the PR:

```bash
git -C ~/.daily-dev/repo checkout main
```

Report the PR URL.

### Source mode

Pull and rebase before pushing to incorporate any upstream changes:

```bash
git -C ~/.daily-dev/repo pull --rebase origin main
```

If the rebase pulled in new commits, run `/dd-update-daily-dev` to apply upstream changes (skill updates, migrations, config changes) to the local installation before pushing.

Then push:

```bash
git -C ~/.daily-dev/repo push origin main
```

Report the pushed commit hash.

## Step 10: Update Config

In source mode, update `~/.daily-dev/config.json` so the next `/dd-update-daily-dev` does not re-surface the just-pushed changes:

1. Read `~/.daily-dev/config.json`
2. Set `claude.lastUpdateHead` (creating the `claude` object or key if missing) to the current HEAD: `git -C ~/.daily-dev/repo rev-parse HEAD`
3. Write the updated config back

Report that the contribution is complete.

Skip this step in fork mode (the upstream has not changed until the PR is merged).

Then use the TaskList tool and proceed to any remaining task.
