---
name: dd-suggest-features
description: "Turn SWOT or audit findings into a ranked, evidence-traced backlog of features and chores, scored by impact, effort, risk reduction, and confidence, then record chosen items as backlog entries or plan the top item. Reads .daily-dev/swot.md or .daily-dev/audit.md (the more recently modified one when both exist), else findings in the conversation. On request, it can instead cluster the repository's GitHub issues into themes as its findings. Use when the user asks to \"suggest features\", \"what should we build next from these findings\", \"turn the SWOT into a backlog\", \"recommend improvements from the audit\", \"issue themes\", or \"what do our issues say\". For ideas about an area without prior findings, use $dd-ideate."
---

# Suggest Features

Convert analysis findings into a prioritized backlog where every item traces to a finding, then let the user decide which items to record or plan.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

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
2. `<artifacts>/swot.md` or `<artifacts>/audit.md`. When both exist, use the more recently modified one and say which you picked.
3. Findings already in the conversation (a SWOT, audit, review, or gap analysis)

When the user asks for issue themes, use the repository's GitHub issues instead, clustered into themes (see Issue Themes below).

State which source you are using. Also record any product goals, constraints, release horizon, or capacity the user gave in the invocation input or the conversation; they shape the ranking. When the repository root has a strategy or product document (such as `STRATEGY.md`, `PRODUCT.md`, or `VISION.md`), read it for its focus areas, boundaries, and success measures, and record those as goals and constraints too; what the user states in this session wins over the document.

If no source exists, present this message: "No findings to build a backlog from. Run `$dd-swot-analysis` (or `$dd-audit`) first, then run `$dd-suggest-features` again, or ask it for issue themes to build the backlog from the repository's GitHub issues. For ideas about an area without prior findings, run `$dd-ideate` instead." Mark the remaining plan steps completed without running them. Then update or check the active plan and proceed to any remaining task.

### Issue Themes

First check whether the repository is a fork: `gh repo view --json isFork,parent,hasIssuesEnabled`. For a fork, also read the upstream repository (`parent`, as `<owner>/<name>`): users usually report problems there, and a fork's own issues are often disabled, in which case read only the upstream. Run each fetch below once per repository, adding `-R <owner>/<name>` for the upstream, and cite upstream issues as `<owner>/<name>#<N>`.

Fetch the open issues and the issues closed in the last 30 days, where `<since>` is the date 30 days ago as `YYYY-MM-DD`:

```bash
gh issue list --state open --limit 200 --json number,title,labels,createdAt
gh issue list --state closed --search "closed:>=<since>" --limit 200 --json number,title,labels,closedAt,stateReason
```

Read an issue's body (`gh issue view <N> --json body`) only when its title leaves the problem unclear. Drop issues closed as not planned and duplicates, recognized by their close reason or label first and by content otherwise. Cluster the rest by root cause or system area, not by symptom, into at most 8 themes, each with an ID (`IT1`, `IT2`, ...) and its issue numbers. Closed issues alone never make a theme. A theme with both open and recently closed issues suggests earlier fixes did not hold; weigh it heavily when they describe the same failure. Judge each theme's severity, breadth, and recurrence from what the issues describe, not from reaction or comment counts: severity and breadth inform Impact in Step 2, and recurrence informs Risk reduction. Theme IDs serve as finding IDs in Step 2.

Report the tracker coverage in the Input Summary's Notes, per repository: how many issues were fetched, how many were analyzed, and how many were excluded and why. When a fetch returned as many issues as its `--limit`, the tracker may hold more, so give that count as a lower bound ("at least 200 open") and say the themes cover only the fetched issues.

When the fetch fails or no theme forms, say why and stop the way the no-source case above does.

## Step 2: Build and Score the Backlog

Before spawning any sub-agent, read the sub-agent settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this skill passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so.

1. Extract weaknesses, threats, opportunities, gap findings, and issue themes, keeping each finding's ID. For sources without IDs (an audit report, conversation findings), cite the category and file path instead. Strengths are context: use them to spot opportunities that build on what already works.
2. Group related findings into candidate items. One item may resolve several findings.
3. Remove duplicates, and drop findings that do not support an actionable item.
4. Note what already does each item's job today: an existing feature, tool, or workaround.
5. Spawn one Codex sub-agent (with the sub-agent settings), instructing the subagent to read `<skill-dir>/references/idea-verifier.md`, given as an absolute path with `<skill-dir>` the folder this skill was loaded from. Pass only the source findings with their IDs and evidence (for issue themes, each theme's issue numbers and titles), the repository root path, and the candidate items with the findings each cites and what already does each one's job, not the reasoning that grouped them. The subagent works read-only and returns the verdict table the reference describes, with sound, weak, or refuted for each item. You may overrule a verdict, but say so and why. Drop refuted items. When the subagent cannot run or fails, check each item against its findings yourself and say in the Input Summary's Notes that the check was not independent.
6. Classify each item:
   - **Feature** — adds or changes behavior that users or maintainers will notice.
   - **Chore** — refactor, cleanup, tooling, test, or documentation work that does not change behavior. Keep a chore in the backlog when it reduces real risk or enables a feature; record that dependency.
7. Score each item qualitatively:
   - **Impact:** Low / Medium / High
   - **Effort:** S / M / L / XL
   - **Risk reduction:** Low / Medium / High
   - **Confidence:** Low / Medium / High — inherit the confidence the source findings carry, one level lower when the verifier rated the item weak; when the source carries none, judge it from how directly the evidence shows the problem. An item resting on assumption-labeled findings is Low.
8. Identify dependencies between items.
9. Rank: high impact and risk reduction first, small and high-confidence items ahead of large or speculative ones at comparable value. Do not rank a speculative threat above an observed weakness without stating why.
10. Move items that are not worth doing now (low value, low confidence, blocked, or out of the user's stated scope) to the "Not recommended right now" table with a reason.

## Step 3: Present the Backlog and Choose an Action

Output the backlog as text using this template:

```markdown
# Suggested Features

## Input Summary

- **Source:** <file or conversation>
- **Main risks:** <top weaknesses, threats, and gaps, with IDs>
- **Main opportunities:** <with IDs>
- **Goals and constraints:** <as given, with the document they come from, or "None stated">
- **Notes:** <source caveats such as the tracker coverage (issues fetched, analyzed, and excluded, a lower bound when a fetch hit its limit), or a verification that was not independent; or "None">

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
- **Already done by:** <what does this job today, or "Nothing">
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
- Steps 1-3 create or modify no repository files outside `.daily-dev/` and `<artifacts>/`, stage files, or commit. Files in either are working files; keep references to them out of source code and out of acceptance criteria that describe code.
