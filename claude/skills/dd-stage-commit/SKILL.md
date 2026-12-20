---
name: dd-stage-commit
description: "Stage files and create a commit in one step with a message matching existing commit style. Use when the user asks to \"stage and commit\", \"add and commit\", \"commit my changes\", or \"commit these changes\"."
---

# Stage and Commit Changes

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Run `/dd-stage` skill
2. Run `/dd-commit-staged` skill

## Step 1: Run `/dd-stage` Skill

Run the `/dd-stage` skill.

## Step 2: Run `/dd-commit-staged` Skill

Run the `/dd-commit-staged` skill. When `/dd-stage` found entries staged before this run, the commit holds exactly the paths `/dd-stage` reported as this task's, including earlier entries it kept as part of the task: only the earlier entries not part of the task stay staged and out of the commit, and the summary names what was left staged.

Then use the TaskList tool and proceed to any remaining task.
