---
name: dd-ship
description: "Commit, push, and optionally create or update a PR for the current staged changes. Use when the user asks to \"ship\", \"ship it\", \"ship changes\", \"commit push and PR\", or \"ship this\"."
---

# Ship

Commit, push, and optionally create or update a PR for the current staged changes.

## Task Tracking

At the start, use `update_plan` to track each phase:

1. Determine intent
2. Branch (if needed)
3. Run `$dd-bump-version` skill (if requested)
4. Re-stage changed files
5. Run `$dd-commit-rules` skill
6. Commit
7. Push (if requested)
8. Create or update PR (if requested)

## Step 1: Determine Intent

Detect the repository state:

- Default branch: `gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name'`
- Current branch name, and whether it tracks an upstream
- Whether a PR already exists for the current branch (`gh pr view`)
- Whether the current branch is protected: `gh api "repos/{owner}/{repo}/branches/$(jq -rn --arg b '<current-branch>' '$b|@uri')" --jq .protected`, which URL-encodes branch names that contain `/` (treat an error, such as a branch that does not exist on the remote yet, as not protected)

Sample the prevailing workflow from recent default-branch history (`git log --first-parent origin/<default-branch> -n 30 --pretty=%s`): judge whether changes mostly land through pull requests (merge-PR commits or `(#N)`-suffixed squash commits) or are committed directly to the default branch.

Output a one-line summary of the detected state as text. Then use `request_user_input` to choose how to proceed, offering these options:

- **Commit, push, and create/update the PR** — say "create a PR" when no PR exists for the current branch and "update the PR" when one does; on the default branch, Step 2 creates a feature branch first
- **Commit and push** — commit, then push to the current branch's remote
- **Commit only** — commit the staged changes, do not push

Recommend the option that fits this repo by listing it first and labeling it `(Recommended)`: when the current branch already has a PR, recommend updating it; otherwise follow the prevailing workflow — recommend the PR path for a PR-based history, or commit and push for a direct-commit history.

When the repository root has a version file (`package.json` with a `version`, `Cargo.toml`, `pyproject.toml`, `VERSION`, or `version.txt`) and the staged changes do not already change the version, ask a second question in the same `request_user_input` call: whether to bump the version before committing, with **No** (Recommended) and **Yes** as options.

If the chosen option commits directly to a protected branch, or to the default branch of a repository whose history is PR-based, confirm before going on: use `request_user_input` with **Create a feature branch and a PR instead** (Recommended) and **Commit to `<branch>` anyway**, and say for a protected branch that the push will likely be rejected. Switching to a feature branch changes the choice to the PR option, so Step 2 creates the branch.

If the user declines (chooses the free-form "Other" option or asks to abort), leave the changes staged and do not commit.

## Step 2: Branch (if Needed)

If the chosen option creates a new PR and the current branch is the default branch or a protected branch:

1. Suggest a branch name based on the changes and use `request_user_input` to confirm or adjust
2. Create and switch to the new branch: `git checkout -b <branch-name>`

## Step 3: Run `$dd-bump-version` Skill (if Requested)

If the user chose to bump the version in Step 1, run the `$dd-bump-version` skill. Step 4 stages the files it changes.

## Step 4: Re-stage Changed Files

Re-stage the files that are part of this commit but changed after they were staged, which catches edits by auto-formatters: the files listed by both `git diff --cached --name-only` and `git diff --name-only`. Check each one's unstaged part with `git diff <file>`. Stage the whole file when that part is only formatting; when it holds other edits, the user staged part of the file on purpose, so leave it as it is and mention it in the final summary.

Also stage every file `$dd-bump-version` reported changing in Step 3, lock files included.

Leave every other unstaged or untracked change alone; it is unrelated work in progress, not part of this commit.

## Step 5: Run `$dd-commit-rules` Skill

Run the `$dd-commit-rules` skill to load commit message rules and technical constraints.

## Step 6: Commit

Commit the already-staged changes (do not stage additional files) with a message following the loaded rules.

If the commit fails due to a pre-commit hook (formatter, linter), fix the issues — or run the project's format/lint script to auto-fix — then **re-stage the commit's files that changed** (as in Step 4, plus any file your fix touched) before retrying. Pre-commit hooks may modify files in the working tree without updating the staging area.

## Step 7: Push (if Requested)

If the chosen option includes pushing, push to the current branch's remote:

```bash
git push
```

## Step 8: Create or Update PR (if Requested)

- **Create PR** — run the `$dd-create-pr` skill
- **Update PR** — run the `$dd-update-pr` skill

Then update or check the active plan and proceed to any remaining task.

## Rules

- Run the `$dd-commit-rules` skill before every commit; do not commit without loading it first.
- Never stage or commit files containing secrets (`.env`, credentials, API keys). Warn if detected.
- Don't reference `.daily-dev/` content (filenames, requirement IDs, shell references, headings) in branch names. `.daily-dev/` is gitignored, so these references would be opaque to anyone reading without local copies.
