---
name: dd-smoke-test
description: "Launch the app and hands-on verify that it works by interacting with it. Falls back to an existing integration test suite when there is no interactive surface in scope. Use when the user asks to \"smoke test\", \"test it manually\", \"verify it works\", \"try it out\", \"run a smoke test\", \"check it in the browser\", or \"does it actually work\". Not a unit test runner."
---

# Smoke Test

Launch the app and hands-on verify that it works by interacting with it. Every smoke test is a concrete interaction with the running app: navigating a screen, clicking a control, filling a form, running a CLI command, and observing the result.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Step 1: Determine Scope

Resolve scope using the first match:

1. **User-specified** — the user says what to test. Use that.
2. **PR** — a PR URL or number is provided. Fetch the PR details (title, description, changed files, comments) and read the changed code. A smoke test runs whatever is checked out, so before testing, confirm that the working tree holds the PR's code and that its author may have their code run here.

   Read `url`, `author`, `headRefName`, `headRefOid`, and `isCrossRepository` with `gh pr view <number-or-url> --json url,author,headRefName,headRefOid,isCrossRepository`, and take `<host>`, `<owner>/<repo>`, and `<number>` from `url` (`https://<host>/<owner>/<repo>/pull/<number>`). Then read the author's association with `gh api --hostname <host> repos/<owner>/<repo>/pulls/<number> --jq '.author_association'` and the current user with `gh api --hostname <host> user --jq '.login'`. These are the checks `/dd-review-pr` applies:

   - The author is untrusted when the PR is cross-repository or its `author_association` is other than `OWNER`, `MEMBER`, or `COLLABORATOR` (bot and app authors with `NONE` included), unless `author.login` is the current user. For an untrusted author, never check out, build, test, or run their code, because local commands run with the user's files and credentials: report that the PR cannot be smoke tested here, say why in one line, and stop testing; then use the TaskList tool and proceed to any remaining task.
   - The working tree holds the PR only when the local repository is the PR's (`gh repo view --json url --jq .url` is `https://<host>/<owner>/<repo>`) and all three hold: `git branch --show-current` equals `headRefName`, `isCrossRepository` is false, and `git merge-base --is-ancestor --end-of-options "<headRefOid>" HEAD` exits 0. A matching branch name alone proves nothing, because a fork or a stale local branch can share the name and hold other code. When any check fails, say in the report that the run tested the working tree, not the PR's code.
3. **Conversation context** — prior conversation contains recent work (a feature, fix, or refactor). Extract what changed, where it lives, and expected behavior.
4. **App-level discovery** — fresh context with no prior work. Examine the project (entry points, routes, commands, README) to identify the app's core user-facing flows. Design tests that verify the app launches and its primary functionality works end-to-end.

## Step 2: Determine Testing Approach

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `test` stage with the files in scope, so the team's test rules shape the approach, the interactions Step 3 plans, and the checks they require; they are the project's own choices, which no Daily-Dev default overrides. A check an active `must` rule requires gets its own interaction in the plan, citing the rule ID.

Always check for project-specific testing skills or MCP tools first. Use the fallbacks below when nothing project-specific is available:

- **Web app** → `/agent-browser` skill if available, otherwise `claude-in-chrome` MCP
  When neither is available, skip to Step 5 and report BLOCKED, naming the driver to set up. Never install or improvise Playwright, Puppeteer, or another driver mid-test, because that adds dependencies and network installs to the user's project. For a change to what the user sees, still review the layout code for overflow and responsive breakage, and say that the browser did not check it.
- **UI/native app** → `computer-use` MCP
- **CLI tool** → direct terminal execution
- **Library with no entry point** → report that smoke testing is not applicable and stop

