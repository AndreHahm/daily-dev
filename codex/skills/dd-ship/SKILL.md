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
9. Run `$dd-watch-pr` skill (if chosen)

## Step 1: Determine Intent

Detect the repository state:

- Default branch: `gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name'`
- Current branch: `git symbolic-ref --short -q HEAD`. Empty output means a detached HEAD, which has no branch to push or open a PR from, so skip the upstream, PR, and protection checks below.
- Upstream: `git rev-parse --abbrev-ref --symbolic-full-name @{u}`. A non-zero exit means the branch has no upstream yet, and Step 7 creates it.
- Open PR for the current branch: `gh pr list --head <current-branch> --state open --json number,url,headRepositoryOwner`. Exit 0 with `[]` means no PR. A non-zero exit means unknown, not "no PR": say so in the summary and let Step 8 look again. In a fork, count only a PR whose `headRepositoryOwner` owns the remote you push to.
- Whether the current branch is protected: `gh api "repos/{owner}/{repo}/branches/$(jq -rn --arg b '<current-branch>' '$b|@uri')" --jq .protected`, which URL-encodes branch names that contain `/` (treat an error, such as a branch that does not exist on the remote yet, as not protected)

Sample the prevailing workflow from recent default-branch history (`git log --first-parent origin/<default-branch> -n 30 --pretty=%s`): judge whether changes mostly land through pull requests (merge-PR commits or `(#N)`-suffixed squash commits) or are committed directly to the default branch.

