---
name: dd-rebase
description: "Rebase the current branch onto its target branch. Stops at conflicts by default and resolves them only when asked, then runs the tests. Use when the user asks to \"rebase\", \"rebase onto main\", \"rebase my branch\", \"update my branch from main\", \"rebase and resolve conflicts\", or \"rebase and fix the conflicts\"."
---

# Rebase

Rebase the current branch onto its target branch. By default the rebase stops at the first conflict and reports it; conflicts are resolved only in resolve mode, which the request turns on ("resolve", "fix the conflicts") or the user chooses when a conflict appears. Never push: rewriting a pushed branch is the user's call.

Optional: the invocation input (the text after the skill name, from the user or a calling skill) names the target branch and may ask for resolve mode.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Prepare
2. Rebase
3. Resolve conflicts
4. Verify
5. Report

## Step 1: Prepare

1. **Check for a rebase in progress.** If `git status` reports one, tell the user and use `request_user_input` to ask whether to continue it in resolve mode (Recommended), abort it with `git rebase --abort`, or leave it. Act on the answer; if the user leaves it, call `update_plan` with a shortened step list that omits the remaining steps and skip to the continuation line at the end of Step 5.
2. **Determine the target branch:** the branch named in the invocation input; otherwise the base branch of the current branch's pull request (`gh pr view --json baseRefName --jq .baseRefName`); otherwise the remote's default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`, without the `origin/` prefix). If the current branch is the target branch, tell the user there is nothing to rebase, call `update_plan` with a shortened step list that omits the remaining steps, and skip to the continuation line at the end of Step 5.
3. **Check the working tree.** If `git status --porcelain` shows changes, use `request_user_input` to ask whether to stop so the user can commit them (Recommended) or to rebase with `--autostash`. If the user stops, call `update_plan` with a shortened step list that omits the remaining steps and skip to the continuation line at the end of Step 5.
4. **Fetch and record the starting point:**

   ```bash
   git fetch origin <target>
   git rev-parse HEAD
   ```

   Keep the printed commit hash for the report; `git reset --hard <hash>` restores the branch if the user wants to undo the rebase.

## Step 2: Rebase

```bash
git rebase origin/<target>    # add --autostash if the user chose it in Step 1
```

If the rebase completes, drop Step 3 from the plan with `update_plan` and continue with Step 4.

If it stops at a conflict, list the conflicted files with `git diff --name-only --diff-filter=U`. Outside resolve mode, do not touch them: report the files and the commit being applied (`git log -1 --format='%h %s' REBASE_HEAD`), then use `request_user_input` to ask whether to resolve the conflicts now (Recommended), abort the rebase with `git rebase --abort`, or leave it paused for manual resolution. Resolving switches to resolve mode and continues with Step 3. For abort or leave, drop Steps 3 and 4 from the plan with `update_plan` and continue with Step 5.

## Step 3: Resolve Conflicts

Only in resolve mode. For each conflicted file:

1. Read the conflict and both intents: the commit being applied (`git log -1 --format=%B REBASE_HEAD` and `git show REBASE_HEAD -- <file>`) and what changed on the target (`git log --oneline "$(git merge-base ORIG_HEAD origin/<target>)"..origin/<target> -- <file>`).
2. Write a resolution that keeps both intents. When they cannot both be kept, or the right outcome depends on product intent, show the two versions and use `request_user_input` to let the user choose.
3. Stage the file with `git add <file>`.

When no conflicts remain, continue the rebase without opening an editor:

```bash
git -c core.editor=true rebase --continue
```

Repeat this step for every commit that stops with new conflicts, until the rebase completes.

## Step 4: Verify

Run the project's test command (from its docs, agent instructions, or build configuration). If the tests pass, continue with Step 5.

If they fail outside resolve mode, report the failures without changing code. In resolve mode, run the `$dd-investigate` skill with the failing output to find the root cause, apply the fix as a new commit on top of the rebased branch, and re-run the tests. If investigation cannot identify a root cause, stop and report its findings.

## Step 5: Report

Summarize:

- The target branch and the number of commits rebased onto it
- Conflicts resolved, by file, and any decision the user made
- The test result
- The starting commit hash and the undo command: `git reset --hard <hash>`
- That the branch is not pushed; if it was pushed before, publishing the rebase needs `git push --force-with-lease`

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never push, and never force-push.
- Outside resolve mode, never edit, stage, or check out a conflicted file.
- Never resolve conflicts wholesale with `-X ours`, `-X theirs`, or `git checkout --ours/--theirs`; resolve each conflict from both intents.
- Never discard the user's uncommitted changes; use `--autostash` only when the user chose it.
