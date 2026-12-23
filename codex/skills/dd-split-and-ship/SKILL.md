---
name: dd-split-and-ship
description: "Execute an approved split plan by creating separate branches, commits, and PRs for each change group. Use when the user asks to \"split and ship\", \"ship the split plan\", \"create separate PRs\", or \"split changes into branches\"."
---

# Split and Ship

Ship an approved split plan as separate branches, commits, and PRs.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Check the plan
2. Prepare working tree
3. Ship each group
4. Clean up and summarize
5. Run `$dd-watch-pr` skill (if chosen)

## Context

A split plan must exist in the conversation. The plan specifies an ordered list of groups, each with a name, file list, and branch topology (stacked or independent).

When the invocation passes a list of unapplied review findings, or the conversation holds one, keep it for Step 3. Each entry has severity, file:line, title, suggested fix if any, why it was deferred, and which review raised it. Recording a finding grants no permission to act on it, so this skill never fixes one. Assign each finding to the group whose file list holds its file. A finding whose file is in no group, or that spans several groups, goes to the first group's PR, which is the base of the stack when the groups are stacked; say so in that finding's entry and in the Step 4 summary.

## Step 1: Check the Plan

One PR is the default, because each extra PR costs another round of CI, review, and rebasing; a separate group needs a reason, such as a project rule that a part ships alone, a stated limit on how much one reviewer must read, a part that must ship before the rest is ready, or a part that cannot merge until an earlier one is deployed. Different risk, merge order, or separate revertability alone are not reasons. The grouping must also hold:

- **Safe after every merge** — merging the PRs in order leaves the default branch safe after each merge. No capability is reachable before the guard that limits it, such as a permission check, a spending limit, or an audit record, even when the guard ships in a later group.
- **One creator per shared artifact** — a type, migration, or config key that several groups use is created by exactly one group, and every group that uses it is that group or stacked on it.
- **Independent groups merge in either order** — groups that are not stacked on each other merge without conflicting.

When a group has no reason or a condition fails, output the problem and a fix (merge the group into the one it depends on, move the guard or the shared artifact, or restrict the capability until the guard ships to the callers the guard would not limit) as text. Then use `request_user_input` with **Apply the fix** (Recommended), which ships the corrected plan, and **Ship as planned**. A fix that leaves one group ships it as a single PR through the remaining steps, with that one group.

## Step 2: Prepare Working Tree

1. Detect the default branch: `gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name'`
2. Check the current branch and whether it has an open PR:
   - Current branch: `git symbolic-ref --short -q HEAD`. Empty output means a detached HEAD, which has no branch or PR to stay on, so every group gets a new branch in Step 3.
   - Open PR: `gh pr list --head <current-branch> --state open --json number,url,headRepositoryOwner`. Exit 0 with `[]` means no PR. A non-zero exit means unknown, not "no PR". In a fork, count only a PR whose `headRepositoryOwner` owns the remote you push to.
3. Save all staged changes, then unstage everything (`git reset`)
4. Stash all changes including untracked files, except those under the artifact root, so files can be selectively restored per group. Daily-Dev's durable files stay out of work commits, and keeping them out of the stash means dropping it later cannot lose them. Pick the command by whether git ignores the artifact root:
   - Ignored (`git check-ignore -q <artifacts>` exits 0): `git stash --include-untracked`. It already leaves ignored files alone. An exclude pathspec naming an ignored path makes `git stash` save the stash, then fail with exit 1 and keep the changes in the working tree as well (git 2.56.1, checked 2026-12-15).
   - Not ignored: `git stash --include-untracked -- . ':(exclude)<artifacts>'`.

   If the stash command exits non-zero, stop and report its output, because the changes may now be in both the stash and the working tree

Verify `git stash list` shows the saved changes before proceeding.

## Step 3: Ship Each Group

Use `update_plan` to add two plan items per group: "Commit and push group <N>" and "Create or update the PR for group <N>". Mark the "Ship each group" item completed after the last group ships. Process groups in order.

For each group:

1. **Determine branch**: If Step 2 found an open PR for the current branch and this group's changes align with the PR's purpose, stay on the current branch. If the PR lookup failed, look it up again now; when it still fails, stop and report as the Rules below describe, because a new branch could duplicate an existing PR. Otherwise, propose a branch name and create it from the appropriate base with `git checkout --no-overwrite-ignore -b '<branch>' '<base>'`, so git stops instead of silently replacing a file that it ignores here but the base tracks, such as a local config or `.env` (overwriting is git's default, git 2.56.1). If the checkout fails for that reason, stop, name the colliding paths, and never stash or delete them. Read the branch settings first: run `.daily-dev/bin/dd-config get branches.pattern branches.confirmName` from the repository root, using `branches.pattern` (default unset) and `branches.confirmName` (default `true`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. The name follows `branches.pattern` when it is set (`{type}` is the change's kind, such as `feat` or `fix`, and `{slug}` a short kebab-case summary). Unless `branches.confirmName` is `false`, use `request_user_input` to confirm the name first; when it is `false`, say in one line that settings skipped the confirmation. The base:
   - Independent group: branch from the default branch
   - Stacked group: branch from the previous group's branch
