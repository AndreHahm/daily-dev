---
name: dd-stage
description: "Stage implementation changes for commit with precise file selection. Use when the user asks to \"stage changes\", \"stage files\", \"add files to staging\", or \"prepare changes for commit\"."
---

# Stage Changes

Stage implementation changes with precise file selection.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Step 1: Identify Changes

Run `git status` to see all modified, added, and deleted files. Before staging anything, also run `git diff --cached --name-only`: the paths it prints were staged before this run.

## Step 2: Stage Files

Stage only the files relevant to the current task:

```bash
git add <file1> <file2> ...
```

- Do not use `git add -A` or `git add .`
- Never stage files under `<artifacts>/`. Daily-Dev's durable files stay out of work commits; when git shows them as changes, say so in one line and leave them for the user to commit separately
- Never drive interactive staging (`git add -p`, `git add -i`). Without a terminal, `git add -p` prints its first prompt, exits 0, and stages nothing (git 2.56.1, checked 2026-12-20), and piping answers into it does not make it reliable. If a file contains both relevant and unrelated changes, use `apply_patch` to remove the unrelated hunks, run `git add <file>`, then restore those hunks exactly with `apply_patch`; or stage a patch of only the relevant hunks with `git apply --cached`; or stage the whole file and say so
- Never stage files containing secrets (`.env`, credentials, API keys). Warn if detected.

## Step 3: Verify

Run `git status` and `git diff --cached` to verify the staging area contains exactly the intended changes. Leave the entries staged before this run (Step 1) that are not part of this task staged and untouched, and name them in the summary apart from this task's paths: the paths this run staged plus any earlier entries that belong to the task. A commit that follows holds this task's paths and keeps the others out.

Then update or check the active plan and proceed to any remaining task.