## Step 3: Plan Smoke Tests

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.devServer commands.devServerPort` from the repository root, using `commands.devServer` (default unset) and `commands.devServerPort` (default unset). A set `commands.devServer` is the command that starts the dev server, run as written, and a set `commands.devServerPort` is its port; the plan below and Step 4 use them, and work out any that is unset from the project. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

To work out an unset command: Rails `bin/dev` (or `bundle exec bin/dev`) comes before a Procfile; a `Procfile.dev` wins over a `Procfile` and runs with `overmind start -f <file>`, else `foreman start -f <file>`, else ask; when it has several web processes, ask which one serves the app. Otherwise the first lockfile found names the package manager: `pnpm-lock.yaml` gives `pnpm dev`, `yarn.lock` `yarn dev`, `bun.lock` or `bun.lockb` `bun run dev`, and `package-lock.json` or none `npm run dev`. In a monorepo whose root has no framework signature, look for the app in subdirectories to depth 3, skipping `node_modules`, `.git`, `vendor`, `dist`, `build`, `coverage`, `.next`, `.nuxt`, `.svelte-kit`, `.turbo`, `tmp`, and `fixtures`, ask when several match, and run the command in the app's directory, because a root `npm run dev` in a pnpm or Turborepo monorepo starts several packages at once. Ask with `AskUserQuestion`; when there is no user to ask, report blocked.

Before drafting tests, check whether there is something to exercise:

- **No user-visible change in the resolved scope** — look for an existing integration test target that covers the change and is not part of the default test suite (so it hasn't already run in this session). If one exists, run it via the Integration Test Path in Step 4. If nothing exists, report that there is no interactive surface to verify and no separate integration suite to fall back on, then stop.
- **No scoped flow can run at all**, because required infrastructure cannot be stood up in this session (backend service, auth provider, seed data, external dependency) — report blocked, naming what is missing, then stop. When only some steps lack infrastructure or a stand-in, plan the rest and record those steps SKIP.

Otherwise, read the existing coverage first: find the tests that import the changed files or exercise the scoped flows. A behavior counts as covered only when you can name a test's input and the outcome it asserts. A test double that replaces something the behavior really calls marks where coverage stops, so the real call past it is still open; it is usually a mock of the network, a backend, the database, auth, or a third-party service, and seeded test data is not one. Stop once every behavior in scope is either named as covered or marked open.

Then design targeted smoke tests. Give each scoped flow one end-to-end interaction, and add further interactions only for behaviors nothing covers. Add one for a covered behavior only when there is reason to doubt its test. Each test should:

1. Exercise a specific flow from the determined scope
2. Verify the happy path works end-to-end, or the open behavior it targets
3. Check one obvious edge case if applicable

Drive OAuth, email, payments, SMS, and other third-party APIs only through the project's local stand-ins (test keys, a mail catcher, fixtures, a sandbox mode), never spending money, mailing or messaging real people, or writing to a hosted system, because a smoke test must leave the outside world untouched. Mark a step no stand-in covers "needs human verify" instead of running it. A step only a person can do, such as a third-party sign-in, an emailed code, or a permission prompt, pauses for the user with `AskUserQuestion`; when there is no user to ask, as in a subagent, it is SKIP.

Output the plan as text:

```
Existing coverage: [behaviors already covered, each with its test, and where mocks stop coverage]

Smoke Test Plan:
1. [Interaction with the running app] — what the interaction verifies
2. [Interaction with the running app] — what the interaction verifies
3. [Interaction with the running app] — what the interaction verifies

Stand-ins: [service → stand-in, or "needs human verify"; human-only steps]
Approach: [agent-browser / claude-in-chrome / computer-use / terminal]
Dev server command: [command]
```

## Step 4: Execute

If a project-specific testing skill or MCP tool was identified in Step 2, use that. The paths below are fallbacks.

Each test's status comes from evidence: PASS, FAIL, or SKIP (needs human verify, or a human-only step with no user to ask). An action that reports success, such as a toast, a 200, or a "sent", is not a pass by itself: check its observable effect, such as the record that now shows, the message in the mail catcher, or the changed file. A FAIL stays FAIL until a retest of the same step passes; when the retest passes with the code unchanged, record PASS marked flaky, with both results, because the failure may come back. Use one browser session (context or profile) per test user, so one user's cookies and storage never stand in for another's.

### Web App Path

Start the dev server unless one is already running that serves this working tree's current code: it runs from this checkout's directory and reloads on change, or it started after the change. Use the dev-server settings from Step 3. For an unset port, run `python3 <skill-dir>/scripts/resolve-port.py <app-dir>`, where `<app-dir>` is the directory the dev server runs from. It prints `{"port": <n>, "source": "<where it found it>"}` from the first of these that names one: a numeric port literal in a framework config file, where a `server` or `devServer` block wins and an `hmr`, `preview`, or `proxy` block never counts (a value built from a variable is skipped, apart from the literal fallback in `process.env.PORT || 3000`); the web line of a Procfile, the app service of a compose file, or the dev script in `package.json`; `PORT=` in `.env.local`, `.env.development`, or `.env`; the detected framework's default. When it exits 1, read the port from the dev server's startup output. Never grep instruction files such as `CLAUDE.md` or a README for a port: they mention ports in examples and troubleshooting that are not the dev server's. When another process holds the port, or the server would move to another port on its own, leave that process running and report blocked in Step 5, naming the process, or the port when its owner is not visible. Wait for the server to be ready, and take the URL from its output, because an HTTPS dev server changes the scheme; a server that moved off the expected port because it was taken is the blocked case above. If `/agent-browser` is available, run the `/agent-browser` skill. Otherwise, use `claude-in-chrome` MCP to interact with the app.

Core verification loop per test:

1. Navigate to the relevant page/route
2. Snapshot and verify expected UI elements exist
3. Interact (fill forms, click buttons, navigate)
4. Re-snapshot and verify the expected outcome
5. Read the browser console's errors and uncaught exceptions since the navigation. An uncaught exception that the app's own code throws during the tested flow is evidence that the flow broke even when the page looks right, so the test is FAIL. Report the others without failing: an exception from a third-party script or a browser extension (its stack names a file the app does not serve), one that was already there before the flow began, and other console errors. When the browser tool cannot read the console, say so in the report.
6. Record PASS, FAIL, or SKIP

When the change in scope alters what the user sees, run its tests at a desktop width and a mobile width, such as 1280 and 375 CSS pixels. With `/agent-browser`, set the width with `agent-browser set viewport <width> <height>`. With `claude-in-chrome`, `resize_window` sizes the window, not the page, so read `window.innerWidth` with `javascript_tool` to confirm the width the page got (agent-browser 0.45.1 docs and the Claude Code 2.1.325 tool schema, checked 2026-12-20). When the driver cannot reach a width, review the layout code for overflow and responsive breakage at that width instead, and say that the browser did not check it. When the UI was built from a design file, also compare the page with the design at each design frame's width: layout and alignment, spacing, typography, color, borders and shadows, icon size and position, sizing constraints, and the interactive states the design shows. For each difference, report the element, the implemented value against the design's, a severity (`critical` for broken layout or unreadable text, `moderate` for clearly visible, `minor` for a few pixels or a near shade), and the fix in the project's existing tokens; report a difference that might be a deliberate token approximation as a question. A comparison made from one side only is not a result.

Close the browser session and stop the dev server if this skill started it.

### UI/Native App Path

Launch the app. Use `computer-use` MCP to interact with the UI.

Core verification loop per test:

1. Capture the UI state
2. Interact with the relevant controls
3. Re-capture and verify the expected outcome
4. Record PASS, FAIL, or SKIP

### Screenshots

On the web and UI/native paths, when a test passes on a view whose look the change in scope alters, save one screenshot of that view to `.daily-dev/screenshots/<branch>/<run>/after-<NN>-<view>.png`, where `<branch>` is the current branch name with `/` replaced by `-` and `<run>` is this run's start time in UTC as `YYYYMMDD-HHMMSSZ`.

Save `before-<NN>-<view>.png` shots of the same views in the same folder only when the user asks for before-and-after screenshots. Check out the commit where this branch left the branch it will merge into (the merge base with the PR base, or with the default branch) as a detached temporary worktree outside this checkout, start its dev server on a port no other process holds, and repeat the same steps on it. Then stop that server and remove the worktree.

Look at each screenshot, before and after, before keeping it, and delete it if it shows personal data, credentials, tokens, or internal URLs that should not leave this machine.

### CLI Path

Run commands directly.

Core verification loop per test:

1. Run the command with expected inputs
2. Check stdout/stderr for expected output
3. Verify side effects (files created, data changed)
4. Record PASS, FAIL, or SKIP

### Integration Test Path

Fallback when Step 3 routed here because nothing was interactive. Run the discovered target. Use the Monitor tool to tail output for long-running suites so failures surface as they happen.

Core verification loop per run:

1. Run the command
2. Capture exit code and the relevant summary output
3. Record PASS, FAIL, or SKIP (a test the suite itself skipped) per named test when the output exposes them, otherwise overall

Do not invent a target if none was found in Step 3 — that gate already stopped.

## Step 5: Report

Present a summary:

```
Smoke Test Results:
- [PASS] Test 1: description
- [FAIL] Test 2: description — [what went wrong]
- [SKIP] Test 3: description — [needs human verify, or the human-only step]

