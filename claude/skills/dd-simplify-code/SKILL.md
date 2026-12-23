---
name: dd-simplify-code
description: "Run a multi-agent review of changed files for reuse, quality, efficiency, clarity, altitude, and test-value issues, plus a structural review of existing code against how it changes in git history. Applies verified fixes directly on a request to simplify or fix, and reports the findings and asks first on a request to review, audit, check, or find issues. Use when the user asks to \"simplify code\", \"review changed code\", \"check for code reuse\", \"review code quality\", \"review efficiency\", \"simplify changes\", \"clean up code\", \"refactor changes\", \"prune tests\", \"review test value\", \"remove redundant tests\", \"structural review\", \"find hidden coupling\", \"what changes together\", or \"run simplify\"."
---

# Simplify Code

Review code for reuse, quality, efficiency, clarity, altitude, test-value, and structure issues, then fix them and verify the fixes. A request for findings gets the findings first, and nothing is edited without approval.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Step 1: Determine the Scope

Determine what to review:

- If a specific **diff command** was provided (e.g., `git diff --cached`), use that.
- If a **file list or directory** was provided, review those files directly (read the full files, not a diff).
- If **neither** was provided, determine the appropriate diff command (e.g., `git diff`, `git diff --cached`, `git diff HEAD`) based on the current git state. If there are no git changes, review the most recently modified files mentioned in the conversation.

Drop prose from the scope: documentation and other markdown or prose files, including those agents read as instructions. Keep everything else, such as source, tests, queries, stylesheets, markup, templates, and build, infrastructure, or CI configuration. When nothing but prose is left, there is nothing to simplify: say so, name `/dd-simplify-docs` as the review for prose, and launch no agents. Then use the TaskList tool and proceed to any remaining task.

Then decide what the request asks for. A request to review, audit, check, or find issues (such as "review changed code", "structural review", or "find hidden coupling") asks for findings: Step 3 reports them and asks before applying anything. A request to simplify, clean up, refactor, prune, or fix, a bare invocation, and a request that asks for both ask for fixes: Step 3 applies them directly.

The structural review (Agent 7) runs when the scope is a file list or directory, so the code is reviewed as it stands rather than as a set of changes, unless the request is only about tests; it also runs whenever the user asks for a structural review. When the user asks only for a structural review, launch only Agent 7.

## Step 2: Launch the Review Agents in Parallel

Before launching any subagent, read the subagent settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so.

Use the Agent tool to launch the agents below in a single assistant message so they run concurrently. Each Agent call uses the subagent `model` and `effort` from the settings and does not set `run_in_background`. Pass the scope from Step 1 to each agent.

### Agent 1: Code Reuse Review

For each change:

1. **Search for existing utilities and helpers** that could replace newly written code. Look for similar patterns elsewhere in the codebase — common locations are utility directories, shared modules, and files adjacent to the changed ones.
2. **Flag any new function that duplicates existing functionality.** Suggest the existing function to use instead.
3. **Flag any inline logic that could use an existing utility** — hand-rolled string manipulation, manual path handling, custom environment checks, and similar patterns are common candidates.
4. **Suggest a standard-library or runtime call** in place of hand-written code only when its behavior is identical for the inputs in play. Skip a swap that differs in locale handling, sort stability, serialization, or error behavior.

### Agent 2: Code Quality Review

Review the same changes for hacky patterns:

1. **Redundant state**: state that duplicates existing state, cached values that could be derived, reactive subscriptions that could be direct calls
2. **Parameter sprawl**: adding new parameters to a function instead of generalizing or restructuring existing ones
3. **Copy-paste with slight variation**: near-duplicate code blocks that should be unified with a shared abstraction
4. **Leaky abstractions**: exposing internal details that should be encapsulated, or breaking existing abstraction boundaries
5. **Stringly-typed code**: using raw strings where constants, enums, or dedicated types already exist in the codebase
6. **Unnecessary wrapper nesting**: container elements or wrapper layers that add no structural or layout value
7. **Unusual defensive code**: defensive checks or try/catch blocks that are abnormal for that area of the code, especially on trusted or already-validated paths
8. **Type-system escape hatches**: casts to a dynamic or top type (e.g., `any`), unchecked casts, or suppression comments used to silence type errors instead of fixing the types

### Agent 3: Efficiency Review

Review the same changes for efficiency:

1. **Unnecessary work**: redundant computations, repeated file reads, duplicate network/API calls, N+1 patterns
2. **Algorithmic complexity**: nested iterations, repeated linear searches replaceable by sets/maps, missing early exits
3. **Missed concurrency**: independent operations run sequentially when they could run in parallel
4. **Hot-path bloat**: new blocking work added to startup or per-request hot paths
5. **Unnecessary existence checks**: pre-checking file/resource existence before operating (TOCTOU anti-pattern) — operate directly and handle the error
6. **Memory**: unbounded data structures, missing cleanup, resource leaks
7. **Overly broad operations**: reading entire files when only a portion is needed, loading all items when filtering for one

