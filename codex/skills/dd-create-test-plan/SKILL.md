---
name: dd-create-test-plan
description: "Analyze what changed and generate a structured test plan at .daily-dev/test-plan.md that traces user journeys through their side effects across four escalating levels: basic functionality, complex operations, adversarial testing, and cross-cutting scenarios. Use when the user asks to \"create a test plan\", \"plan tests\", \"what should I test\", \"generate test scenarios\", \"test plan for this PR\", or \"what are the test cases\"."
---

# Create Test Plan

Analyze what changed and generate a comprehensive test plan covering four escalating levels of testing depth.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Step 1: Determine Scope

Resolve scope using the first match:

1. **User-specified** — the user says what to test. Use that.
2. **PR** — a PR URL or number is provided. Fetch the PR details (title, description, changed files, comments) and read the changed code. Name the PR's URL in the plan's Context. A test run executes whatever is checked out, so first confirm that the working tree holds the PR's code and that its author may have their code run here.

   Read `url`, `author`, `headRefName`, `headRefOid`, and `isCrossRepository` with `gh pr view <number-or-url> --json url,author,headRefName,headRefOid,isCrossRepository`, and take `<host>`, `<owner>/<repo>`, and `<number>` from `url` (`https://<host>/<owner>/<repo>/pull/<number>`). Then read the author's association with `gh api --hostname <host> repos/<owner>/<repo>/pulls/<number> --jq '.author_association'` and the current user with `gh api --hostname <host> user --jq '.login'`. These are the checks `$dd-review-pr` applies:

   - The author is untrusted when the PR is cross-repository or its `author_association` is other than `OWNER`, `MEMBER`, or `COLLABORATOR` (bot and app authors with `NONE` included), unless `author.login` is the current user. For an untrusted author, never check out, build, test, or run their code, because local commands run with the user's files and credentials: read the PR's code only from its diff (`gh pr diff <number> -R <host>/<owner>/<repo>`) and from files read at `<headRefOid>` with `gh api --hostname <host> -H 'Accept: application/vnd.github.raw' 'repos/<owner>/<repo>/contents/<path>?ref=<headRefOid>'`, and say in the plan's Context that the PR's code must not be run here.
   - The working tree holds the PR only when the local repository is the PR's (`gh repo view --json url --jq .url` is `https://<host>/<owner>/<repo>`) and all three hold: `git branch --show-current` equals `headRefName`, `isCrossRepository` is false, and `git merge-base --is-ancestor --end-of-options "<headRefOid>" HEAD` exits 0. A matching branch name alone proves nothing, because a fork or a stale local branch can share the name and hold other code. When any check fails, read the PR's code from its diff and from files at `<headRefOid>` the same way, not from the working tree, and say in the plan's Context that the working tree does not hold the PR, so a run from it does not test the PR's code.
3. **Conversation context** — prior conversation contains recent work (a feature, fix, or refactor). Extract what changed, where it lives, and expected behavior.
4. **App-level discovery** — fresh context with no prior work. Examine the project (entry points, routes, commands, README) to identify the app's core user-facing flows.

## Step 2: Analyze the Change

After identifying scope, read the actual code in depth to understand:

- What was added, modified, or removed
- Expected behavior (from PR descriptions, comments, commit messages, or specs)
- Assumptions the implementation makes
- Error paths and edge cases
- Other features or components that could be affected

Map each changed file to the pages or commands that exercise it, and expand each into the user journeys that pass through it:

| Changed file | Pages or commands to test |
|---|---|
| A page, view, or route handler | The pages or routes it serves (list, detail, create, edit) |
| A shared component | Every page that renders it |
| A layout or global stylesheet | All key pages, at least the entry page |
| A helper or util | The pages or commands that call it |
| Client-side behavior (a script or controller) | The pages where it is wired |
| A CLI command, flag, or its parser | That command, and the commands sharing the parser |

Include the neighbouring journeys a change could plausibly break even though no changed file belongs to them, such as a journey that reads the data a changed one writes.

Note which journeys reach OAuth, email, payments, SMS, or another third-party API, and the local stand-in the project has for each (test keys, a mail catcher, fixtures, a sandbox mode). A test run drives these services only through stand-ins, never spending money, mailing or messaging real people, or writing to a hosted system.

Take personas in this order: the Users section of `STRATEGY.md` at the repository root, then the project's persona documents, then one primary persona inferred from the product and the diff, which the plan marks as inferred. The experience checks in Step 4 use them.

Then read the existing coverage: find the tests that import the changed files or exercise the affected flows. A behavior counts as covered only when you can name a test's input and the outcome it asserts. A test double that replaces something the behavior really calls marks where coverage stops, so the real call past it is still open; it is usually a mock of the network, a backend, the database, auth, or a third-party service, and seeded test data is not one. Stop once every behavior in scope is either named as covered or marked open.

## Step 3: Determine Testing Approach

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `test` stage with the changed files in scope, so the team's test rules shape which levels the plan covers and which checks it requires; they are the project's own choices, which no Daily-Dev default overrides. Write each check an active `must` rule requires into the plan as a scenario that cites the rule ID, and do not mark a level N/A while such a rule requires a check at it.

Always check for project-specific testing skills or MCP tools first. Use the fallbacks below when nothing project-specific is available:

- **Web app** → `$agent-browser` skill if available, otherwise Codex browser automation
- **UI/native app** → `computer-use` MCP
- **CLI tool** → direct terminal execution
- **Library with no entry point** → report that interactive testing is not applicable and stop

## Step 4: Generate the Test Plan

