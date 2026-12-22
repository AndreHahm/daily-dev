---
name: dd-config
description: "Show, explain, or change Daily-Dev settings, and set up a repository for them. Use when the user asks to \"configure daily-dev\", \"show daily-dev settings\", \"change a daily-dev setting\", \"set the subagent model\", \"turn off peer review\", \"set the test command for daily-dev\", \"share daily-dev settings with my team\", \"sync the daily-dev resolver\", \"migrate retired daily-dev settings\", or invokes $dd-config."
---

# Daily-Dev Settings

Daily-Dev settings come in layers. Highest first:

1. A request in the prompt for one run.
2. `.daily-dev/config.local.json`: your own overrides for one repository, gitignored. All worktrees of a clone share the main checkout's copy; the worktrees of a bare repository each keep their own.
3. `.daily-dev.json` at the repository root: the team's settings, tracked.
4. The `settings` object in `~/.daily-dev/config.json`: your defaults for every repository.
5. The skill's own default.

The resolver is the only thing that reads or writes the layer files. This skill runs it and explains what it prints. It has two copies: the project copy `.daily-dev/bin/dd-config` in each worktree, which skills run, and the user copy `~/.daily-dev/bin/dd-config`, which only restores the project copy. Below, `dd-config` means the project copy, run from the repository root. Take the action from the invocation input or the request:

- `show`: the default.
- `explain <key>`.
- `set <key> <value>`.
- `unset <key>`.
- `init`.
- `sync`: check both copies against their checksums, and copy one over the other.
- `migrate`: clean retired settings out of a layer file.

A request such as "turn off peer review" or "use sonnet for subagents" is a `set`. Find its key by running `dd-config example` and matching the request against the descriptions.

## Step 1: Find the Resolver

Look for the `daily-dev` command-line tool first: `command -v daily-dev`, then `"$(uv tool dir --bin)/daily-dev"` when that file is executable. Below, `daily-dev` means the one found.

**Outside a git repository** there is no project copy, and the user copy never answers in its place. Without the tool, say that settings need a repository, and go to Step 9. With it, `daily-dev config` reads and writes the user layer: for the `show`, `explain`, `set`, and `unset` actions, run each `dd-config` command of Steps 2 to 4 as `daily-dev config <same command> --json`, and say that only the user layer applies outside a repository. Its exit codes and output differ from the resolver's:

- Exit 0 is success. `example` prints the settings under `example`.
- Exit 1 lists the resolver's errors under `problems`. Steps 2 and 4 read them where they name `errors` or exit 2.
- Exit 2 is a usage error, such as an unknown key or a layer the key does not allow, quoted from `problems`. Step 4 reads it where it names exit 1.
- Exit 3 is a refusal: quote it and go to Step 9.

Step 4 then skips the layer question and writes with `--layer user`. A key the user layer cannot hold, such as `artifactRoot`, a layer the user named other than the user layer, `init`, `sync`, and `migrate` all need a repository: say so and go to Step 9. Otherwise go to the step for the action.

**Inside a repository**, run `.daily-dev/bin/dd-config --help` from the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again.

If the user copy is missing too, settings are not installed yet. Offer to put the user copy back, and if the user declines, go to Step 9:

- With the tool, run `daily-dev repair --json`. Say first that repair also puts back anything else install wrote that is missing, such as hooks or settings. When it exits 4, its `questions` are fixes only the user may agree to: ask each with `request_user_input` when it is available, otherwise in plain text, labeling the option the question marks `recommended` as "(Recommended)", write the answers as one JSON object of question `id` to option `value` to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"`, and run it again with `--answers <file> --confirm-user-answers`. Pass that flag only when the user picked every answer in the file; never answer a question yourself.
- Without the tool, offer to run the "Install the Settings Resolver" block in Step 1 of `~/.daily-dev/repo/codex/SETUP.md`, which installs the user copy.

Once the user copy is back, restore the project copy with `~/.daily-dev/bin/dd-config bin sync` and run `.daily-dev/bin/dd-config --help` again.

The resolver exits 0 on success and 1 on a usage error, with the message on stderr. It exits 2 on an error, listed under `errors`: the resolver crashed or lost its schema, a copy failed its checksums, or `artifactRoot` is unusable, which includes a team file or repository it cannot read. Quote every entry of `warnings` and `errors` as printed, since each names the file to fix. Then go to the step for the action.

