---
name: dd-setup-project
description: "Scaffold or complete a repository's development tooling from Daily-Dev's development standard: linters, formatters, type checking, tests with a coverage gate, pre-commit hooks, secret scanning, dependency updates, GitHub Actions CI, and a task runner. Shows the plan and changes nothing without approval. Use when the user asks to \"set up this project's tooling\", \"set up project tooling\", \"scaffold tooling\", \"bootstrap a new project\", \"add CI and pre-commit hooks\", or \"complete the tooling for this repo\". Not for installing Daily-Dev itself. For which tools the standard picks, without writing files, use $dd-dev-standards; for a gap report alone, use $dd-review-tooling."
---

# Set Up Project

Scaffold the tooling Daily-Dev's development standard gives a repository, or fill the gaps in the tooling it already has. Every file this skill creates or changes is approved first, and it stages nothing.

Optional input: the invocation input (the text after the skill name, from the user or a calling skill), the languages for a new project or a part of the tooling to set up (for example `python`, `go rust`, or `ci only`).

## Task Tracking

At the start, use `update_plan` to track each step:

1. Detect the project
2. Run `$dd-dev-standards` skill
3. Plan the changes
4. Write the configuration
5. Verify the checks
6. Record the commands
7. Report

When a step ends the workflow early (the user declines the plan, or a precondition fails), call `update_plan` with a shortened step list that omits the remaining steps, then still end with the plan line of Step 7. When Step 3 ends with nothing approved to create, change, install, or apply, mark Steps 4 and 5 completed without doing them and go to Step 6.

## Step 1: Detect the Project

Work from the git repository root. Outside a git repository, ask the user whether to run `git init` in the current folder (**Initialize** (Recommended), **Cancel**), using `request_user_input` when it is available in the current mode; on Cancel, stop. If you are a sub-agent, stop and report that the folder is not a git repository.

List the languages in the repository from their source files and manifests, skipping vendored and generated folders such as `node_modules/`, `vendor/`, and `target/`, and list the tooling it already has: linters, formatters, type checkers, test runners, pre-commit configuration, CI workflows, the Dependabot configuration, the lockfiles, and any task-runner file or package scripts.

A repository with no source files is a new project. Take its languages from the invocation input; when it names none, ask the user directly which of Python, JavaScript or TypeScript, Go, Rust, and shell the project uses, since the answer can name several. If you are a sub-agent, stop and report the open choice.

When the invocation input limits the work to one part of the tooling, keep that limit through every later step.

## Step 2: Run `$dd-dev-standards` Skill

Load the `$dd-dev-standards` skill, and read each reference its routing names for the languages from Step 1, for the shared gates, and for every file the setup may write, the CI workflows included. Settle each choice the standard leaves to the project here, such as the JavaScript and TypeScript profile, so the plan in Step 3 is complete.

## Step 3: Plan the Changes

