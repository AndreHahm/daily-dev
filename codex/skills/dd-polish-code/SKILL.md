---
name: dd-polish-code
description: "Stage, format, lint, test, review, smoke test, and re-run itself until stable. Use when the user asks to \"polish code\", \"refine code\", \"iterate on code quality\", \"review loop\", \"clean up, test, and review loop\", or \"run the polish loop\"."
---

# Polish Code

## Task Tracking

At the start of every invocation (including re-runs from Step 7), use `update_plan` to track each step:

1. Run `$dd-stage` skill
2. Deterministic cleanup
3. Run `$dd-review-code` skill
4. Run `$dd-evaluate-findings` skill
5. Run `$dd-apply-findings` skill
6. Run `$dd-smoke-test` skill
7. Re-run `$dd-polish-code` skill if changed

## Step 1: Run `$dd-stage` Skill

Run the `$dd-stage` skill.

## Step 2: Deterministic Cleanup

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.lint commands.test` from the repository root, using `commands.lint` (default unset) and `commands.test` (default unset). A set `commands.lint` is the linter below and a set `commands.test` is the test-suite command later in this step; run each as written, and work out any that is unset from the project. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Run the project's formatter first, then the linter. Fix any lint errors or warnings that the formatter did not resolve. If the project has a combined format+lint script, use that.

Scan the lines this change adds (`git diff --cached`) for leftover debug artifacts that linters often miss: debug prints (`console.log`, `console.debug`, `print(`, `pprint(`, `dbg!`, `var_dump(`), debugger statements (`debugger;`, `breakpoint()`, `pdb.set_trace()`, `binding.pry`, `byebug`), and focused or newly skipped tests (`.only(`, `fit(`, `fdescribe(`, `.skip(`, `xit(`, `@pytest.mark.skip`). Confirm each match is what it looks like (a `.skip(` call, for example, must actually skip a test), then remove the ones that are clearly temporary. Keep output that belongs to the program, such as CLI output or calls to the project's logger, and mention any artifact whose purpose is unclear to the user instead of removing it.

Run the project's test suite to confirm nothing is broken. A lint or test run counts only when the command itself ran and its exit status reached the result: run it as given or inside an `&&` chain, with no `|| true`, `;`, or trailing `exit` or `cd` after it and no pipe into another command (such as `tee`, `tail`, `head`, or `grep`) without `set -o pipefail`. To shorten the output, write it to a temporary file outside the repository, read that, and judge by the recorded exit code. If tests fail, run the `$dd-investigate` skill to diagnose the root cause, apply the suggested fix, and re-run tests. Make one change per hypothesis. When a fix fails, go back to diagnosis with the evidence that ruled the hypothesis out instead of trying a variant of it; after two failed fixes for the same failure, question the assumption both relied on, and after three, stop fixing and escalate as dd-investigate's Escalation section says. If investigation cannot identify a root cause, stop and report with investigation findings.

Stage all changes made in this step before continuing.

## Step 3: Run `$dd-review-code` Skill

Run the `$dd-review-code` skill on the staged changes. If a diff command was passed in (for example the file-scoped diff from a Step 7 re-run), use it. Otherwise the diff command is `git diff --cached`.

## Step 4: Run `$dd-evaluate-findings` Skill

Run the `$dd-evaluate-findings` skill on the results from Step 3.

From iteration 2 on, also pass the round ledger `.daily-dev/rounds/polish-code.md`, so findings that earlier rounds already settled are not judged again.

## Step 5: Run `$dd-apply-findings` Skill

Run the `$dd-apply-findings` skill on the evaluated results.

Then record this round in the round ledger `.daily-dev/rounds/polish-code.md`. In iteration 1, replace the file; in later iterations, append. Add a `## Round <N>` section that lists each evaluated finding with its location, a one-line issue, a short verbatim quote of the text it concerns, and its outcome: applied, skipped with the reason, or the user's decision on an escalation.

Stage all changes made in this step before continuing.

## Step 6: Run `$dd-smoke-test` Skill

Before spawning any sub-agent, read the settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this skill passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so.

Run the `$dd-smoke-test` skill to produce the smoke test plan. Delegate test execution to a Codex sub-agent with the sub-agent settings. Pass the plan and the diff command (`git diff --cached`) into the sub-agent's context.

If any test fails, fix the issues and stage the fixes.

## Step 7: Re-run `$dd-polish-code` Skill if Changed

Check whether any file was edited during Steps 5-6. Any edit counts.

Before the gates below, read the settings: run `.daily-dev/bin/dd-config get oracleEscalation polishCode.maxAutoIterations` from the repository root, using `oracleEscalation` (default `ask`) and `polishCode.maxAutoIterations` (default `2`). M below is `polishCode.maxAutoIterations`, the number of runs before the hard cap. When `oracleEscalation` is `off`, leave out the oracle option. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

The iteration number below refers to the `$dd-polish-code` run currently executing Step 7. It is not the iteration number of a prospective re-run. Iteration 1 is the initial run, and iterations 2 to M+1 are automatic re-runs; later iterations exist only when the user opts in at the hard-cap ask. Iterations 1 to M always follow the classification gate (they never trigger the hard cap at their own Step 7, even when the automatic re-run they start would be iteration M+1). The hard cap fires at the end of iteration M+1 and every iteration after it. Carry the count in the arguments: every re-run passes `iteration=<N+1>`, where N is the current run's iteration, alongside its other arguments, including the diff command for Step 3. A run that receives no `iteration` argument is iteration 1.

**Iterations 1 to M, if changes were made**, classify what Steps 5-6 edited:

- **Structural edits** (fixed bugs, new or removed functions, changed function signatures, moved code between files, changed control flow, added or removed dependencies, corrected a stale or wrong comment that was itself a documentation bug) — run `$dd-polish-code` again as a fresh skill invocation. Scope the diff command to only the files modified in Steps 5-6: use `git diff --cached -- <file1> <file2> ...` as the diff command for `$dd-review-code`. Smoke test scope remains unchanged (full feature scope, not file-narrowed). If the round contains both structural and in-place edits, treat it as structural and re-run automatically.
- **In-place edits only** (renamed local variables without changing behavior, reformatted, adjusted whitespace, edited neutral comments) — output a summary of what changed, then use `request_user_input` to ask whether to run one more round or stop here. Do not silently continue or silently stop.

**Iterations 1 to M, if changes were made but you believe re-running is unnecessary**, use `request_user_input` to ask for skip permission. Do not skip silently.

**Iteration M+1 or later, if Steps 5-6 of this run made changes**, the hard cap is reached. This replaces the classification gate above for iteration M+1 and every iteration after it. Output a summary of what is still changing and whether it is structural or in-place. Then use `request_user_input` to offer these options: continue for another iteration, stop here and accept the current state, or, unless `oracleEscalation` is `off`, escalate to `$dd-consult-oracle` for a different perspective on the remaining issues.

When the user stops here and accepts the current state, close with the findings this loop leaves open, written as a list of unapplied findings: each with severity, file:line, title, suggested fix if any, why it was deferred (stopped at the iteration cap, or left as it is by the user), and which review raised it. It holds the remaining issues the summary named and the Escalate findings the user left as they are in any run of this loop. Findings `$dd-evaluate-findings` rejected are closed and stay off the list. Say "No unapplied findings" when the list is empty.

The re-invocation is a full, fresh run of this skill. Every step (1-7) executes with its own task tracking and skill invocations. "Scoped to modified files" only affects the diff command passed to `$dd-review-code`. It does not affect which steps run or whether skills are invoked.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Every step must run in every iteration. `$dd-review-code` runs a full review across parallel internal reviewers plus peer review, unless settings turn peer review off. `$dd-evaluate-findings` is a judgment gate that must run before `$dd-apply-findings`.
- Each step must invoke its designated skill by reading and following that installed skill's instructions, not by substituting inline reasoning.
- Re-invocations from Step 7 are full runs with fresh task tracking and complete skill invocations.