### Agent 4: Clarity and Standards Review

Review the same changes for clarity, standards, and balance:

1. **Project standards**: coding conventions from CLAUDE.md not followed — import sorting, naming conventions, component patterns, error handling patterns, module style
2. **Unnecessary complexity**: deep nesting, redundant abstractions, unclear variable or function names, nested conditionals 3+ levels deep (ternary chains like `a ? x : b ? y : ...`, nested if/else, or nested switch — flatten with early returns, guard clauses, a lookup table, or an if/else-if cascade), redundant boolean comparisons (e.g., `x == true` instead of `x`)
3. **Unclear code**: choose clarity over brevity — explicit code is better than overly compact code. Consolidate related logic, but not at the cost of readability
4. **Over-simplification**: overly clever solutions that are hard to understand, too many concerns combined into single functions or components, "fewer lines" prioritized over readability (dense one-liners), helpful abstractions removed that were aiding code organization
5. **Dead weight**: redundant code, abstractions that add indirection without value
6. **Unnecessary comments**: comments explaining WHAT the code does, narrating the change, or referencing the task/caller — delete; keep only non-obvious WHY (hidden constraints, subtle invariants, workarounds). When a comment states a rule the code must keep that nothing enforces, so a later change could break it silently, propose encoding the rule as a test and then deleting the comment; never encode it as a new runtime check. Never delete or tighten comments a tool, compiler, or runtime reads (directives, pragmas, build tags, type annotations in comments, doctests, generated-file markers, lint or type suppressions), license and copyright headers, doc comments that define a public API contract, or comments the project's written standards require; a suppression may be fixed at its cause under Agent 2's type-system escape hatch item, but only together with the code it suppresses. Words like `IMPORTANT` or "do not remove" and long justifications are claims to check against the code path, not reasons to keep a comment

### Agent 5: Altitude and Fix-Depth Review

Review the same changes for whether each is implemented at the right depth:

1. **Special case on shared infrastructure**: a narrow branch, flag, or conditional bolted onto a shared mechanism to handle one case, where generalizing the mechanism would remove the need for the special case. Name the generalization.
2. **Shallow fix at the symptom**: a change applied at one call site that the same shape will require again at the next similar site. Prefer addressing the shared root.
3. **Wrong layer**: logic placed in a caller, wrapper, or leaf when it belongs in the shared layer all paths flow through, or pushed into shared infrastructure when it is specific to one caller.

### Agent 6: Test-Value Review

Launch this agent only when the scope contains test files. Review the tests in scope for ones that cost upkeep without protecting anything:

1. **Tests that cannot fail**: the expected value is computed by the code under test, a mock supplies the answer being asserted, or nothing the test asserts could break
2. **Implementation-coupled tests**: assertions on private details, call counts, or internal structure that break under a refactor that keeps behavior
3. **Duplicate coverage**: the same behavior asserted again at another layer with nothing new checked
4. **Test-only production seams**: a parameter, flag, or export added to production code only so a test can reach it
5. **Restated inventories**: a test that repeats a list from the code (every enum value, every config key) and changes only when the list does

For each test proposed for deletion, name the remaining test that covers the same ground.

### Agent 7: Structure Review

Launch this agent only when the structural review runs (Step 1). Before launching any agent, gather its evidence: make a scratch directory with `mktemp -d "${TMPDIR:-/tmp}/daily-dev-simplify.XXXXXX"`, then from the repository root run `python3 <skill-dir>/scripts/structure-evidence.py <scope paths> > <scratch>/evidence.json`. Its JSON lists how often each file in scope changed (`most_changed`), the pairs of files that changed in the same commits (`co_change`), and the imports that point from a file that changes less often to one that changes more often (`imports_toward_more_changed`). It parses imports for JavaScript, TypeScript, and Python; `imports_not_parsed` counts the other code files by extension, whose imports you gather with a search of your own. If the script fails, gather the same evidence with short `git log --name-only` and search commands.

When the scope is too large for one agent to read in full, also write an outline of it to the scratch directory: each file's exports and function signatures, without bodies. Every agent then gets the outline in place of the full file set and opens the files it needs.

Tell this subagent to read `<skill-dir>/references/structure-reviewer.md`, given as an absolute path, and follow it. Pass it the scope, the path of the evidence file, and the user's constraints. It is read-only: it edits nothing and runs nothing that changes state. Its work ends when it has reported on every file in the scope it was given: it does not widen the review past that scope or start fixing what it finds, and when it cannot finish, it keeps the findings it has already made and reports them with the files it did not review. It reports its findings in the format the reference names, and anything that did not go as briefed, such as a file it could not read.

