---
name: dd-commit-staged-push
description: "Commit already-staged changes and push in one step. Use when the user asks to \"commit and push staged changes\", \"commit and push what's staged\", or \"commit staged and push\"."
---

# Commit and Push

## Task Tracking

At the start, use `update_plan` to track each step:

1. Run `$dd-commit-staged` skill
2. Push

## Step 1: Run `$dd-commit-staged` Skill

Run the `$dd-commit-staged` skill.

## Step 2: Push

Push to the current branch's remote:

```bash
git push
```

Then update or check the active plan and proceed to any remaining task.
