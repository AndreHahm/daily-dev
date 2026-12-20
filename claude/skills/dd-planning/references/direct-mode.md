# Planning: Direct Mode

Run `/dd-implement`. Direct mode goes straight to implementation; `<artifacts>/plans/` stays untouched.

## Task Tracking

Use `TaskCreate` to create a task for each phase:

1. Run `/dd-implement` skill

## Phase 1: Run `/dd-implement` Skill

Run the `/dd-implement` skill.

Then use the TaskList tool and proceed to any remaining task.

## Rules

- Direct mode applies the change via `/dd-implement` and leaves `<artifacts>/plans/` untouched.
- If the work turns out to need writing down — unclear scope surfaces, the approach needs surveying first, or context risks being lost across sessions — stop and re-route through plan mode.
- When the work turns out to touch a risk surface, leave the call to `/dd-implement`'s entry check, which asks the user whether to plan it first.