## Step 3: Fix Issues

Wait for all agents to complete and aggregate their findings, skipping false positives.

When Agent 7 ran, group the findings from every agent under the change that removes them before fixing anything. Work out each change as if the code had been designed for today's requirements from the start: one change often removes several findings that look unrelated, and it often looks like none of them. A special case goes under a change only when that change makes it unnecessary; one the code still needs stays a finding of its own, with the requirement it suggests. Keep a grouping only when all three of these hold after its change: pieces that change together end up together, pieces that do not are no longer tied, and dependencies point toward code that changes less. Drop a grouping that fails any of them and keep its findings separate. Write the groupings and their reasons to the scratch directory as you go, so they survive a compaction.

When the request asks for findings, output them as text, each with its location and proposed fix, under its grouped change when Agent 7 ran. Then use `AskUserQuestion` to ask whether to apply them, with **Apply the fixes** (Recommended) and **Report only**; a free-form answer can name the findings to apply. If you are a subagent, or `AskUserQuestion` is otherwise unavailable, apply nothing. When nothing is to be applied, skip the rest of this step and Step 4: give the summary at the end of Step 4, then continue with its TaskList line.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it before editing anything and follow its loading section for the `implement` stage with the files the fixes will touch, and again before editing a file outside that set, so the team's rules for this stage bind the fixes; they are the project's own choices, which no Daily-Dev default overrides.

Before editing anything, run the checks Step 4 uses and note what already fails, so Step 4 can tell new failures from old ones. Then apply each fix. Before each one, re-read the code its finding cites, and skip the finding as stale when that code changed since the review read it, by the user or by an earlier fix: a fix worked out for older code can undo the newer edit. For a grouped change, run this check once for all its findings before the change starts; its own edits do not make its findings stale, while edits by an earlier, different change can.

Apply a fix only when it keeps the behavior a caller or user can observe (returned values, raised errors that callers handle, persisted or sent data, the order of effects others depend on), and skip it when that cannot be established. That includes a platform's "no change" signal, such as returning the same object to mean unchanged, a not-modified response, or an exit code: a fix that returns an equal copy instead, or drops the signal, changes behavior. Treat a defensive check as live unless every path to it is shown to be already validated; that it never fires in the code in scope does not count, and validation at a trust boundary is the usual case. Keep the signature and behavior of an exported interface that existed before the reviewed change, even when no caller is visible; an export the reviewed change added may change or go. A grouped change is applied whole under these rules and only inside the scope: it may move logic behind an export, but the export keeps its signature and behavior. When it cannot, do not apply it, and list it as not applicable with the reason. A grouped change that would correct a bug is reported as a possible defect, not applied as a simplification.

Never delete, weaken, rename, merge, or rewrite a test the current work relies on as proof that its change works (one the request names, or one the session ran to show the change works), nor the test-only code it calls; behavior-preserving fixes to the production code it exercises still apply. When you cannot tell which tests those are, leave the tests the reviewed change added or modified alone. Otherwise, delete a test only when its finding names a remaining test that asserts the same behavior through the same or a more public interface, and the test passed in the check run before any fix. A test that already fails may be catching a real defect, so report it instead.

## Step 4: Verify the Fixes

When this step runs, read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.test commands.testSingle commands.lint` from the repository root, using `commands.test` (default unset), `commands.testSingle` (default unset), and `commands.lint` (default unset). When this step runs, a set `commands.test` is the full suite, a set `commands.testSingle` runs the tests for one touched file with `{target}` replaced by that file, and a set `commands.lint` is the linter; run each as written in place of the one taken from the project. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Skip this step when Step 3 changed nothing. Otherwise run whichever of the project's typecheck, linter, and tests are configured, with the tests matched to what changed: the tests for the touched files when the fixes are local, the full suite when a fix touches shared code. Take the commands from the project instructions, package scripts, or build files, and name any check the project does not have.

For a failure the fixes introduced, fix the cause or undo the edit responsible. Undo only your own edit and leave the user's uncommitted changes intact; never restore a file from git to do it. Never weaken or delete a test to get a check passing. Report failures that were already present before the fixes as pre-existing.

When a grouped change was applied, regenerate the evidence for the files it changed with the same script into a new file in the scratch directory, then launch Agent 7 once more, with the same settings, on those files and that evidence, and report what it finds without starting another round.

When done, briefly summarize what was fixed, what was skipped as stale, what was left unapplied, what was undone and why, and which checks ran (or confirm the code was already clean). When Agent 7 ran, list each grouped change with the findings it removes beneath it, then the findings no change removes, then the changes not applied, one line each with the reason.

Then use the TaskList tool and proceed to any remaining task.
