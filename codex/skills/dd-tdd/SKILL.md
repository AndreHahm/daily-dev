---
name: dd-tdd
description: "Build a feature or fix a bug test-first with a red-green-refactor loop, one vertical slice at a time, testing behavior through public interfaces. Use when the user asks to \"use TDD\", \"do this test-first\", \"write the test first\", \"red-green-refactor\", \"test-driven development\", \"start with a failing test\", or \"TDD this feature\"."
---

# Test-Driven Development

Build the change one behavior at a time: write one failing test, make it pass with minimal code, repeat, and refactor only on green. Tests verify behavior through public interfaces, so they survive internal refactors.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

Optional: the invocation input (the text after the skill name, from the user or a calling skill) contains the feature or bug to build test-first.

Work in vertical slices. Writing all tests first and then all the code (horizontal slicing) produces tests of imagined behavior that check the shape of things rather than what the code does:

```
WRONG (horizontal):        RIGHT (vertical):
  RED:   test1..test5        test1 -> impl1
  GREEN: impl1..impl5        test2 -> impl2
                             test3 -> impl3
```

Each test responds to what the previous cycle taught you.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Detect the test command
2. Plan the behaviors
3. Tracer bullet
4. Incremental loop
5. Refactor on green
6. Report

## Step 1: Detect the Test Command

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.test commands.testSingle` from the repository root, using `commands.test` (default unset) and `commands.testSingle` (default unset). A set `commands.test` is the full-suite command, and a set `commands.testSingle` runs one test file or test, with `{target}` replaced by the test file or test name; run each as written. Find any that is unset as below. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Find how the project runs its tests. Check, in order: project instructions (`AGENTS.md`, `README`, contributing docs), task-runner and build files (`Makefile`, package manifests and their script entries, build-tool configs), and CI workflow files. Note both the full-suite command and how to run a single test file or test name.

Run the `$dd-dev-standards` skill before running the baseline below, so a new test setup and the tests themselves follow the project's tooling, and the standard where the project has made no choice.

Run the full suite once to record the baseline. If tests already fail, note which ones so new failures can be told apart from pre-existing ones. If no test setup exists, use `request_user_input` to choose how to proceed: offer setting up the test runner the standard names for the language first, marked "(Recommended)", and stopping to let the user set it up.

## Step 2: Plan the Behaviors

Read the code the change touches and its existing tests.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `implement` and `test` stages with the files the work will touch, tests included, and again before editing a file outside that set, so the team's rules for these stages shape the behaviors, the tests, and the code; they are the project's own choices, which no Daily-Dev default overrides.

Then draft, as text:

- **Interface** — the public functions, methods, or endpoints the change adds or modifies. Prefer a small interface over a deep implementation; see [references/interface-design.md](references/interface-design.md).
- **Behaviors** — an ordered list of observable behaviors to test, stated as capabilities ("rejects an expired token"), not implementation steps. Put the tracer bullet first: the simplest behavior that exercises the whole path from the public interface to the result. Prioritize critical paths and complex logic over exhaustive edge cases. Name the layer (unit, integration, or end-to-end) whose test proves each behavior: read [references/test-layers.md](references/test-layers.md), which holds how to pick the lowest layer that proves it and when an integration test needs a real dependency.
- **Boundaries** — any external systems (network, clock, randomness, third-party services) that tests will need to substitute; see [references/mocking.md](references/mocking.md). When an integration test needs a real dependency the project cannot yet run in tests, name the test setup the project would need here, so it is approved with the behaviors.

Then use `request_user_input` to get approval: **Approve** (Recommended) first, then **Adjust behaviors** and **Adjust interface**. Revise and ask again until approved. Skip the question if the user already approved a plan with these behaviors in this conversation.

## Step 3: Tracer Bullet

Take the first behavior through one full cycle:

1. **Red** — write one test for that behavior through the public interface. Run it and confirm it fails for the expected reason (missing behavior, not a typo, import error, or broken setup).
2. **Green** — write the minimal code that makes it pass. Run the test, then the full suite (or only the affected tests when the full suite is slow; see Step 4). A red or green run counts only when the test command's own exit status reached the result: run it as given or inside an `&&` chain, with no `|| true`, `;`, or trailing `exit` or `cd` after it and no pipe into another command (such as `tee`, `tail`, `head`, or `grep`) without `set -o pipefail`. To shorten the output, write it to a temporary file outside the repository, read that instead, and judge by the recorded exit code. The same holds for every run in Steps 4 to 6.

This proves the path from test to code works before more behaviors build on it. See [references/tests.md](references/tests.md) for what separates a good test from a brittle one.

## Step 4: Incremental Loop

Repeat the red-green cycle for each remaining behavior, one test at a time:

- Write only the next test; do not anticipate later ones.
- Write only enough code to pass the current test; add no speculative features.
- Run the full suite after each green so regressions surface at the cycle that caused them. When the full suite is slow, run the tests affected by the change instead; the full suite still runs before Step 5 and for the Step 6 report.
- If a new behavior emerges mid-loop, add it to the list rather than writing extra tests now.

Check each cycle against:

```
[ ] Test describes behavior, not implementation
[ ] Test uses the public interface only
[ ] Test would survive an internal refactor
[ ] Expected value comes from neither the code under test nor a mock
[ ] Code is minimal for this test
```

If a test fails for an unexpected reason and the cause is not obvious, run the `$dd-investigate` skill before changing more code. Make one change per hypothesis. When a fix fails, go back to diagnosis with the evidence that ruled the hypothesis out instead of trying a variant of it; after two failed fixes for the same failure, question the assumption both relied on, and after three, stop fixing and escalate as dd-investigate's Escalation section says.

## Step 5: Refactor on Green

Run the full suite and confirm every test passes before the first refactor, even if the loop ran only the affected tests. With every test passing, look for refactor candidates:

- Duplication — extract a function or module
- Long functions — split into private helpers, keeping tests on the public interface
- Shallow modules — combine or deepen so complexity sits behind a simpler interface
- Logic far from its data — move it to where the data lives
- Existing code the new code reveals as awkward

Make one refactor at a time and run the full suite after each. Refactor only while green: if a step turns the suite red, revert or fix it before the next step.

## Step 6: Report

Output, as text: the behaviors covered (one line each, with the test name), the files changed, the final full-suite result against the Step 1 baseline (run the full suite now if the last run covered only the affected tests), any behaviors deferred from the plan, any missing seam (what the trigger needs), what any substitute left unproven where an integration test called for a real dependency, and anything the development standard asked the final report to name.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never refactor while red. Get to green first.
- Change a test only when the intended behavior changed, never to make broken code pass.
- Mock only at system boundaries. Use real collaborators for code the project owns.
- Drive behavior through the real entry point. Add no production code path, flag, or parameter only so a test can reach behavior that entry point can already drive, because the hook ships, widens the interface, and lets the test pass on a path users never take. Passing in a substitute at a system boundary, as in [references/mocking.md](references/mocking.md), is not such a hook.
