---
name: dd-implement-plan
description: "Execute an implementation plan file produced by $dd-draft-plan, $dd-planning, or $dd-expand-shell. Runs pre-implementation prep, then runs $dd-implement to execute the steps, independent ones optionally as parallel waves, and finalize. Use when the user asks to \"implement plan\", \"implement the plan\", \"execute the plan\", \"run the plan\", \"implement the plan in parallel\", \"implement plans/<slug>.md\", \"start implementing the plan\", or starts a fresh session to implement a previously drafted plan."
---

# Implement Plan

Execute an implementation plan file.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Resolve and read the plan file
2. Read context files
3. Run `$dd-implement` skill
4. Update plan status

## Step 1: Resolve and Read the Plan File

Determine which plan file to implement using these rules in order:

1. **Explicit path** — If an absolute or relative path was passed, use it
2. **Explicit slug** — If a slug was passed (e.g., `add-image-cache`), resolve to `<artifacts>/plans/<slug>.md` if that file exists; otherwise fall through to rule 5 before erroring
3. **This session's plan** — If no path or slug was passed and this session wrote, refined, or was pointed to a plan, use it; when there are several, use the one the session worked on last
4. **Ask** — If no path or slug was passed and rule 3 found no plan, never pick one from disk on your own, because a stale or unrelated plan would then become code. The candidates are the plans in `<artifacts>/plans/*.md` whose frontmatter is not `status: done`, or, when `<artifacts>/plans/` does not exist, the legacy `.daily-dev/plan.md`. List them with their status and last-modified date, then use `request_user_input` to let the user pick one. Offer the two most recently modified at most, newest first and labeled "(Recommended)", and always a last option "Stop, run $dd-planning"; with more candidates, the user names another through Other. When `request_user_input` is unavailable in the main session, as in Default mode without its feature flag, list the candidates as text, ask the user to name one or to stop and run `$dd-planning`, and wait for the answer. On Stop, end as rule 6 does. Only a sub-agent, which cannot ask the user, uses the most recently modified candidate on its own, and it states which plan it chose and why. With no candidates, go to rule 6
5. **Unexpanded shell** — If a slug or path was passed but resolved to no plan, derive `<slug>` from the basename (stripping `.md`) and check `<artifacts>/shells/<slug>.md`. If it exists, halt with: "`<slug>` is a shell that needs expansion first. Run `$dd-pick-next-shell` to expand and implement it."
6. **Nothing found** — If no plan matched any rule above, tell the user to run `$dd-planning` (for a new task) or `$dd-pick-next-shell` (for existing shells), call `update_plan` with a step list that omits the remaining steps, then update or check the active plan and proceed to any remaining task

State the resolved plan path before continuing, then read the file.

## Step 2: Read Context Files

Read in full:

- Every file listed in the plan's **Context Files** section
- Files the user referenced in their original request (if any)
- Every file path the plan references in the Context, Pattern Survey, and Implementation Steps sections

Then confirm that the files, symbols, and behavior the plan relies on still exist and still work as the plan describes, since the code may have moved on since the plan was written. Resolve a gap that the plan's own scope covers, such as a renamed file the plan clearly means, and state it. When a gap needs a substitute that would change a contract the plan relies on, or the plan's own design, do not invent one: report the gap and use `request_user_input` to let the user choose between refining the plan with `$dd-refine-plan` (Recommended) and stopping. On refine, read and follow the installed `$dd-refine-plan` skill, then repeat Steps 1 and 2 with the refined plan; this happens before execution starts in Step 3. On stop, or when `request_user_input` is unavailable, report the gap, call `update_plan` with a step list that omits the remaining steps, then update or check the active plan and proceed to any remaining task.

A file, symbol, or behavior that the plan's own steps create, change, or remove, and that already matches the result those steps describe, is not a gap: an earlier run of this plan may have built it. Name the Implementation Steps whose results already appear in place, so Step 3 confirms them instead of rebuilding them.

## Step 3: Run `$dd-implement` Skill

Run the `$dd-implement` skill. The plan file, its file references, and its Verification section are already in conversation context from Step 1.

## Step 4: Update Plan Status

After `$dd-implement` completes, set the plan's frontmatter `status:` to `done`. If the plan is the legacy `.daily-dev/plan.md` without frontmatter, skip this step.

Then update or check the active plan and proceed to any remaining task.

## Rules

- The plan file is read-only from Step 3 on. Revise it only through `$dd-refine-plan` or `$dd-draft-plan`: before Step 3 as Step 2 describes, otherwise separately.
- Never skip Step 2.
- A plan run ends only when every Implementation Step is done. Do not estimate human hours, propose a multi-day or multi-session breakdown, or ask the user to pick a subset of steps for this session; context pressure is not a reason to stop or split the run. If a plan genuinely carries more independent work than one plan should, say so plainly, suggest returning to `$dd-planning` to cut scope into a spec and shells, call `update_plan` with a step list that omits the remaining steps, then update or check the active plan and proceed to any remaining task. A finished intake or a progress update is not a stopping point; stop earlier only for a named blocker.
- Never enumerate or execute the plan's Implementation Steps inline. The work runs through `$dd-implement`. Restating steps as a turn-level narration counts as inline execution and bypasses the delegation.
- If the plan's Implementation Steps or Verification include `git commit`, `git push`, or PR creation, halt before Step 3 and ask the user to remove them via `$dd-refine-plan`.
