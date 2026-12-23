---
name: dd-exploratory-test
description: "Execute multi-level exploratory testing of the app covering basic functionality, complex operations, adversarial testing, and cross-cutting scenarios. Deeper than $dd-smoke-test. Use when the user asks to \"exploratory test\", \"test thoroughly\", \"test all scenarios\", \"deep test\", \"test edge cases\", \"test everything\", \"break it\", or \"find bugs by testing\"."
---

# Exploratory Test

Execute multi-level exploratory testing that goes beyond smoke testing to actively find bugs through escalating test scenarios.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Step 1: Load or Create Test Plan

Check if `<artifacts>/test-plan.md` exists.

- **If it exists** — read the test plan and continue to Step 2. If the user specifies a narrower scope, filter the plan to relevant scenarios rather than executing all of them.
- **If it does not exist** — run the `$dd-create-test-plan` skill first, then continue.

When the plan's Context names a PR, check its author and the working tree again before running anything, because the checkout may have changed since the plan was written.

Read `url`, `author`, `headRefName`, `headRefOid`, and `isCrossRepository` with `gh pr view <number-or-url> --json url,author,headRefName,headRefOid,isCrossRepository`, and take `<host>`, `<owner>/<repo>`, and `<number>` from `url` (`https://<host>/<owner>/<repo>/pull/<number>`). Then read the author's association with `gh api --hostname <host> repos/<owner>/<repo>/pulls/<number> --jq '.author_association'` and the current user with `gh api --hostname <host> user --jq '.login'`. These are the checks `$dd-review-pr` applies:

- The author is untrusted when the PR is cross-repository or its `author_association` is other than `OWNER`, `MEMBER`, or `COLLABORATOR` (bot and app authors with `NONE` included), unless `author.login` is the current user. For an untrusted author, never check out, build, test, or run their code, because local commands run with the user's files and credentials: report that the PR cannot be tested here, say why in one line, and stop.
- The working tree holds the PR only when the local repository is the PR's (`gh repo view --json url --jq .url` is `https://<host>/<owner>/<repo>`) and all three hold: `git branch --show-current` equals `headRefName`, `isCrossRepository` is false, and `git merge-base --is-ancestor --end-of-options "<headRefOid>" HEAD` exits 0. A matching branch name alone proves nothing, because a fork or a stale local branch can share the name and hold other code. When any check fails, say in the report that the run tested the working tree, not the PR's code.

## Step 2: Determine Testing Approach

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `test` stage with the files the plan's scope covers, so the team's test rules shape the levels the run covers and the checks it requires; they are the project's own choices, which no Daily-Dev default overrides. When the plan lacks a check an active `must` rule requires, add it to the matching level as a scenario that cites the rule ID before running that level.

Use the approach specified in the test plan. If the plan does not specify one, determine it using the same logic as `$dd-create-test-plan` Step 3.

## Step 3: Execute Tests by Level

Work through each level sequentially. Complete all tests in a level before moving to the next.

### Execution Loop (Per Test)

Drive OAuth, email, payments, SMS, and other third-party APIs only through the project's local stand-ins (test keys, a mail catcher, fixtures, a sandbox mode): the ones the plan names, or that you find in the project, naming them in the report, never spending money, mailing or messaging real people, or writing to a hosted system, because testing must leave the outside world untouched. A step no stand-in covers is SKIP, marked "needs human verify". A step only a person can do, such as a third-party sign-in, an emailed code, or a permission prompt, pauses for the user with `request_user_input`. When `request_user_input` is unavailable (for example in a sub-agent or in Default mode without the feature flag), it is SKIP. Use one browser session (context or profile) per test user, so one user's cookies and storage never stand in for another's.

1. Set up the preconditions described in the test scenario
2. Enter the way the scenario says and perform the exact steps
3. Capture the result (screenshot, output, or state observation) and the destination: where it lands, and whether the right item is shown, focused, or scrolled into view with the right data
4. Follow each side effect to its end state by observing it, not by changing anything: the email or notification reached the right recipient with sensible content and its link leads to the right place, the job finished, the created record shows wherever it should. A side effect that only fired is not a pass
5. Compare against the expected outcome. An action that reports success, such as a toast, a 200, or a "sent", is not a pass by itself; the observable effect decides
6. Record **PASS**, **FAIL**, or **SKIP** with details (a FAIL stays FAIL until a retest of the same step passes; when the retest passes with the code unchanged, record PASS marked flaky, with both results), and any friction for the persona the scenario names (a confusing label, an extra step, missing feedback, an unexpected jump), even on a pass

### Level Progression

1. **Level 1: Basic Functionality** — If any Level 1 test fails, report early and use `request_user_input` to ask whether to continue. When `request_user_input` is unavailable (for example in a sub-agent or in Default mode without the feature flag), stop after Level 1 and report. Basic failures may indicate the feature is too broken for deeper testing.
2. **Level 2: Complex Operations** — Execute all tests regardless of individual failures.
3. **Level 3: Adversarial Testing** — Execute all tests. Failures here are expected and valuable.
4. **Level 4: Cross-Cutting Scenarios** — Execute all tests.