Read the dev-server setting first: run `.daily-dev/bin/dd-config get commands.devServer` from the repository root, using `commands.devServer` (default unset). When `commands.devServer` is set, the plan's dev server line names it. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

For each level, generate specific, actionable test scenarios tailored to the actual change. Each scenario needs exact steps and an expected outcome. Aim scenarios at the behaviors existing coverage leaves open; add one for a covered behavior only when there is reason to doubt its test.

Write each scenario as a journey through five parts:

- **Entry** — how the user arrives (a link, a redirect, a notification, a deep link, a command line)
- **Action** — what they do
- **Result** — what should happen
- **Destination** — where they land, and whether the right item is shown, focused, or scrolled into view with the right data
- **Aftermath** — where each side effect ends up: an email or notification reaches the right recipient with sensible content and its link leads to the right place, a job finishes, a created record shows correctly wherever it should. That a side effect fired is not the expected outcome

Mark a step no stand-in covers "needs human verify": the run never drives it and records SKIP, leaving it for a person to check, including when it runs unattended. Mark a step only a person can do (a third-party sign-in, an emailed code, a permission prompt) "human step": the run pauses for the user there, and records SKIP when no user is present. Name each test user a scenario needs, since the run gives each one its own browser session, and the data it seeds, so the run can delete it afterwards.

### Level 1: Basic Functionality

Does the feature work at all? Verify the happy path and the most obvious behavior.

- Core feature works as described
- Expected output/UI matches the spec or PR description
- No regressions in directly related functionality
- Experience checks: walk each journey as each persona and say what to watch for: copy that does not match how that persona thinks, an extra step, missing feedback, a slow-feeling step. The run records such friction even when the scenario passes

### Level 2: Complex Operations

Combine multiple actions in sequence. Verify state consistency across operations.

- Chain related operations (e.g., create, edit, rename, delete)
- Exercise different combinations of feature parameters
- Verify intermediate states are correct, not just the final result

### Level 3: Adversarial Testing

Actively try to break the feature. Explore boundary conditions and unexpected inputs.

- Invalid, empty, or extreme inputs
- Empty states: no data yet shows a sensible empty view, not a blank or broken one
- Boundaries: zero, maximum values, very long text, special characters, unicode
- Re-entry: double submit, the back button after submitting, a refresh mid-flow, a stale tab acting on data that changed elsewhere
- Rapid repeated actions
- Interrupting operations midway (cancel, disconnect, close)
- Resource limits (very large files, deep structures, long names)
- Permission and access edge cases
- Security probes, when the change touches who may call or see something, or what a client may send: read [references/security-probes.md](references/security-probes.md), which decides per probe whether it applies and holds its steps and the expected outcome to write

### Level 4: Cross-Cutting Scenarios

Explore state interactions across system boundaries. These surface the hardest bugs.

- Concurrent modifications from different sources
- State transitions (online to offline to online, foreground to background)
- Interactions with other features that share state
- Neighbouring journeys from Step 2 that the change could break: re-test them end to end
- Race conditions between asynchronous operations

### When a Level Does Not Apply

If a level has no meaningful scenarios, because the change is too small (e.g., a typo fix has no cross-cutting scenarios) or because existing coverage closes every behavior at that level, note "N/A for this change" with a brief explanation, citing the covering tests in the second case.

## Step 5: Present and Write

Output the plan as text. Then use `request_user_input` to ask for approval before writing.

Create the `<artifacts>/` directory if it does not exist. Write the plan to `<artifacts>/test-plan.md` using this format:

```markdown
# Test Plan: <Feature/Change Name>

## Context

<Brief description of what changed and why>

## Existing Coverage

- <Behavior> — covered by `<test>` (<input> → <asserted outcome>)
- <Behavior> — open past the mock of <dependency>

## Pages and Commands

| Changed file | Pages or commands to test |
|---|---|
| `<file>` | <pages, routes, or commands> |

Neighbouring journeys: <journeys the change could break, and why>
Personas: <personas and their source, or "<persona> (inferred)">

## Approach

<Testing approach: agent-browser / Codex browser automation / computer-use / terminal>
<Dev server command if applicable>
Stand-ins: <service → stand-in, or "needs human verify">
Test users and seeded data: <users, and data to delete after the run>
Status: each scenario is recorded PASS, FAIL, or SKIP; the run overall is PASS, PARTIAL, UNVERIFIED (nothing passed or failed), or FAIL

## Level 1: Basic Functionality

- [ ] **<Test name>** (<persona>) — Entry: <how the user arrives> → <steps to perform> → Expected: <result>; lands on <destination>; aftermath: <where each side effect ends up>

## Level 2: Complex Operations

- [ ] **<Test name>** — Entry: <how the user arrives> → <steps to perform> → Expected: <result>; lands on <destination>; aftermath: <where each side effect ends up>

## Level 3: Adversarial Testing

- [ ] **<Test name>** — Entry: <how the user arrives> → <steps to perform> → Expected: <result>; lands on <destination>; aftermath: <where each side effect ends up>

## Level 4: Cross-Cutting Scenarios

- [ ] **<Test name>** — Entry: <how the user arrives> → <steps to perform> → Expected: <result>; lands on <destination>; aftermath: <where each side effect ends up>
```

Append `[needs human verify]` or `[human step]` to a scenario that has one. Drop the destination or aftermath part of a scenario that has none, such as a command with no side effects.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Generate at least 2 scenarios per level that is not N/A, more for complex changes.
- Each scenario must have concrete steps and an expected outcome specific to the change.
- Tailor all scenarios to the actual change. Generic test advice is not useful.
