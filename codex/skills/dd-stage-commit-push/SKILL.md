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

Before pushing, work out which checks the project's instructions require before a push or a review. Only a result valid for the exact commit being pushed counts; an earlier passing result may be reused when its inputs have not changed since. When a required check has no such result or fails, stop before the push and report what is missing or failing; the commit stays local, and the rest of this skill does not run: drop the remaining steps from the plan with `update_plan`, and end with "Then update or check the active plan and proceed to any remaining task."

Push to the current branch's remote:

```bash
git push
```

Then update or check the active plan and proceed to any remaining task.
