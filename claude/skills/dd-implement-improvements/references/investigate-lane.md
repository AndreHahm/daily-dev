# Implement Improvements: Investigate Lane

Diagnose each working-set entry via `/dd-investigate`, then apply the concluded fixes via `/dd-implement`.

The working set is the entries the user confirmed in SKILL.md Step 3.

## Task Tracking

Use `TaskCreate` to create a task for each phase:

1. Run `/dd-investigate` skill for each working-set entry
2. Run `/dd-implement` skill for the concluded fixes

## Phase 1: Run `/dd-investigate` Skill for Each Working-Set Entry

Before starting the loop, use `TaskCreate` to add one sub-task per entry in the working set (e.g., `Investigate: <summary>`). Mark each sub-task `in_progress` before the corresponding `/dd-investigate` run and `completed` after.

For each entry in the working set, run the `/dd-investigate` skill. In the problem statement passed to `/dd-investigate`, include the entry's summary and rationale, then append a note that this is an improvement-backlog entry likely to be a symptom and that `/dd-investigate` must run `/dd-consult-codex` regardless of how many hypotheses surface.

If `/dd-investigate` surfaces complexity that exceeds a single-session fix (multi-subsystem change, architectural decision), stop that entry and re-classify it as `plan` (leave it in the backlog for a future run).

## Phase 2: Run `/dd-implement` Skill for the Concluded Fixes

In the turn that invokes `/dd-implement`, write out each investigation's concluded fix as an explicit bullet: summary + files + change description. Being explicit matters here because `/dd-investigate`'s earlier output has likely displaced continuation context, so `/dd-implement` needs a fresh, self-contained description.

Then run the `/dd-implement` skill.

Then use the TaskList tool and proceed to any remaining task.

## Rules

- Run `/dd-implement` once for all concluded fixes in Phase 2, not once per investigation.
