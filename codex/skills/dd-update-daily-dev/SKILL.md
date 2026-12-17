---
name: dd-update-daily-dev
description: "Update installed Daily-Dev Codex skills from the local repo with a dynamic changelog, conflict resolution for customized skills, and guided user experience. Use when the user asks to \"update daily-dev\", \"update daily-dev skills\", \"reinstall daily-dev\", \"upgrade daily-dev\", or \"update daily-dev for codex\"."
---

# Update Daily-Dev

Update every Daily-Dev install with the `daily-dev` command-line tool, merging the skills the user customized. Without the tool, follow the latest Codex UPDATE.md from the local repo.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Find the CLI
2. Plan and answer the questions
3. Merge the customized skills
4. Report

## Step 1: Find the CLI

Look for the tool: `command -v daily-dev`, then `"$(uv tool dir --bin)/daily-dev"` when that file is executable. Below, `daily-dev` means the one found. When only the second finds it, run each `daily-dev` command below with that folder first on the `PATH` (`PATH="$(uv tool dir --bin):$PATH" daily-dev ...`), so that a reinstalled `daily-dev` can hand the run over to itself. When neither finds it, call `update_plan` with a shortened step list that omits Steps 2 to 4, and go to "Without the CLI".

## Step 2: Plan and Answer the Questions

Run `daily-dev update --json`. It fetches the Daily-Dev remote, plans the update of every install, and either applies it or stops for answers. Act on its exit code:

- **4:** questions wait, listed under `questions`, and no install has changed yet; the run only saves its state, so the rerun with the answers updates to the same commit. The output also holds the plan the answers decide: `notes`, and for each entry of `targets` its scope and root, `status`, `migrations`, `changelog`, and what happens to each skill in `matrix`, plus any `problems`, such as a blocked migration. Output that plan as text first, then ask the questions:
  - Ask every question with `request_user_input` when it is available, up to three per call; otherwise ask in plain text. Each question has an `id`, a `text`, and `options`, each with a `value`, `label`, `description`, and `recommended`. Label the recommended option "(Recommended)" and put it first. When there are more than three options, list them all as text and offer the three likeliest; the user can name another under "Other". When `multiple` is true, list the options as text and let the user name several.
  - A question with a `pattern` and no options takes free text: ask it in text, or offer its `default` and let the user type another value under "Other". The answer must match `pattern`.
  - Write the answers as one JSON object of `id` to option `value` (a list when `multiple`) to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"`, and run `daily-dev update --json --answers <file>` again. Add `--confirm-user-answers` only when every answer to a question with `userOnly: true` is one the user picked in this conversation; never answer such a question yourself.
  - New questions can follow earlier answers: keep every answer in the same file and repeat until the exit code is not 4.
- **0:** when the output has a `merges` list, even an empty one, the update is applied: go to Step 3. Otherwise nothing was applied, because every install was already current or the user chose to stop: say which, and go to Step 4.
- **1:** quote each entry of `problems`. A problem that says to run the update again resumes it at the step that failed; one that says to run `daily-dev update --continue` finishes a run the reinstalled `daily-dev` could not take over. Ask the user, with `request_user_input` when it is available, offering **Run it again** (Recommended), which reruns the same command (with `--continue` when the problem names it) and returns to the top of this list, and **Stop**. When the output has a `merges` list, go to Step 3; otherwise, or on **Stop**, go to Step 4.
- **2:** a usage error. When a problem names a question `id`, its answer was not one of the options or did not match `pattern`: ask that question again, correct the answers file, and run it again. Otherwise quote the problem and go to Step 4.
- **3:** the update refused, for example because another run holds the lock, the clone has local changes, or an install changed since the plan. Quote the `problems` and `warnings`. When a message suggests `--restart`, ask the user, with `request_user_input` when it is available, offering **Plan again** (Recommended), which reruns once with `--restart --answers <file>` and the same answers file and returns to the top of this list, and **Stop**. Otherwise, or on **Stop**, go to Step 4.

Report the `notes` and `warnings` the run prints, such as the tracked files the user has to commit.

## Step 3: Merge the Customized Skills

Skip this step when the output's `merges` list is empty.

Each merge names an install, a `skill`, and a `folder` holding `base` (the old upstream), `ours` (the user's copy), `theirs` (the new upstream), `result`, and `manifest.json`, whose `files` list each file and what happened to it. For each merge:

1. Read every file in `result` the manifest marks `conflict` without `needsResolution`, next to its versions in `base`, `ours`, and `theirs`. Keep both the user's customization and the upstream change, and remove every conflict marker.
2. For an entry with `needsResolution` (a binary file, a link, a file deleted on one side and changed on the other, a path that is a file in one tree and a folder in another), the right version is the user's call: ask the user, with `request_user_input` when it is available, offering the versions that exist, put the chosen one in `result`, and set `"resolved": true` in its manifest entry. For a path that is a file in one tree and a folder in another, `result` can only hold the files the manifest lists.

Output what each merge keeps from the user's copy and what it takes from upstream. Then ask the user, with `request_user_input` when it is available, offering **Install the merges** (Recommended) and **Leave them for later**. To install, run `daily-dev update --finish-merges --json`. When it refuses (exit 3), its problem's message lists, one per line, what keeps a merge from installing: a conflict marker, an unresolved entry, or a file the manifest does not name, which you fix in `result` or `manifest.json` before running it again. A line that says to run `daily-dev update` means that merge must be prepared again: go back to Step 2. To leave them, say that `daily-dev update --finish-merges` installs them later and that the install keeps its `ref` until then.

## Step 4: Report

Report, for each install, the migrations that ran, the skills updated, added, removed, merged, or kept, the files the user still has to commit (`commit`), and any problems left. When the update applied, say that a new session loads the updated skills. Remove the answers file, which holds the user's choices.

Then update or check the active plan and proceed to any remaining task.

## Without the CLI

Read `~/.daily-dev/config.json` to determine `repoMode`. Determine the upstream remote:

- Clone or source: `origin`
- Fork: `upstream`

Read the guide from the head of the remote's default branch, the newest guide, which knows how to update to releases; an older checkout's guide may not. Fetch only that branch, without tags, so the clone's own tags stay as they are. Set `r` to the remote:

```bash
r=origin   # a fork: r=upstream
b=$(git -C ~/.daily-dev/repo ls-remote --symref -- "$r" HEAD | awk '$1 == "ref:" && $3 == "HEAD" { sub("^refs/heads/", "", $2); print $2; exit }')
git -C ~/.daily-dev/repo check-ref-format "refs/heads/$b" || { echo "cannot tell the default branch of $r (got '$b')" >&2; exit 1; }
git -C ~/.daily-dev/repo fetch --quiet --no-tags -- "$r" "+refs/heads/$b:refs/remotes/$r/$b" &&
  git -C ~/.daily-dev/repo show "refs/remotes/$r/$b:codex/UPDATE.md"
```

Follow the fetched UPDATE.md instructions from start to finish. Its Phase 1 Step 1 fetches the releases and picks the one each install updates to; an update moves an install only to a release, never to the branch's newest commit.

Then update or check the active plan and proceed to any remaining task.