If a project-specific testing skill or MCP tool was identified in Step 2, use that. The paths below are fallbacks.

### Web App Path

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.devServer commands.devServerPort` from the repository root, using `commands.devServer` (default unset) and `commands.devServerPort` (default unset). A set `commands.devServer` is the command that starts the dev server, run as written, and a set `commands.devServerPort` is its port; work out any that is unset from the project as usual. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

To work out an unset command: Rails `bin/dev` (or `bundle exec bin/dev`) comes before a Procfile; a `Procfile.dev` wins over a `Procfile` and runs with `overmind start -f <file>`, else `foreman start -f <file>`, else ask; when it has several web processes, ask which one serves the app. Otherwise the first lockfile found names the package manager: `pnpm-lock.yaml` gives `pnpm dev`, `yarn.lock` `yarn dev`, `bun.lock` or `bun.lockb` `bun run dev`, and `package-lock.json` or none `npm run dev`. In a monorepo whose root has no framework signature, look for the app in subdirectories to depth 3, skipping `node_modules`, `.git`, `vendor`, `dist`, `build`, `coverage`, `.next`, `.nuxt`, `.svelte-kit`, `.turbo`, `tmp`, and `fixtures`, ask when several match, and run the command in the app's directory, because a root `npm run dev` in a pnpm or Turborepo monorepo starts several packages at once. Ask with `request_user_input`; when it is unavailable, report blocked.

Reuse or start the dev server by the rules of `$dd-smoke-test` Step 4's Web App Path: reuse one only when it serves this working tree's current code, resolve an unset port with `python3 <skill-dir>/scripts/resolve-port.py <app-dir>`, where `<app-dir>` is the directory the dev server runs from (it prints `{"port": <n>, "source": "..."}`, and when it exits 1, read the port from the dev server's startup output), and when another process holds the port, leave it running and report blocked, naming the process. Wait for the server to be ready, and take the URL from its output, because an HTTPS dev server changes the scheme. Use the `browser-use@openai-bundled` plugin to interact with the app.

When it is not available, stop and report blocked, naming the plugin to set up. Never install or improvise Playwright, Puppeteer, or another driver mid-test, because that adds dependencies and network installs to the user's project.

### UI/Native App Path

Launch the app. Use the `computer-use@openai-bundled` plugin to interact with the UI.

### CLI Path

Run commands directly.

## Step 4: Report

Present results organized by level:

```
Exploratory Test Results:

## Level 1: Basic Functionality (X/Y passed)
- [PASS] Test name: description
- [FAIL] Test name: description — [what went wrong]

## Level 2: Complex Operations (X/Y passed)
- [PASS] Test name: description
- [FAIL] Test name: description — [what went wrong]

## Level 3: Adversarial Testing (X/Y passed)
- [PASS] Test name: description
- [FAIL] Test name: description — [what went wrong]

## Level 4: Cross-Cutting Scenarios (X/Y passed)
- [PASS] Test name: description
- [FAIL] Test name: description — [what went wrong]

Overall: PASS | PARTIAL | UNVERIFIED | FAIL — X/Y passed, Z skipped across all levels
Stand-ins: [service → stand-in used]

## Friction
- [persona] Test name: what felt wrong — severity (minor / moderate / major)
```

List each skipped test as `[SKIP] Test name: description — [needs human verify, or the human-only step]` under its level. Overall is PASS when every test passed, FAIL when any failed, PARTIAL when none failed and some passed but some were skipped, and UNVERIFIED when none failed and none passed: a run that verified nothing is not a partial pass. Mark flaky tests in the results.

For each failure, include the relevant screenshot, output, or state observation. Omit the Friction section when no scenario recorded any.

When the test plan has an Existing Coverage section, add **Existing coverage** after the results, and **Recommended regression tests**. For each live finding about new or changed behavior that no automated test would catch breaking, whether it passed or failed, name where the test belongs in the existing suite, at the cheapest level that exercises the real behavior, and what it should assert. When an existing test asserted a behavior that failed live, name what hid the failure: the test double where coverage stopped, or how the test's setup differs from the live run. Write these as text only.

Update `<artifacts>/test-plan.md` by checking off passed tests and annotating each result; a FAIL or SKIP stays unchecked.

## Rules

- Always clean up: close browser sessions, stop dev servers started by this skill, and delete the data it seeded.
- Never modify application code. This skill is read-only verification. Report failures without attempting to fix them.
- If the dev server fails to start, report the error and stop.
- Poll the app's shell sessions for errors or warnings in their logs while running tests, so backend failures surface alongside test observations.
- To diagnose failures, run the `$dd-investigate` skill on the test report.
