---
name: dd-suggest-features
description: "Turn SWOT or audit findings into a ranked, evidence-traced backlog of features and chores, scored by impact, effort, risk reduction, and confidence, then record chosen items as backlog entries or plan the top item. Reads .daily-dev/swot.md or .daily-dev/audit.md (the more recently modified one when both exist), else findings in the conversation. Use when the user asks to \"suggest features\", \"what should we build next\", \"turn the SWOT into a backlog\", or \"recommend improvements from the audit\"."
---

# Suggest Features

Convert analysis findings into a prioritized backlog where every item traces to a finding, then let the user decide which items to record or plan.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Load findings
2. Build and score the backlog
3. Present the backlog and choose an action
4. Run the `$dd-note-improvement` skill
5. Run the `$dd-planning` skill

## Step 1: Load Findings

Use the first source that exists:

1. A findings file or report named in the invocation input (the text after the skill name, from the user or a calling skill)
2. `.daily-dev/swot.md` or `.daily-dev/audit.md`. When both exist, use the more recently modified one and say which you picked.
3. Findings already in the conversation (a SWOT, audit, review, or gap analysis)

State which source you are using. Also record any product goals, constraints, release horizon, or capacity the user gave in the invocation input or the conversation; they shape the ranking.

If no source exists, present this message: "No findings to build a backlog from. Run `$dd-swot-analysis` (or `$dd-audit`) first, then run `$dd-suggest-features` again." Mark the remaining plan steps completed without running them. Then update or check the active plan and proceed to any remaining task.

## Step 2: Build and Score the Backlog

1. Extract weaknesses, threats, opportunities, and gap findings, keeping each finding's ID. For sources without IDs (an audit report, conversation findings), cite the category and file path instead. Strengths are context: use them to spot opportunities that build on what already works.
2. Group related findings into candidate items. One item may resolve several findings.
3. Remove duplicates, and drop findings that do not support an actionable item.
4. Classify each item:
   - **Feature** — adds or changes behavior that users or maintainers will notice.
   - **Chore** — refactor, cleanup, tooling, test, or documentation work that does not change behavior. Keep a chore in the backlog when it reduces real risk or enables a feature; record that dependency.
5. Score each item qualitatively:
   - **Impact:** Low / Medium / High
   - **Effort:** S / M / L / XL
   - **Risk reduction:** Low / Medium / High
   - **Confidence:** Low / Medium / High — inherit the confidence of the source findings; an item resting on assumption-labeled findings is Low.
6. Identify dependencies between items.
7. Rank: high impact and risk reduction first, small and high-confidence items ahead of large or speculative ones at comparable value. Do not rank a speculative threat above an observed weakness without stating why.
8. Move items that are not worth doing now (low value, low confidence, blocked, or out of the user's stated scope) to the "Not recommended right now" table with a reason.

## Step 3: Present the Backlog and Choose an Action

Output the backlog as text using this template:

```markdown
# Suggested Features

## Input Summary

- **Source:** <file or conversation>
- **Main risks:** <top weaknesses, threats, and gaps, with IDs>
- **Main opportunities:** <with IDs>
- **Goals and constraints:** <as given, or "None stated">

## Features

| Rank | Feature | Problem solved | Source findings | Impact | Effort | Risk reduction | Confidence |
|---|---|---|---|---|---|---|---|
| 1 | ... | ... | W2, T1 | High | M | High | High |

## Chores

| Rank | Chore | Problem solved | Source findings | Enables | Impact | Effort | Risk reduction | Confidence |
|---|---|---|---|---|---|---|---|---|
| 1 | ... | ... | W5 | Feature 1 | Medium | S | Medium | High |

## Item Details

### <Feature or chore name>

- **Problem:** ...
- **Why now:** ...
- **Expected value:** ...
- **Evidence:** <source finding IDs and their evidence>
- **Risks / trade-offs:** ...
- **Dependencies:** ...
- **Suggested acceptance criteria:** ...

## Suggested Roadmap

- **Immediate:** ...
- **Next:** ...
- **Later:** ...

## Not Recommended Right Now

| Idea | Source findings | Reason |
|---|---|---|
| ... | ... | ... |
```

If you are a sub-agent, skip the question below (`request_user_input` is not available to sub-agents), mark the remaining plan steps completed without running them, and then update or check the active plan and proceed to any remaining task.

Otherwise, use `request_user_input` to ask **What to do with the backlog?**

- **Record as backlog entries (Recommended)** — save the selected items via `$dd-note-improvement`
- **Plan the top item now** — start `$dd-planning` for the highest-ranked item
- **Record and plan the top item** — both

The auto-appended "Other" lets the user decline both actions. When the user declines both actions, Steps 4 and 5 both skip.

When the user chose a recording action, follow up with a second `request_user_input` call asking **Which items to record?**

- **Immediate roadmap items (Recommended)**
- **All ranked features and chores**
- **Top-ranked item only**

The auto-appended "Other" lets the user name specific ranks.

## Step 4: Run `$dd-note-improvement` Skill

**Skip** when the user did not choose to record items; mark this plan step completed.

Otherwise, use `update_plan` to add one plan item per selected item, named after the item. Then, for each of those plan items in order, run the `$dd-note-improvement` skill once by reading and following the installed skill instructions, and mark that plan item completed. Pass the item's one-line summary; a Type (`plan` for features; for chores, `direct` when the effort is S and the approach is known, `plan` otherwise); a category (`feature` for features; the closest matching category for chores); the affected files or areas from its evidence; and a rationale that cites the source finding IDs.

## Step 5: Run `$dd-planning` Skill

**Skip** when the user did not choose to plan the top item; mark this plan step completed.

Otherwise, run the `$dd-planning` skill by reading and following the installed skill instructions for the highest-ranked item (or the item the user named). Pass the item's problem, expected value, evidence with source finding IDs, dependencies, and suggested acceptance criteria as the task description.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Every backlog item traces to at least one source finding. Drop ideas that do not.
- Steps 1-3 do not modify source code, stage files, or commit. `.daily-dev/` files are local working files; keep references to them out of source code and out of acceptance criteria that describe code.
