---
name: dd-finalize
description: "Run the post-implementation quality assurance workflow including tests, code polishing, review, and commit. Use when the user asks to \"finalize implementation\", \"finalize changes\", \"wrap up implementation\", \"finish up\", \"ready to commit\", or \"run QA workflow\"."
---

# Finalize Implementation

Post-implementation QA workflow: tests, code polishing, commit, and self-improvement.

## Task Tracking

At the start, use `update_plan` to track each phase:

1. Run `$dd-polish-code` skill
2. Run `$dd-simplify-docs` skill
3. Run `$dd-update-changelog` skill
4. Run `$dd-self-improve` skill
5. Ship It

## Phase 1: Run `$dd-polish-code` Skill

Run the `$dd-polish-code` skill for the current changes.

## Phase 2: Run `$dd-simplify-docs` Skill

Run the `$dd-simplify-docs` skill on the staged changes (`git diff --cached`). Stage any edits it makes before continuing.

## Phase 3: Run `$dd-update-changelog` Skill

Run the `$dd-update-changelog` skill.

## Phase 4: Run `$dd-self-improve` Skill

Run the `$dd-self-improve` skill for the current session. Always run this phase even if the session seemed routine.

## Phase 5: Ship It

### Step 1: Gather Unapplied Findings

Compare the justified findings from this session's reviews with the fixes actually applied. Findings the evaluation rejected are closed, not leftovers. Gather the justified findings that remain unapplied, including the list `$dd-polish-code` closed with when it stopped at its iteration cap and the Escalate findings the user left as they are. A remaining finding that blocks the outcome the user asked for is not a leftover: resolve it within the permission you already have, or stop before shipping and report the missing evidence or decision, its consequence, and your recommendation; then drop the remaining steps from the plan with `update_plan`, and then update or check the active plan and proceed to any remaining task.

Write every other finding as an entry in a list of unapplied findings: severity, file:line, title, suggested fix if any, why it was deferred, and which review raised it. Recording a finding grants no permission to act on it.

### Step 2: Analyze Split

Examine the staged changes and evaluate whether they form a single reviewable unit or several independently reviewable units. This step decides only whether to split; the chosen ship skill owns all repository-state detection and the commit, push, branch, and PR intent.

Run `git diff --cached --stat` and `git diff --cached` to understand the scope. Categorize changes along three dimensions:

- **Concern type**: refactoring, bug fix, new feature, cleanup, dependency update
- **Layer/domain**: backend, frontend, database migrations, i18n, tests, configuration
- **Logical unit**: files that form a coherent, independently reviewable change

Keep the changes together by default. A split is warranted only when the staged changes contain multiple reviewable units and a listed reason calls for separate PRs: a project rule, a review-size limit the project states, a part that must ship early, or a deploy dependency. Each unit should be independently understandable, testable, and revertable; that alone, a different risk level, or a preferred merge order is no reason to split. When deciding group boundaries, consider whether a reviewer could evaluate each group without needing context from the others.

### Step 3: Present Analysis and Choose Path

Output the split analysis as text.

Whichever skill ships the changes, pass it the list of unapplied findings from Step 1, or say that there are none. When no PR ends up carrying the list, report the findings in full in your closing message and say that they are recorded nowhere else. When the project's active instructions name a process that handles committing, pushing, and opening the PR, `$dd-ship` uses it and `$dd-split-and-ship` does not, so recommend **Ship together** in that case unless the user asked to split, and say that a split bypasses the project's process.

If changes form a single cohesive unit, note this and run the `$dd-ship` skill.

If Step 2 found a split warranted, propose an ordered list of groups. For each group, specify:

- Name and one-line description
- File list (flag files with mixed-concern hunks)
- Branch topology: stacked on the previous group (when this group depends on it) or independent (when it can stand alone)

Use `request_user_input` to let the user choose whether to keep the changes together or split them. Put the recommended option first: **Ship together** is recommended unless a listed reason from Step 2 applies, and then **Split** is.

- **Ship together** (Recommended unless a listed reason applies) — run the `$dd-ship` skill
- **Split** (Recommended when a listed reason applies) — run the `$dd-split-and-ship` skill

Then update or check the active plan and proceed to any remaining task.

## Rules

- Diff size, number of files changed, passing tests, perceived user urgency, or context window concerns are not reasons to skip a phase. Each phase does work beyond what those signals cover. "The session was long" or "a prior phase was thorough" are never valid reasons to skip a later phase.
- Never stage or commit files containing secrets (`.env`, credentials, API keys). Warn if detected.
- Do not present diffs to the user — the user reviews diffs in an external git client. Use `git diff` internally as needed.
- If a non-test step fails (polish, review), stop and report the failure. Do not skip ahead.
