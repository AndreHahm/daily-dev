---
name: dd-worktree
description: "Set up an isolated git worktree for a task, either a new branch for fresh work or an existing branch, pull request, or commit, and remove it safely when the task is done. Use when the user asks to \"work in a worktree\", \"create a worktree\", \"isolate this work\", \"check out PR 42 in a worktree\", \"open this branch in a separate tree\", \"remove the worktree\", or \"clean up the worktree\"."
---

# Worktree

Make sure the task runs in an isolated worktree without disturbing the main checkout, and report its path and branch. Isolation often exists already, so detect it before creating anything.

Two modes, set by the request:

- **New work** (default): no ref named. Create a branch with a meaningful name from the work description, such as `feat/login` or `fix/email-validation`, based on the remote's default branch.
- **Existing ref**: the user names a branch, pull request, tag, or commit. Attach the worktree to it instead of creating a branch.

A branch can be checked out in only one worktree at a time. When the named branch is already checked out somewhere (`git worktree list --porcelain` shows `branch refs/heads/<name>` under that worktree), do not force a second worktree: report where it is checked out and offer to work there, or, when a separate tree is essential, a detached worktree at the same commit.

## Step 1: Detect Existing Isolation

Compare the resolved absolute git directory with the resolved absolute common git directory. Git prints relative or absolute paths depending on the current directory, so compare only the absolute forms:

```bash
git rev-parse --path-format=absolute --git-dir
git rev-parse --path-format=absolute --git-common-dir
```

- **Equal:** a main checkout. This includes the main checkout of a submodule (`git rev-parse --show-superproject-working-tree` prints a path), whose two directories are equal too. Continue to Step 2.
- **Different:** a linked worktree, so the task is already isolated: report the worktree path (`git rev-parse --show-toplevel`) and branch (`git branch --show-current`) and work in place, since a worktree created from inside another lands outside the tree the session tracks. In existing-ref mode, check the ref out here unless it is already current, applying the one-worktree rule above to a branch, and stop with a report when this tree has uncommitted changes. Pass `--no-overwrite-ignore` to `git checkout`, so git stops instead of silently replacing a file that it ignores here but the ref tracks, such as a local config or `.env` (overwriting is git's default, git 2.56.1); if it stops for that reason, name the colliding paths and never stash or delete them. `gh pr checkout` has no such option, so for a pull request fetch its head to a local branch first, `git fetch <remote> "pull/<number>/head:pr-<number>"` as in Step 2, and run `git checkout --no-overwrite-ignore 'pr-<number>'`; only then, when `gh` responds, run `gh pr checkout <number>` for push tracking, which checks out the same commit and so has nothing new to overwrite, and delete the then unused `pr-<number>` with `git branch -d`. Skip to Step 4.

## Step 2: Prepare the Target

Run from the repository root (`cd "$(git rev-parse --show-toplevel)"`), so paths land at the root, not in a subdirectory.

- **New work:** check the name with `git check-ref-format --branch '<name>'`, and choose another when it fails, starts with `-`, or already exists (`git show-ref --verify --quiet refs/heads/<name>`). The base is the default branch of `<remote>`, the remote the repository pushes to: `git symbolic-ref --short refs/remotes/<remote>/HEAD` prints `<remote>/<base-branch>`, so strip the `<remote>/` prefix. Without that ref, use the local default branch. Refresh it with `git fetch <remote> <base-branch>`; a failure here is not fatal: continue with the local ref and say so.
- **Pull request:** accept only a number. Check it out on a local branch, never a detached `FETCH_HEAD`, which leaves new commits on no branch. When `gh` responds, the worktree is created detached in Step 3 and `gh pr checkout <number>` inside it creates the branch with push tracking, including for forks. Otherwise fetch it to a local branch: `git fetch <remote> pull/<number>/head:pr-<number>`, with the remote that hosts the pull request's base repository.
- **Branch, tag, or commit:** confirm it resolves (`git rev-parse --verify --end-of-options '<ref>^{commit}'`) and apply the one-worktree rule above to a branch.

## Step 3: Create the Worktree

Create the worktree with git under `.worktrees/` at the repository root. codex-cli 0.173.0 has a `--worktree` flag that runs a new session in a managed Git worktree (`codex --help`, checked 2026-12-19); it applies only when a session starts, so it cannot move a running session. When the user wants the next session isolated from the start, mention `codex --worktree`.

Before the first `git worktree add` under `.worktrees/`, check that git ignores it, with the trailing slash so a directory-only rule counts before the directory exists: `git check-ignore -q .worktrees/`. When it exits non-zero, add a `.worktrees/` line to `$(git rev-parse --path-format=absolute --git-common-dir)/info/exclude`, which changes no tracked file, and say so. Edit `.gitignore` instead only when the user asks for it.

Create it for the mode:

```bash
git worktree add --no-track -b '<branch>' '.worktrees/<slug>' '<remote>/<base-branch>'   # new work
git worktree add -b '<branch>' '.worktrees/<slug>' '<base-branch>'                       # new work when the remote ref is missing
git worktree add '.worktrees/<slug>' '<branch-or-tag>'                                   # existing branch or tag
git worktree add --detach '.worktrees/<slug>' '<commit>'                                 # commit
git worktree add --detach '.worktrees/pr-<number>'                                       # pull request, then run gh pr checkout <number> inside it
git worktree add '.worktrees/pr-<number>' 'pr-<number>'                                  # pull request fetched without gh
```

`<slug>` is the branch or ref name with `/` replaced by `-`.

When creation fails, the isolation the user asked for does not exist, so do not continue in the main checkout. Report the error and use `request_user_input` to offer **Stop and fix the cause (Recommended)** or **Work in the current checkout**. If you are a sub-agent or `request_user_input` is unavailable, report the error and stop without touching the main checkout.

## Step 4: Report

Report the worktree's absolute path, its branch (or "detached at <short sha>"), and its base. Say that every later command runs with that path, for example `git -C '<path>'` or `cd '<path>' && <command>`. Each worktree restores its own `.daily-dev/bin` project copy, since that folder is ignored.

Then update or check the active plan and proceed to any remaining task.

## Removing a Worktree

Remove a worktree only when the user asks, or when this skill created it for a task that has finished.

1. Stop the long-running processes started in that worktree first: dev servers, watchers, and test runners whose working directory is inside it. Stop the ones this session started through the shell sessions that run them, since in the Linux sandbox `lsof +D '<path>'` and `ps` see only their own call's processes; outside the sandbox, use `lsof +D '<path>'` or `ps` on Linux and macOS to find others, and ask before stopping any of them.
2. Check for work that removal would lose: uncommitted or untracked files (`git -C '<path>' status --porcelain`) and commits on its branch that no other branch or remote holds (`git -C '<path>' log --oneline '<branch>' --not --exclude='<branch>' --branches --remotes`; for a detached tree, `git -C '<path>' log --oneline HEAD --not --branches --remotes`). When either finds anything, list it and use `request_user_input` to offer **Keep the worktree (Recommended)** or **Remove it and discard the changes**. If you are a sub-agent or `request_user_input` is unavailable, keep it and report what it holds.
3. Remove it from outside it: run `git worktree remove '<path>'` from the main checkout, adding `--force` only after the user chose to discard. Delete its branch only when the user asks, with `git branch -d` (which refuses an unmerged branch).

Report what was stopped, removed, and kept.

Then update or check the active plan and proceed to any remaining task.
