---
name: dd-review-pr
description: "Review a pull request by fetching PR comments, running a comprehensive code review, evaluating findings, and dispatching to implementation. Use when the user asks to \"review PR\", \"review pull request\", \"review this PR\", \"check PR before merging\", or \"full PR review\"."
---

# Review PR

Fetch PR context, run a comprehensive code review, evaluate findings, and dispatch accepted findings to implementation.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Run `/dd-fetch-pr-comments` skill
2. Detect base branch
3. Run `/dd-review-code` skill
4. Run `/dd-evaluate-findings` skill
5. Run `/dd-resolve-findings` skill

## Step 1: Run `/dd-fetch-pr-comments` Skill

Run the `/dd-fetch-pr-comments` skill to get unresolved review comments.

## Step 2: Detect Base Branch

Detect the PR's base branch via `gh pr view --json baseRefName --jq '.baseRefName'`.

## Step 3: Run `/dd-review-code` Skill

Run the `/dd-review-code` skill. The diff command is `git diff <base-branch>...HEAD`.

## Step 4: Run `/dd-evaluate-findings` Skill

Run the `/dd-evaluate-findings` skill on the combined results from Step 3. Include the unresolved threads, review-body comments, and issue comments from Step 1 as additional findings for evaluation.

## Step 5: Run `/dd-resolve-findings` Skill

If zero actionable findings survive evaluation, report that the code looks clean and stop.

Otherwise, run the `/dd-resolve-findings` skill on the accepted findings from Step 4.

## Rules

- If fetching PR comments fails, proceed with code review only.