## Step 2: Show

Run `dd-config show`. It prints every key with its value, its source (`local`, `team`, `user`, or `default`), and the skills that read it (`usedBy`).

Present a table of the keys that are not at their default, giving each one's value and source. Then give a single line saying how many keys are at their default. List those keys only if the user asks for them.

Mark a key whose `usedBy` is empty as not read by any skill yet, so nobody sets it expecting an effect. When a warning says a key is retired, offer the `migrate` action. On exit 2, say which value is unusable and offer to fix it with Step 4. Go to Step 9.

## Step 3: Explain

For `explain <key>`, run `dd-config example` and `dd-config get <key>`. Report:

- the key's description, with its allowed values, layer limits, and the skills that read it;
- its default;
- its current value and the layer that set it.

Go to Step 9.

## Step 4: Set or Unset

1. **Pick the layer.** If the user named a layer, use it. `artifactRoot` can only go in the team layer. Otherwise use `request_user_input` with three options, and put the recommended one first with "(Recommended)":
   - **Team:** this repository, for everyone who clones it.
   - **User:** every repository, only for you.
   - **Local:** this repository, only for you, overriding your own and the team's values.

   Recommend **Team** for choices that belong to the repository: `commands.*`, `branches.*`, `commit.*`, `reports.*`, `aiReviewers`, and `projectSkills.dir`. Recommend **User** for every other key, since those are personal choices. Recommend **Local** only when the user wants this repository to differ from the value they get elsewhere.
2. **Check a command first.** A `commands.*` value runs on the machine of everyone who uses the layer. Offer to run it once now to see that it works, offering **Run it once** (Recommended) and **Skip**. Report the exit code and the end of its output.
3. **Confirm a team write.** The team layer is the tracked `.daily-dev.json`, so a change there reaches everyone. Show the key, the old and new value, and the file. Confirm with `request_user_input`, offering **Write it** (Recommended) and **Cancel**. Say that the file needs committing to take effect for others.
4. **Write it.** Run `dd-config set <key> <value> --layer <layer>`, or `dd-config unset <key> --layer <layer>` for a removal. The resolver reads the value as JSON when that fits the key's type, and as a plain string otherwise; it validates the value and keeps the other keys. If it exits 1, quote its message and go to Step 9. For an unknown key, the message names the closest known keys, if any, so offer the one that fits the request.
5. **Confirm the result.** Run `dd-config get <key>` and report the value now in effect, with its source. A higher layer can still override the new value; when one does, name that layer.

6. **Move existing files for `artifactRoot`.** After the new value is written and confirmed, list the durable files in the old root: `plans/`, `specs/`, `shells/`, `ideas/`, `playbook/`, `understand/`, `prototypes/`, `issues/`, `bakeoffs/`, `recaps/`, `optimize-reports/`, `improvements.md`, `threat-model.md`, `test-plan.md`, and the reports `audit`, `onboarding`, `swot`, and `codebase-map` (`.md` and `.html`). Offer to move them with **Move them** (Recommended) and **Leave them** via `request_user_input`. To move, create the new folder first (`mkdir -p <new root>`), then use `git mv` for tracked files and `mv` otherwise. Then offer to rewrite the `spec:` and similar frontmatter paths in moved shells and plans that still name the old root, and, when `playbook/` moved, the playbook's pointer sections in `CLAUDE.md` and `AGENTS.md`, which name its path. When the old root was gitignored and the new one is not, say that the moved files are now visible to git. Transient files, handoffs, and `retro-ledger.jsonl` stay in `.daily-dev/`, because handoffs and the retro ledger can hold personal data or secrets.
Go to Step 9.

## Step 5: Init

`init` prepares the current repository. With the `daily-dev` tool that Step 1 found, run `daily-dev init --json`: it does items 1 to 3 below, and reports each path git does not ignore under `problems`, which you report as item 3 says. It refuses a resolver git tracks; quote that and ask the user to untrack it first (`git rm --cached`). Then go to item 4. Without the tool:

