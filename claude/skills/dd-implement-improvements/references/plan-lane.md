# Implement Improvements: Plan Lane

Run `/dd-planning` with the working-set entries. The user runs `/dd-implement-plan` in a fresh session afterward.

The working set is the entries the user confirmed in SKILL.md Step 3.

## Task Tracking

Use `TaskCreate` to create a task for each phase:

1. Run `/dd-planning` skill

## Phase 1: Run `/dd-planning` Skill

Run the `/dd-planning` skill with the working set as the task description. Include planning constraints:

- **Synergies** — Group improvements that touch the same files or areas
- **Dependencies** — Order so foundational changes come first
- **Conflicts** — Flag if two improvements contradict each other

`/dd-planning` produces a plan or spec and halts its own flow.

Then use the TaskList tool and proceed to any remaining task.