2. **Restore and stage** this group's files from the stash. Files that were untracked when stashed live in the stash's third parent, not in the stash commit itself, so restore the two kinds separately (each command restores and stages in one operation):
   - Tracked files: `git checkout 'stash@{0}' -- <files>`
   - Files that were untracked: `git checkout 'stash@{0}^3' -- <files>`. List them with `git ls-tree -r --name-only 'stash@{0}^3'`; the ref exists only when the stash contains untracked files.
   - Files deleted in the stash: `git rm <files>` (checkout cannot restore a deletion).

   For files with hunks belonging to different groups, restore the file, use `apply_patch` to remove the hunks that belong to later groups, then re-stage it with `git add <file>`. The checkout already staged the full stashed version, so skipping the re-stage commits the later groups' hunks too. After committing, reset the working tree (`git checkout -- .`) to clean up before the next group.
3. **Commit and push**: run the `$dd-commit-rules` skill to load commit message rules, commit the staged changes following them, then push. Before pushing, work out which checks the project's instructions require before a push or a review. Only a result valid for the exact commit being pushed counts; an earlier passing result may be reused when its inputs have not changed since. When a required check has no such result or fails, stop before the push and report what is missing or failing, as the Rules below describe; the commit stays local, and the rest of this skill does not run: drop the remaining steps from the plan with `update_plan`, and end with "Then update or check the active plan and proceed to any remaining task." Then check the upstream (`git rev-parse --abbrev-ref --symbolic-full-name @{u}`, which exits non-zero when there is none): push a branch with an upstream with `git push`, and a branch without one with `git push -u origin HEAD`, which creates the branch on `origin` and sets it as the upstream
4. **Create or update PR**:
   - Staying on existing branch with a PR: run the `$dd-update-pr` skill
   - New branch: run the `$dd-create-pr` skill targeting the appropriate base (default branch for independent groups, previous group's branch for stacked groups)

   Either way, pass it the unapplied findings assigned to this group, or none.

## Step 4: Clean Up and Summarize

1. Drop the stash
2. Check out the last created branch
3. Output a summary table: group name, branch, PR URL, and base branch

## Step 5: Run `$dd-watch-pr` Skill (if Chosen)

Only a PR that Step 3 created is offered a watch; when it created none, drop this step from the plan with `update_plan`. A watch covers one PR, keeps this session busy until that PR looks merge-ready or the watch times out, and can push fixes to its branch, so it runs only by choice. Offer the first PR created, which is the base of the stack when the groups are stacked, and name the other new PRs as ones the user can watch later with `$dd-watch-pr <number>`. Read the setting first: run `.daily-dev/bin/dd-config get ship.watchPr` from the repository root, using `ship.watchPr` (default `ask`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the default; if it exits 1, use the default and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When the offered PR's branch is not the one Step 4 left checked out, say that the watch will offer to switch to it, which undoes that checkout. Follow `ship.watchPr`: `always` runs the `$dd-watch-pr` skill with that PR's number and says in one line that settings chose it, `never` skips the watch, and `ask` uses `request_user_input` with **Watch #<number>** (Recommended), which runs the skill the same way, and **Don't watch**. When `request_user_input` is unavailable, as in a sub-agent or in Default mode without it, do not start a watch, and say so.

Then update or check the active plan and proceed to any remaining task.

## Rules

- When the list of unapplied findings is not empty and some of its findings reach no PR, because the PR for their group was never created or updated or the skill stops early, report those findings in full in the final summary and say that they are recorded nowhere else.
- Run the `$dd-commit-rules` skill before every commit; do not commit without loading it first.
- Never lose uncommitted work. If any step fails (commit hook, push, PR creation), stop and report the failure, which groups have been shipped, and that the stash still contains all changes for recovery.
- Stacked PRs target the previous group's branch. Independent PRs target the default branch.
- For stacked groups, the PR description should note the dependency chain.
- Don't reference Daily-Dev's working files, in `.daily-dev/` or the artifact root (filenames, requirement IDs, shell references, headings), in branch names. Gitignored files are missing for anyone reading without local copies, and a tracked artifact root holds working notes that move or get deleted, so these references would not stay meaningful.
