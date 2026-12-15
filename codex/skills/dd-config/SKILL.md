---
name: dd-config
description: "Show, explain, or change Daily-Dev settings, and set up a repository for them. Use when the user asks to \"configure daily-dev\", \"show daily-dev settings\", \"change a daily-dev setting\", \"set the subagent model\", \"turn off peer review\", \"set the test command for daily-dev\", \"share daily-dev settings with my team\", or invokes $dd-config."
---

# Daily-Dev Settings

Daily-Dev settings come in layers. Highest first:

1. A request in the prompt for one run.
2. `.daily-dev/config.local.json`: your own overrides for one repository, gitignored. All worktrees of a clone share the main checkout's copy; the worktrees of a bare repository each keep their own.
3. `.daily-dev.json` at the repository root: the team's settings, tracked.
4. The `settings` object in `~/.daily-dev/config.json`: your defaults for every repository.
5. The skill's own default.

The resolver `~/.daily-dev/bin/dd-config` is the only thing that reads or writes the layer files. This skill runs it and explains what it prints. Take the action from the invocation input or the request:

- `show`: the default.
- `explain <key>`.
- `set <key> <value>`.
- `unset <key>`.
- `init`.

A request such as "turn off peer review" or "use sonnet for subagents" is a `set`. Find its key by running `dd-config example` and matching the request against the descriptions.

## Step 1: Find the Resolver

Run `~/.daily-dev/bin/dd-config --help`. If the command is missing, settings are not installed yet. The "Install the Settings Resolver" block in Step 1 of `~/.daily-dev/repo/codex/SETUP.md` installs them. Offer to run that block. If the user declines, go to Step 7.

The resolver exits 0 on success and 1 on a usage error, with the message on stderr. It exits 2 on an error, listed under `errors`: the resolver crashed or lost its schema, a project copy failed, or `artifactRoot` is unusable, which includes a team file or repository it cannot read. Quote every entry of `warnings` and `errors` as printed, since each names the file to fix. Then go to the step for the action.

## Step 2: Show

Run `dd-config show`. It prints every key with its value, its source (`local`, `team`, `user`, or `default`), and the skills that read it (`usedBy`).

Present a table of the keys that are not at their default, giving each one's value and source. Then give a single line saying how many keys are at their default. List those keys only if the user asks for them.

Mark a key whose `usedBy` is empty as not read by any skill yet, so nobody sets it expecting an effect. On exit 2, say which value is unusable and offer to fix it with Step 4. Go to Step 7.

## Step 3: Explain

For `explain <key>`, run `dd-config example` and `dd-config get <key>`. Report:

- the key's description, with its allowed values, layer limits, and the skills that read it;
- its default;
- its current value and the layer that set it.

Go to Step 7.

## Step 4: Set or Unset

1. **Pick the layer.** If the user named a layer, use it. `artifactRoot` can only go in the team layer. Otherwise use `request_user_input` with three options, and put the recommended one first with "(Recommended)":
   - **Team:** this repository, for everyone who clones it.
   - **User:** every repository, only for you.
   - **Local:** this repository, only for you, overriding your own and the team's values.

   Recommend **Team** for choices that belong to the repository: `commands.*`, `branches.*`, `commit.*`, `reports.*`, `aiReviewers`, and `projectSkills.dir`. Recommend **User** for every other key, since those are personal choices. Recommend **Local** only when the user wants this repository to differ from the value they get elsewhere.
2. **Check a command first.** A `commands.*` value runs on the machine of everyone who uses the layer. Offer to run it once now to see that it works, offering **Run it once** (Recommended) and **Skip**. Report the exit code and the end of its output.
3. **Confirm a team write.** The team layer is the tracked `.daily-dev.json`, so a change there reaches everyone. Show the key, the old and new value, and the file. Confirm with `request_user_input`, offering **Write it** (Recommended) and **Cancel**. Say that the file needs committing to take effect for others.
4. **Write it.** Run `dd-config set <key> <value> --layer <layer>`, or `dd-config unset <key> --layer <layer>` for a removal. The resolver reads the value as JSON when that fits the key's type, and as a plain string otherwise; it validates the value and keeps the other keys. If it exits 1, quote its message and go to Step 7.
5. **Confirm the result.** Run `dd-config get <key>` and report the value now in effect, with its source. A higher layer can still override the new value; when one does, name that layer.

6. **Move existing files for `artifactRoot`.** After the new value is written and confirmed, list the durable files in the old root: `plans/`, `specs/`, `shells/`, `ideas/`, `handoff/`, `understand/`, `prototypes/`, `issues/`, `improvements.md`, `threat-model.md`, `test-plan.md`, `retro-ledger.jsonl`, and the reports `audit`, `onboarding`, `swot`, and `codebase-map` (`.md` and `.html`). Offer to move them with **Move them** (Recommended) and **Leave them** via `request_user_input`. To move, create the new folder first (`mkdir -p <new root>`), then use `git mv` for tracked files and `mv` otherwise. Then offer to rewrite the `spec:` and similar frontmatter paths in moved shells and plans that still name the old root. When the old root was gitignored and the new one is not, say that the moved files are now visible to git, and that handoffs and `retro-ledger.jsonl` hold session details the team may not want committed. Transient files stay in `.daily-dev/`.
Go to Step 7.

## Step 5: Init

`init` prepares the current repository:

1. **Install the project copy.** Copy `~/.daily-dev/bin/dd-config` and `~/.daily-dev/bin/config.schema.json` into `.daily-dev/bin/` of the main checkout.
   - The resolver in `~/.daily-dev/bin` hands every call made in this repository and its worktrees to that copy, so the repository keeps its resolver version when Daily-Dev updates.
   - The copy is skipped whenever its schema lacks a key a skill asks for.
   - The copy is never run while git tracks it or does not ignore it.
   - `$dd-check-daily-dev` notes when the two copies differ, and running `init` again refreshes the project copy.
2. **Write the reference file.** Write `dd-config example` to `.daily-dev/config.example.json`. That file lists every key with its default and description.
3. **Check the gitignore.** Check that the folder is ignored with `git check-ignore -q .daily-dev/`. If it is not, say so: the local layer would show up in commits, and the project copy will not run. Point to Step 2 of `~/.daily-dev/repo/codex/SETUP.md`, which adds `.daily-dev` to the global gitignore.
4. **Say how to share settings.** Create `.daily-dev.json` with `$dd-config set <key> <value>` and the team layer, then commit it.

Go to Step 7.

## Step 6: Unknown Action

If the action is none of the above, list the actions with one line each, and go to Step 7.

## Step 7: Finish

Then update or check the active plan and proceed to any remaining task.

## Rules

- Change layer files only with `dd-config set` and `dd-config unset`, which validate the value and keep the other keys. Never edit them by hand.
- When `request_user_input` is unavailable, write to the user layer, or the local layer for a key the team should own, and never to the team layer. Never run a command to test it. Say which layer was used.
