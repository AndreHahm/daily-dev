---
name: dd-create-pr
description: "Create a GitHub pull request with a drafted title and description. Use when the user asks to \"create a PR\", \"create a pull request\", \"open a PR\", or \"submit a PR\"."
---

# Create Pull Request

Draft a concise and descriptive title and a short paragraph for a PR. Explain the purpose of the changes, the problem they solve, and the general approach taken. When the changes involve clear runtime flows or state transitions, include Mermaid diagrams.

## Step 1: Analyze Changes

If git is in a feature branch, examine all commit messages and the full diff to understand the overall changes. Analyze the diff for diagram opportunities (see Diagrams section below).

Look for a PR template: `pull_request_template.md` or `.txt` in `.github/`, `docs/`, or the repository root (GitHub matches the name in any case), a `PULL_REQUEST_TEMPLATE/` folder in those places, and any contribution guide that the project instructions or the template point to. A folder can hold several templates; pick the one that fits the change and name it alongside the draft.

Collect issue references from the branch name, the commit messages, and the conversation (see Issue References below).

## Step 2: Draft Title and Description

Run `$dd-github-voice` to load writing style rules before drafting.

Draft a title and description, embedding any diagrams in the body. When a template exists, its headings, fields, and checklists are the minimum structure: fill the draft into them in their order, and follow any PR rules the contribution guide sets. When the template, the guide, or the project instructions ask for exactly the template, add no other sections, and put any diagram inside the closest template section or leave it out. Output the drafted title and description as chat text so the user can review it.

## Step 3: Confirm and Create

Use `request_user_input` for confirmation only. Write the drafted body to `.daily-dev/pr/body.md` with `apply_patch`, then make sure the branch is on the remote (if it has no upstream, run `git push -u origin HEAD`; if it has unpushed commits, run `git push`) and create the PR with `gh pr create --body-file`:

```bash
gh pr create --title "<TITLE>" --body-file .daily-dev/pr/body.md
```

Do not set `--assignee` unless the user explicitly asks to assign someone.

Then update or check the active plan and proceed to any remaining task.

## Issue References

A closing keyword closes the issue when the PR merges, so it is an action, not decoration.

- Treat a number from the branch name or a commit message as a candidate until the issue itself matches the change (`gh issue view <N>`). If no issue exists under that number, or it does not match the change, leave the number out.
- Write `Fixes #N` on its own line only when the PR fully resolves the issue and targets the default branch, which `gh pr create` uses unless the user named another base. GitHub ignores closing keywords in PRs to other branches, so the line would mislead.
- Write `Related: #N` on its own line for partial work, follow-ups, a non-default base, or when it is unclear whether the PR fully resolves the issue.
- Keep a related issue number out of sentences that say fix, close, or resolve. Describe the scope in prose and leave the number to its own line.
- If a branch commit message carries a closing keyword for an issue the PR only partly resolves, point it out next to the draft. Commit messages that reach the default branch close issues too, whatever the body says.

## Diagrams

GitHub renders Mermaid natively in PR descriptions via ` ```mermaid ` code blocks. Include diagrams only when they add clarity a text description can't — skip for trivial changes or obvious flows.

### Sequence Diagram

Include when the changes introduce or modify a clear runtime flow: API endpoints, event handlers, pipelines, multi-service interactions, webhook flows.

````markdown
```mermaid
sequenceDiagram
  Client->>API: POST /payments
  API->>PaymentService: processPayment()
  PaymentService->>StripeClient: charge()
  StripeClient-->>PaymentService: confirmation
  PaymentService->>DB: save()
```
````

### State Diagram

Include when the changes add or modify entity states, status enums, workflow transitions, or lifecycle hooks.

````markdown
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Pending: submit()
  Pending --> Approved: approve()
  Pending --> Rejected: reject()
  Approved --> [*]
```
````

### Rules

- Only include when the diagram genuinely adds clarity
- Keep diagrams focused — max ~10 nodes/transitions
- Use descriptive labels on arrows (method names, HTTP verbs)
- Place diagrams after the summary paragraph under a `## Flow` or `## State Machine` heading
- One diagram per type max — don't include both unless the PR truly has both patterns

## Rules

- Don't reference `.daily-dev/` content (filenames, requirement IDs, shell references, headings) in the title or body. `.daily-dev/` is gitignored, so these references would be opaque to anyone reading without local copies.