Overall: PASS | PARTIAL | UNVERIFIED | FAIL — X/Y passed, Z skipped
Console errors: [web runs only: each error with its test and page, "none", or "console not readable"]
Widths: [web runs with a visible change: each width, checked in the browser or reviewed in code only]
Design differences: [when built from a design: element, implemented vs design value, severity, fix]
```

Overall is PASS when every test passed, FAIL when any failed, PARTIAL when none failed and some passed but some were skipped, and UNVERIFIED when none failed and none passed: a run that verified nothing is not a partial pass. Mark flaky tests in the results.

When the run was blocked (no browser driver, Step 3's gate, or a port held by another process), report that instead:

```
Smoke Test Results: BLOCKED — [what is missing, or the port and the process holding it]
Not run: [the planned or scoped flows]
```

If any test failed, include the relevant snapshot, screenshot, or output showing the failure. List the screenshots saved under `.daily-dev/screenshots/`, and the ones deleted for what they showed.

When Step 3 read existing coverage, add **Existing coverage** after the results, and **Recommended regression tests**. For each live finding about new or changed behavior that no automated test would catch breaking, whether it passed or failed, name where the test belongs in the existing suite, at the cheapest level that exercises the real behavior, and what it should assert. When an existing test asserted a behavior that failed live, name what hid the failure: the test double where coverage stopped, or how the test's setup differs from the live run. Write these as text only.

Then use the TaskList tool and proceed to any remaining task.

## Rules

- Always clean up: close browser sessions, stop dev servers started by this skill, remove any worktree it created, and delete the data it seeded.
- Never modify code. This skill is read-only verification. If a test fails, report the failure — do not attempt to fix it.
- If the dev server fails to start, report the error and stop.
- Keep tests focused on the determined scope.
- Use the Monitor tool to tail app logs for errors or warnings while verifying, so backend failures surface alongside UI checks.
- After the last UI interaction, perform one additional log read or status check before reporting. Pending `Monitor` events that arrive after the agent emits final text are dropped, so the extra action gives them time to land. Matters most when this skill runs inside a subagent.
- To diagnose failures, run the `/dd-investigate` skill on the smoke test report.
