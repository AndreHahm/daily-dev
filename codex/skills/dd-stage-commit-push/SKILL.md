---
name: dd-stage-commit-push
description: "Stage files, create a commit, and push in one step. Use when the user asks to \"stage commit and push\", \"add commit and push\", \"commit and push\", or \"commit and push my changes\"."
---

# Stage, Commit, and Push

## Task Tracking

At the start, use `update_plan` to track each step:

1. Run `$dd-stage-commit` skill
2. Push

## Step 1: Run `$dd-stage-commit` Skill

Run the `$dd-stage-commit` skill.

## Step 2: Push

Push to the current branch's remote:

```bash
git push
```

Then update or check the active plan and proceed to any remaining task.