Read the settings first: run `.daily-dev/bin/dd-config get ship.defaultAction ship.versionBump ship.watchPr branches.pattern branches.confirmName` from the repository root, using `ship.defaultAction` (default `ask`), `ship.versionBump` (default `ask`), `ship.watchPr` (default `ask`), `branches.pattern` (default unset), and `branches.confirmName` (default `true`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When `ship.defaultAction` is `pr`, `push`, or `commit`, take that option instead of asking the first question below, and say in one line that settings chose it; the confirmation for a protected or PR-based default branch still applies. When `ship.versionBump` is `never`, leave out the version question; when only the version question remains, ask it on its own. Step 2 uses the branch settings, and Step 9 uses `ship.watchPr`.

Check whether the project defines its own shipping process. When the project's active instructions (`AGENTS.md` files) name a process that handles committing, pushing, and opening the PR, such as a named skill or command, a stacking tool, or documented steps, and say to use it, use it instead of the default path below. Conventions the default path already follows, such as the commit message format, the PR title style, or the PR template, are not a process, and a skill, script, or tool that merely exists in the repository is not a directive: the instructions have to say to use it. The user's stated preference for this run comes first, then the project's process, then the default path. A `ship.defaultAction` of `commit` or `push` limits the project's process to that action: run the process only when it can stop there, and otherwise take the default path and say why. Before running the process, confirm that it commits only the staged changes; a process that stages on its own or cannot keep out the files the user left unstaged is not run, so say why and take the default path. When the process pushes, the checks Step 7 requires before a push must have a valid passing result before you start it; otherwise do not start it, and report what is missing or failing. Give the process the context the default path would carry: the summary of the change, testing notes, evidence, the review result, and the list of unapplied findings described below; when it cannot take the list of unapplied findings, report the list as the Rules say, and when it cannot take another of these, name it in the final summary. After the process finishes, report what it did, drop the remaining steps from the plan with `update_plan`, and then update or check the active plan and proceed to any remaining task.

When the invocation passes a list of unapplied review findings, or the conversation holds one, keep it for Step 8. Each entry has severity, file:line, title, suggested fix if any, why it was deferred, and which review raised it. Recording a finding grants no permission to act on it, so this skill never fixes one.

Output a one-line summary of the detected state as text. Then, unless settings chose the option, use `request_user_input` to choose how to proceed, offering these options:

- **Commit, push, and create/update the PR** — say "create a PR" when no PR exists for the current branch, "update the PR" when one does, and "create or update the PR" when the lookup failed; on the default branch, Step 2 creates a feature branch first
- **Commit and push** — commit, then push to the current branch's remote
- **Commit only** — commit the staged changes, do not push

Recommend the option that fits this repo by listing it first and labeling it `(Recommended)`: when the current branch already has a PR, recommend updating it; otherwise follow the prevailing workflow — recommend the PR path for a PR-based history, or commit and push for a direct-commit history.

When the repository root has a version file (`package.json` with a `version`, `Cargo.toml`, `pyproject.toml`, `VERSION`, or `version.txt`) and the staged changes do not already change the version, ask a second question in the same `request_user_input` call: whether to bump the version before committing, with **No** (Recommended) and **Yes** as options.

If the chosen option commits directly to a protected branch, or to the default branch of a repository whose history is PR-based, confirm before going on: use `request_user_input` with **Create a feature branch and a PR instead** (Recommended) and **Commit to `<branch>` anyway**, and say for a protected branch that the push will likely be rejected. Switching to a feature branch changes the choice to the PR option, so Step 2 creates the branch.

If the user declines (chooses the free-form "Other" option or asks to abort), leave the changes staged and do not commit.

## Step 2: Branch (if Needed)

Create a branch when HEAD is detached, whatever option was chosen, because a commit there belongs to no branch. Also create one when the chosen option creates a new PR and the current branch is the default branch or a protected branch:

1. Suggest a branch name based on the changes, following `branches.pattern` from Step 1 when it is set (`{type}` is the change's kind, such as `feat` or `fix`, and `{slug}` a short kebab-case summary). Unless `branches.confirmName` is `false`, use `request_user_input` to confirm or adjust it; when it is `false`, say in one line that settings skipped the confirmation
2. When the current branch is the default branch, compare it with its upstream `@{u}`; when it has none (`git rev-parse @{u}` fails), use the remote's copy `<remote>/<default-branch>` (usually `origin`) in place of `@{u}` here and in item 3, since a PR is compared against it, and when that ref is missing too, there is no remote copy to compare with, so skip to item 3 and say in the final summary that local commits could not be checked. When it is ahead (`git rev-list --count @{u}..HEAD` above 0), those local commits would become part of the new branch and its PR, yet they may not belong to this change: git cannot tell work meant for it from commits left on the default branch earlier. Show them (`git log --oneline @{u}..HEAD`) and use `request_user_input` with **Carry them into the new branch** (Recommended) and **Leave them on `<default-branch>`**. When you cannot ask, do not branch: leave the changes staged, list the commits for the user, drop the remaining steps from the plan with `update_plan`, and then update or check the active plan and proceed to any remaining task.
3. Create and switch to the new branch: `git checkout -b <branch-name>`, or `git checkout --no-overwrite-ignore --no-track -b <branch-name> @{u}` when the user chose to leave the commits behind (they stay on the local default branch, and `--no-track` keeps the new branch from taking the default branch's upstream as its own). `--no-overwrite-ignore` makes git stop instead of silently replacing a file that it ignores here but the upstream tracks, such as a local config or `.env` (overwriting is git's default, git 2.56.1). If the checkout fails for that reason, stop, name the colliding paths, and never stash or delete them. The staged changes come along; if git refuses because they conflict with the upstream version, stop and tell the user, with the changes still staged. Name any carried commits in the final summary; with **Leave them**, name the commits left on the local `<default-branch>` there instead, so the user knows they are still unpushed.

Then observe the state again as in Step 1: the current branch is now the new branch, it has no upstream, and no PR exists for it.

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

If the chosen option includes pushing, first work out which checks the project's instructions require before a push or a review. Only a result valid for the exact commit being pushed counts; an earlier passing result may be reused when its inputs have not changed since. When a required check has no such result or fails, stop before the push and report what is missing or failing; the commit stays local, and the rest of this skill does not run: drop the remaining steps from the plan with `update_plan`, and end with "Then update or check the active plan and proceed to any remaining task."

Then check the upstream again, since Step 2 may have created the branch:

- Branch with an upstream: `git push`, which pushes to that upstream
- Branch without an upstream: `git push -u origin HEAD`, which creates the branch on `origin` and sets it as the upstream

## Step 8: Create or Update PR (if Requested)

Look up the open PR for the current branch again, as in Step 1, because the branch or the remote may have changed since then:

- **No PR** (exit 0 with `[]`) — run the `$dd-create-pr` skill, passing it the list of unapplied findings
- **Open PR** — run the `$dd-update-pr` skill, passing it the list of unapplied findings
- **Lookup failed** (non-zero exit) — create nothing. Tell the user the commit is pushed and the PR state is unknown, with the error output.

## Step 9: Run `$dd-watch-pr` Skill (if Chosen)

Give the final summary first, so the notices earlier steps saved for it do not wait behind a watch. Only a PR that Step 8 just created is offered a watch; otherwise drop this step from the plan with `update_plan`. A watch keeps this session busy until the PR looks merge-ready or the watch times out, and it can push fixes to the PR branch, so it runs only by choice. Follow `ship.watchPr` from Step 1: `always` runs the `$dd-watch-pr` skill with the new PR's number and says in one line that settings chose it, `never` skips the watch, and `ask` uses `request_user_input` with **Watch the PR** (Recommended), which runs the skill the same way, and **Don't watch**. When `request_user_input` is unavailable, as in a sub-agent or in Default mode without it, do not start a watch, and say so.

Then update or check the active plan and proceed to any remaining task.

## Rules

- When the list of unapplied findings is not empty and no PR will carry it, because the chosen option opens or updates no PR, the project's process cannot take the list, the PR lookup failed, or the skill stops early, report the findings in full in the final summary and say that they are recorded nowhere else.
- Run the `$dd-commit-rules` skill before every commit; do not commit without loading it first.
- Never stage or commit files containing secrets (`.env`, credentials, API keys). Warn if detected.
- Don't reference Daily-Dev's working files, in `.daily-dev/` or the artifact root (filenames, requirement IDs, shell references, headings), in branch names. Gitignored files are missing for anyone reading without local copies, and a tracked artifact root holds working notes that move or get deleted, so these references would not stay meaningful.
