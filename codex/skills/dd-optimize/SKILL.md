---
name: dd-optimize
description: "Improve a measured metric (build time, latency, bundle size, memory, pass rate) through a loop of small experiments, each kept only when it beats the measured noise and passes the gates, with every result logged to disk. Use when the user asks to \"optimize this\", \"make the build faster\", \"reduce bundle size\", \"speed this up\", \"cut memory use\", \"improve this metric\", or \"run an optimization loop\". Not for metrics that need human or model judgment, and not for diagnosing why something is slow."
---

# Optimize

Improve one metric that a command can measure, through experiments that each try one hypothesis and are kept only on evidence. A gain has to beat luck: the unchanged code is measured against itself first, and a result inside that spread is inconclusive, never a win. The run's files under `.daily-dev/optimize/<slug>/` and its branch `optimize/<slug>` are its record; [references/run-files.md](references/run-files.md) defines the spec, the baseline, and the log.

On resume, when `.daily-dev/optimize/<slug>/` already exists, switch to the existing `optimize/<slug>` branch (never create it again) and continue at the first step whose output is missing from the run files; a run already approved at Step 3 needs no second approval. The branch's commits decide what was kept and the log records what was tried: before the next experiment, make the mutable scope match the branch tip, and add a log line for any kept commit that has none.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Define the target
2. Measure the baseline
3. Confirm the run
4. Run the experiments
5. Report the results

## Step 1: Define the Target

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.test` from the repository root, using `commands.test` (default unset). When `commands.test` is set, include it among the gates unless the user names other gates instead. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. Write `spec.yaml` with the user's metric and its direction, the command that measures it, the gates a change must pass (usually the tests), what may change and what must not, the constraints a kept change must respect, and the stop rules. The measurement command, the gates, and the tests are always immutable, since a change that edits them can win without improving anything.

When the metric needs judgment rather than a command (prompt quality, ranking relevance), say this skill does not cover it, call `update_plan` with a step list that omits the remaining steps, and end with the continuation line at the end of Step 5.

The run depends on the mutable scope, the measurement command, and the gates having no uncommitted changes, so a baseline can be reproduced from a commit and an undo touches only this skill's edits. When any of them has uncommitted changes, use `request_user_input` to ask the user to commit or stash them first; if you are a sub-agent (`request_user_input` is not available to sub-agents), report the dirty files, call `update_plan` with a step list that omits the remaining steps, and end with the continuation line at the end of Step 5.

## Step 2: Measure the Baseline

Run the gates on the unchanged code; when one fails, report it and continue with Step 3, where only adjusting or stopping is offered. Then run the measurement command at least three times. Record every value, the median, the spread, the starting commit, and the starting branch in `baseline.json`; the smallest gain the run accepts is never less than the spread.

Then check that the harness can tell a real gain from a shortcut: make a throwaway change that would improve the number if the harness did not notice the missing work (skipping work, for a metric that falls when less is done), confirm the gates reject it, and undo it. A shortcut that scores worse without being caught tests nothing, so pick one that would score better. When the harness accepts the shortcut, name the missing check.

## Step 3: Confirm the Run

Output the spec, the baseline with its spread, the result of the shortcut check, and the stop rules as text. If you are a sub-agent, stop here: call `update_plan` with a step list that omits Step 4, and continue with Step 5 to report the baseline.

Otherwise, use `request_user_input`. Offer **Start the experiments** (Recommended) only when the gates passed on the unchanged code, the spread leaves room for a plausible gain, and the shortcut check passed; otherwise lead with **Adjust the spec** (Recommended) and say which condition failed. Also offer **Stop here**. On an adjustment, update the spec, repeat Step 2 when the measurement or the gates changed, and ask again. On **Stop here**, call `update_plan` with a step list that omits Step 4, and continue with Step 5.

## Step 4: Run the Experiments

Create the branch `optimize/<slug>` from the starting commit, and run the `$dd-commit-rules` skill before the first commit. Then, one experiment at a time:

1. **State the hypothesis** with the expected benefit in the metric's units (a range or "unknown" is fine). When a cheaper measurement, such as a profile or a per-stage timing, would change which hypothesis to try, take it first.
2. **Make the change** within the mutable scope only.
3. **Run the gates, then measure** as many times as the baseline did.
4. **Decide.** Keep the change only when the gates pass, the diff touches only the mutable scope, the median beats the current baseline by more than the smallest accepted gain, and the diff shows it did not score by skipping work the harness does not observe or by breaking a constraint. Read the diff more slowly when the gain is far above the estimate, and when a shortcut was the cause, record the check the harness lacks.
5. **Record it.** Commit a kept change with only this experiment's files, in a message that describes the change and follows the commit rules; its measurement becomes the baseline for the next experiment. Undo any other change: the undo is done when the mutable scope matches the last kept commit, new files included. Append the result to `log.jsonl`, read the line back, and only then report it to the user in one line.

Stop when a stop rule fires, the target is reached, or no hypothesis worth its cost remains. Do not push.

## Step 5: Report the Results

When any change was kept, measure the starting commit and the final commit back to back, the same number of runs each, and report that pair in the metric's units with the spread and the number of runs; give the earlier baseline only as context. Do not add up percentages from successive changes. List the kept commits, the undone and inconclusive experiments with why, each check the harness turned out to lack, and how each estimate compared with what was measured. Name the branch the user is on now and the branch they started from, and suggest reviewing the branch's changes against the starting commit before shipping them.

Then update or check the active plan and proceed to any remaining task.
