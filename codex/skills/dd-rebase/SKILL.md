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

   Keep the printed commit hash, the branch tip from before the rebase, for the range-diff in Step 4 and the report; `git reset --hard <hash>` restores the branch if the user wants to undo the rebase. When continuing a rebase that was already in progress, HEAD is partly rebased, so read the tip from the rebase state instead: `cat "$(git rev-parse --git-path rebase-merge)/orig-head"`, or `rebase-apply` in place of `rebase-merge` when that directory exists.
5. **Check for stacked PRs.** Run `gh pr list --base <branch> --state open --json number,url,headRefName`, where `<branch>` is the current branch, or, when item 1 continued a rebase in progress (HEAD is detached), the branch being rebased: `git rev-parse --abbrev-ref "$(cat "$(git rev-parse --git-path rebase-merge/head-name)")"` (`rebase-apply` in place of `rebase-merge` when that directory exists). Each PR it lists uses this branch as its base, so rewriting this branch's history, and the force-push that publishes it, leaves those PRs to be rebased onto the new history. When it lists any, name them, warn that the rebase will leave them to be rebased, and use `request_user_input` to ask whether to stop (Recommended) or rebase anyway; when no answer is possible, stop. If the user stops, call `update_plan` with a shortened step list that omits the remaining steps and skip to the continuation line at the end of Step 5; stopping after a continued rebase leaves that rebase in progress, so say so. When the list cannot be read, say so in the report.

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
3. Check the file for leftover conflict markers with `git diff --check -- <file>`, which prints "leftover conflict marker" for each one it finds and exits non-zero (it also reports whitespace errors, which do not block). It also flags a line of exactly seven `=`, such as a Markdown or reStructuredText heading underline (git 2.56.1, checked 2026-12-20), so treat a hit as a real marker only when the file also has a line starting with `<<<<<<< ` or `>>>>>>> `; when only lone `=======` lines are flagged, read them and continue if they are legitimate content, asking the user only when unsure. Resolve every real marker, then stage the file with `git add <file>`. Before continuing, run `git diff --cached --check -- <conflicted files>`, scoped to this stop's conflicted files, and do not continue while it reports a real leftover conflict marker by the same test.

When no conflicts remain, continue the rebase without opening an editor:

```bash
git -c core.editor=true rebase --continue
```

Repeat this step for every commit that stops with new conflicts, until the rebase completes.

## Step 4: Verify

Compare each rebased commit with its original, using the starting hash from Step 1:

```bash
git range-diff origin/<target> <hash> HEAD
```

Every original commit should reappear with the same added and removed lines, apart from the conflict resolutions; differences only in surrounding context lines are expected. Report a commit that is missing or whose added or removed lines changed otherwise, since an intended change may have been lost. When the rebase dropped commits as already on the target, or the branch no longer differs from the target, report that the branch's work may already be upstream.

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.test` from the repository root, using `commands.test` (default unset). A set `commands.test` is the test command to run, as written; otherwise find it as below. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. Then run the project's test command (from its docs, agent instructions, or build configuration). If the tests pass, continue with Step 5.

If they fail outside resolve mode, report the failures without changing code. In resolve mode, run the `$dd-investigate` skill with the failing output to find the root cause, apply the fix as a new commit on top of the rebased branch, and re-run the tests. If investigation cannot identify a root cause, stop and report its findings.

## Step 5: Report

Summarize:

- The target branch and the number of commits rebased onto it
- Conflicts resolved, by file, and any decision the user made
- The range-diff result: whether every commit carried over unchanged, and any that were dropped or changed
- The test result
- The starting commit hash and the undo command: `git reset --hard <hash>`
- That the branch is not pushed; if it was pushed before, publishing the rebase needs `git push --force-with-lease`
- The stacked PRs Step 1 found, if any: each needs a rebase onto the new history once the rewrite is pushed

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never push, and never force-push.
- Never rebase, restack, or push the branch of a PR stacked on this one.
- Outside resolve mode, never edit, stage, or check out a conflicted file.
- Never resolve conflicts wholesale with `-X ours`, `-X theirs`, or `git checkout --ours/--theirs`; resolve each conflict from both intents.
- Never discard the user's uncommitted changes; use `--autostash` only when the user chose it.