1. **Install the project copy.** Run `~/.daily-dev/bin/dd-config bin sync`. It copies the user copy's resolver, schema, `daily-dev.gitignore`, and `SHA256SUMS` into `.daily-dev/bin/` of the main checkout, after checking them against their checksums, and first writes the lines of `daily-dev.gitignore` that `.daily-dev/.gitignore` lacks, removing none. It warns about a path git already tracks that the file lists. It refuses to write over files git tracks: anyone who can push could change a tracked resolver, so ask the user to untrack them first (`git rm --cached`). Report its `warnings`.
2. **Write the reference file.** Write `dd-config example` to `.daily-dev/config.example.json`. That file lists every key with its default and description.
3. **Check the gitignore.** Check that git ignores what the resolver reads and runs: `git check-ignore .daily-dev/bin/dd-config .daily-dev/bin/config.schema.json .daily-dev/bin/daily-dev.gitignore .daily-dev/bin/SHA256SUMS .daily-dev/config.local.json` prints each path it ignores. For each path it does not print, say so: it would show up in commits. The sync in Step 1 writes the missing lines of `daily-dev.gitignore` into `.daily-dev/.gitignore`, so the fix goes there: point to Step 2 of `~/.daily-dev/repo/codex/SETUP.md`, which writes those lines, and name any line of the user's in that file that re-includes the path. Never add `.daily-dev/` to the global gitignore or to the repository's own `.gitignore`: that would hide the durable files meant to be shared.
4. **Say how to share settings.** Create `.daily-dev.json` with `$dd-config set <key> <value>` and the team layer, then commit it.

Go to Step 9.

## Step 6: Sync

Run `dd-config bin status`. It prints both copies with each file's SHA-256, whether the files match the copy's `SHA256SUMS`, whether the copies match each other (`inSync`), and, for the project copy, which files git tracks or does not ignore. It exits 1 when it lists `problems`.

Report the problems. A copy that fails its checksums was changed after it was installed: reinstall the user copy with `daily-dev repair --json` when Step 1 found the `daily-dev` tool, answering its questions as Step 1 says, and otherwise with the "Install the Settings Resolver" block in Step 1 of `~/.daily-dev/repo/codex/SETUP.md`, then sync. When the copies differ, use `request_user_input` to pick the direction:

- **Restore the project copy from the user copy** (Recommended): `~/.daily-dev/bin/dd-config bin sync`. The user copy is the one Daily-Dev's updates refresh.
- **Restore the user copy from the project copy**: `.daily-dev/bin/dd-config bin sync`, for a machine whose user copy is missing or broken. It works only while the project copy matches `~/.daily-dev/repo/config/SHA256SUMS`, because a project copy vouches only for itself; otherwise reinstall the user copy from the repository.

Sync copies only files that pass their checksums. Run `dd-config bin status` again and report the result. Go to Step 9.

## Step 7: Migrate

A retired setting is one Daily-Dev no longer reads. The resolver ignores it and warns with a one-line reason; only `migrate` changes the file. Take the layers from the warnings that say a key is retired (each names its file), or the layer the user named. When the request went straight to `migrate`, so no earlier step printed those warnings, run `dd-config validate` first and take the layers from its `problems` that say a key is retired.

1. **Preview.** For each layer, run `dd-config migrate --layer <layer> --dry-run`. It lists each retired key with its `action` and `reason`: `removed`; `migrated`, with the new `value` under `target`; or `kept`, with a `note` saying why. A rename never overwrites a target already set in that layer: the target keeps its value and the retired key is removed. Show the list.
2. **Confirm.** Use `request_user_input`, offering **Apply** (Recommended) and **Cancel**, once for all layers. For the team layer, say that `.daily-dev.json` is tracked and needs committing to take effect for others. When `request_user_input` is unavailable, say how to apply the preview, skip item 3, and go to Step 9.
3. **Apply.** Run `dd-config migrate --layer <layer>` for each layer, and report what changed. For each `kept` key, relay its note: a key that moved to another file stays until that file holds its value, so offer to move it there and migrate again.

Go to Step 9.

## Step 8: Unknown Action

If the action is none of the above, list the actions with one line each, and go to Step 9.

## Step 9: Finish

Then update or check the active plan and proceed to any remaining task.

## Rules

- Change layer files only with `dd-config set`, `dd-config unset`, and `dd-config migrate`, which validate the value and keep the other keys. Never edit them by hand.
- When `request_user_input` is unavailable, write to the user layer, or the local layer for a key the team should own, and never to the team layer. Never run a command to test it. Say which layer was used.