Read the settings first: run `.daily-dev/bin/dd-config get standards.mode standards.taskRunner` from the repository root, using `standards.mode` (default `greenfield`) and `standards.taskRunner` (default `make`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. A request in the prompt for this run overrides either setting.

Compare what Step 1 found with what the standard gives each language and the shared gates, and plan only what is missing: a file the repository lacks, or a section or entry missing from a file it has. Keep every tool the project already uses. In `advise` and `enforce` mode, also list each deviation from the standard in the existing tooling as an optional change, left out unless the user picks it.

Show the plan as text before asking:

- **Create:** each new file and what it holds.
- **Change:** each existing file, with the sections or entries to add.
- **Install:** each tool and environment command to run, such as installing the git hook or syncing the environment.
- **Optional:** the deviations, in `advise` and `enforce` mode, and applying the new formatters and hook fixes to the existing files, when the check-only commands of Step 5 would fail on them.

When the plan has nothing to create, change, or install, say so, and ask only about the optional items, if there are any.

Ask the user, using `request_user_input` when it is available in the current mode: **Apply the plan** (Recommended), **Choose per file**, and **Cancel**. Apply the plan covers Create and Install, and still asks about each file under Change with **Change** and **Keep as is**. On Choose per file, ask instead about each file under Create with **Create** and **Skip**, each file under Change with **Change** and **Keep as is**, and the install commands in one more question with **Run them** and **Skip**. Ask these questions up to three per call. On either answer, run only the install commands whose files were approved. Offer the optional items last, one question each with **Keep as is** (Recommended) and **Adopt**, up to three questions per call. On Cancel, stop.

If you are a sub-agent, change nothing: report the plan as the result and stop.

## Step 4: Write the Configuration

Write each approved file from the standard's templates, reading the reference that holds a file's template again before writing it when it is no longer in view, filling in the project's name, layout, and commands. Look up every version, hook revision, and action SHA as the standard's version rules say, and keep a list of each value left unverified.

In an existing file, add the approved sections and entries next to the project's own and leave the rest of the file as it was.

Run the approved install commands after the files are written.

## Step 5: Verify the Checks

Record `git status --porcelain` first, so the report can name every file this step changes.

Set the coverage gate first, as the standard's testing rules say: when they call for the measured coverage, measure it with the full test run and write that value into the files from Step 4.

When the user approved applying the new formatters and hook fixes to the existing files in Step 3, run the formatters and the pre-commit hooks over all files now. Otherwise run the pre-commit hooks, which apply fixes, only over the files this skill created or changed.

Then run the check-only form of every check the new configuration defines, the forms CI runs: each language's format check, lint, type check, and tests, and the workflow checks on the CI workflows. Prefer the task-runner targets or package scripts: when Step 4 wrote the standard's `check`, it runs the lint, test, and audit targets in one command, and `hooks` runs the workflow checks.

Fix each failure the new configuration caused, such as a wrong path, a missing dependency, or a mismatch between CI and the local commands. Beyond what the user approved, do not change the project's own files to pass a new check: a lint, type, format, or workflow finding in an existing file goes into the report with its count, and so does an audit advisory in a dependency the project already had; leave its version as it is. An audit that fails because it cannot reach its advisory database is reported as unverified, not retried. Run the checks again until each passes or fails only on such existing findings; when a fix does not change a failure, stop retrying it and report it as unresolved.

## Step 6: Record the Commands

Skip this step when the task runner or package scripts the project now has give no test, lint, or build command. When Step 4 wrote the standard's targets or scripts, each command is the one of that name, such as `make lint` or `pnpm run lint`; the standard's `lint` also runs the format check and the type check. A task runner the project already had gives its own commands for these.

Read the commands already recorded: run `.daily-dev/bin/dd-config get commands.test commands.lint commands.build` the same way as in Step 3, using `commands.test` (default unset), `commands.lint` (default unset), and `commands.build` (default unset). When each recorded value already equals the new command, skip the rest of this step.

Ask the user whether to record the project's commands as Daily-Dev's commands for this repository, so other skills run the same ones, showing each recorded value next to the new one: **Record the unset ones** (Recommended), **Record all**, and **Skip**, using `request_user_input` when it is available in the current mode. Record them by running the `$dd-config` skill once for each, as `set <key> "<command>"` in the local layer, with the command quoted as one value. If you are a sub-agent, skip this step and name the commands in the report.

## Step 7: Report

Summarize:

- The files created and changed, and the tools installed.
- Each check from Step 5 and its result, with any finding left in the project's own files, any unresolved failure, and every file Step 5 changed.
- Each version or SHA left unverified, and each Dependabot ecosystem dropped because the GitHub instance rejected it.
- The deviations left in place, in `advise` and `enforce` mode.
- The commands recorded in Step 6.

Leave the changes unstaged: `$dd-stage` stages them when the user wants a commit.

Then update or check the active plan and proceed to any remaining task.
