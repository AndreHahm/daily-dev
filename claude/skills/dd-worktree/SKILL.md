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

Use Claude Code's native worktree tools when the tool list has them (`EnterWorktree` and `ExitWorktree`, Claude Code 2.1.325, checked 2026-12-19); when they are listed but deferred, load them first. They switch the session into the worktree and track it for cleanup, which a plain `git worktree add` does not.

- **New work:** call `EnterWorktree` with `name` set to the branch name's last segment, with any character other than letters, digits, `.`, `_`, and `-` replaced by `-` (the tool accepts only those, at most 64 characters). It creates a worktree under `.claude/worktrees/<name>/` on a new branch named `worktree-<name>`, not the name from Step 2, from the base that the `worktree.baseRef` setting selects (the remote's default branch unless set to `head`). Report the branch it created (`git branch --show-current`). When the user wants a specific branch name, create the worktree with git instead, as below.
- **Existing ref, a specific branch name, or no native tool:** create the worktree with git under `.worktrees/` at the repository root, then, when `EnterWorktree` is available, call it with `path` set to the new worktree's absolute path so the session moves into it. Claude Code asks the user to approve entering a path outside `.claude/worktrees/`, and no permission rule suppresses that prompt. A subagent, or a session already in a worktree, can enter only a worktree under `.claude/worktrees/`, so there skip `EnterWorktree` and run later commands with the path, as Step 4 says.

These tool facts were checked against Claude Code 2.1.325 and code.claude.com/docs/en/worktrees on 2026-12-19.

Before the first worktree goes into its folder, check that git ignores that folder: `.worktrees/` for `git worktree add`, `.claude/worktrees/` before `EnterWorktree` with `name`. Use the trailing slash so a directory-only rule counts before the directory exists: `git check-ignore -q .worktrees/` or `git check-ignore -q .claude/worktrees/`. When it exits non-zero, add a line for the folder to `$(git rev-parse --path-format=absolute --git-common-dir)/info/exclude`, which changes no tracked file, and say so. Edit `.gitignore` instead only when the user asks for it.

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

When creation fails, the isolation the user asked for does not exist, so do not continue in the main checkout. Report the error and use `AskUserQuestion` to offer **Stop and fix the cause (Recommended)** or **Work in the current checkout**. If you are a subagent (`AskUserQuestion` is not available to subagents), report the error and stop without touching the main checkout.

## Step 4: Report

Report the worktree's absolute path, its branch (or "detached at <short sha>"), and its base. When the session's working directory did not move into it (no native tool), say that every later command runs with that path, for example `git -C '<path>'` or `cd '<path>' && <command>`. Each worktree restores its own `.daily-dev/bin` project copy, since that folder is ignored.

Then use the TaskList tool and proceed to any remaining task.

## Removing a Worktree

Remove a worktree only when the user asks, or when this skill created it for a task that has finished.

1. Stop the background processes started in that worktree first: dev servers, watchers, and test runners whose working directory is inside it (`lsof +D '<path>'` or `ps` on Linux and macOS). Stop the ones this session started; ask before stopping any other.
2. Check for work that removal would lose: uncommitted or untracked files (`git -C '<path>' status --porcelain`) and commits on its branch that no other branch or remote holds (`git -C '<path>' log --oneline '<branch>' --not --exclude='<branch>' --branches --remotes`; for a detached tree, `git -C '<path>' log --oneline HEAD --not --branches --remotes`). When either finds anything, list it and use `AskUserQuestion` to offer **Keep the worktree (Recommended)** or **Remove it and discard the changes**; for a worktree that `EnterWorktree` created in this session, offer **Remove it and its branch, discarding the changes** and **Remove it and discard the changes, keep its branch** in place of the second option, since native removal deletes the branch too. If you are a subagent, keep it and report what it holds.
3. Remove it. `ExitWorktree` with `action: "remove"` deletes the worktree directory and its branch, and refuses while the worktree has uncommitted files or commits not on the original branch, pushed ones included, unless `discard_changes` is `true`. Use it only for a worktree that `EnterWorktree` created in this session, and only when the user asked for its branch to go as well; pass `discard_changes: true` only after the user chose to discard. When it refuses over commits that step 2 did not list, such as commits a remote already holds, list them and use `AskUserQuestion` to offer **Keep the worktree (Recommended)** or **Remove it and its branch**, and pass `discard_changes: true` only on the second; if you are a subagent, keep it and report the refusal. In every other case, call `ExitWorktree` with `action: "keep"` first when the session is inside it, then run `git worktree remove '<path>'` from the main checkout, adding `--force` only after the user chose to discard. Delete a branch that this leaves only when the user asks, with `git branch -d` (which refuses an unmerged branch).

Report what was stopped, removed, and kept.

Then use the TaskList tool and proceed to any remaining task.
