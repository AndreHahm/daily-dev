---
name: dd-fetch-pr-comments
description: "Fetch and summarize review feedback and conversation from a GitHub PR (unresolved review threads, review bodies, and PR conversation comments, plus resolved threads when asked) without making changes. Use when the user asks to \"fetch PR comments\", \"show PR comments\", \"check PR for unresolved comments\", \"list review comments\", \"what comments are on the PR\", \"show unresolved threads\", \"show resolved threads\", or \"summarize PR feedback\"."
---

# Fetch PR Comments

Fetch unresolved review comments, top-level review body comments, and PR conversation comments from a GitHub PR and present them in a readable summary. Resolved threads are left out unless they were asked for, for example to check that earlier feedback still holds. This is a read-only skill -- it does not evaluate, fix, or reply to any comments.

## Step 1: Fetch Comments

Find the PR first. Take it from the request when one is given: a PR URL (`https://<host>/<owner>/<repo>/pull/<N>`), `<host>/<owner>/<repo>#<N>`, `<owner>/<repo>#<N>` for a PR on `github.com`, or a bare number, which `gh pr view <N> --json url --jq .url` turns into a URL. Otherwise take the open PR for the current branch: `gh pr list --head "$(git branch --show-current)" --state open --json url,headRepositoryOwner`, keeping only a PR whose `headRepositoryOwner.login` owns the remote the branch pushes to (the owner in `git remote get-url --push "$(git config "branch.$(git branch --show-current).remote")"`; a branch without that remote has no PR), because `--head` matches the branch name in every fork. An empty result means none; any non-zero exit, or more than one PR left, means unknown. Take `<host>`, `<owner>`, and `<repo>` from the PR's URL, which names the base repository even in a fork checkout, and never from the checkout: without `--hostname` or `GH_HOST`, `gh api` asks `github.com` whatever host the remote names, and `gh` resolves `{owner}/{repo}` from the checkout's remotes, which in a fork checkout whose base is not the `upstream` remote is the fork (gh 2.106.1, checked 2026-12-20). When no PR is found or it is unknown, ask the user for the PR URL; when no answer is possible, say so, then update or check the active plan and proceed to any remaining task.

Then run `scripts/fetch-pr-data.sh` with the host as its fourth argument. It handles full pagination (review threads, inner comment pages for long threads, reviews, issue comments, commits) and emits a single merged JSON document:

```bash
bash <skill-dir>/scripts/fetch-pr-data.sh "<owner>" "<repo>" "<N>" "<host>"
```

Output shape:

```jsonc
{
  "viewer":        "<login>",
  "meta":          { "title", "url", "headRefName", "baseRefName" },
  "reviewThreads": [ { "id", "isResolved", "isOutdated", "lastIsOwnReply", "lastOwnReplyUrl", "comments": { "nodes": [ { "author", "body", "state", "path", "line", "originalLine", "diffHunk", "createdAt", "url" } ] } } ],
  "reviews":       [ { "author", "body", "state", "submittedAt" } ],
  "issueComments": [ { "author", "body", "createdAt", "url" } ],
  "commits":       [ { "commit": { "oid", "abbreviatedOid", "message", "committedDate" } } ]
}
```

Filter review threads to unresolved only; when resolved threads were asked for, keep them as well, in a separate group. Filter reviews to those with a non-empty body, excluding `PENDING` state (unsubmitted drafts). Filter issue comments to those with a non-empty body.

## Step 2: Present Results

Display a summary header followed by comments grouped by file.

**Summary header:**

- PR title and link
- Branch: `head` -> `base`
- Total threads / unresolved threads (and resolved threads, when they were asked for)

**Top-level review comments (if any):**

Show reviews with non-empty body before the file-grouped threads:

```
## Review Comments

### @reviewer (CHANGES_REQUESTED)
> Review body text here

### @another-reviewer (COMMENTED)
> Another review body here
```

**Issue comments (if any):**

Show PR conversation comments after review comments, ordered by `createdAt`:

```
## Issue Comments

### @commenter (2026-04-20)
> Issue comment body here

### @another-commenter (2026-04-21)
> Another issue comment body here
```

**Inline threads grouped by file:**

For each file with unresolved threads, show:

````
## `path/to/file.ts`

### Line 42 (by @reviewer)
```diff
<diffHunk from first comment>
```
> Comment body here

### Line 10 (by @another-reviewer) [outdated]
```diff
<diffHunk from first comment>
```
> First comment body
>
> **@reply-author:** Reply body
````

**Resolved threads (only when asked for):**

After the unresolved threads, show the resolved ones under `## Resolved Threads`, grouped by file in the same format, each heading marked `[resolved]`.

**Formatting rules:**
- Show top-level review body comments first, grouped under "Review Comments"
- Show PR conversation comments next, grouped under "Issue Comments", ordered by `createdAt`
- Then group threads by file path, in the order they appear
- Within each file, order threads by line number
- Show the `diffHunk` from the first comment in each thread as a fenced diff code block before the comment body. This is the code context the reviewer was looking at.
- For the line number, use `line` if available. Fall back to `originalLine` for outdated comments where `line` is null.
- Show all comments in a thread (the first is the original review comment; subsequent ones are replies)
- Mark outdated threads with `[outdated]`
- Use blockquotes for comment bodies
- For threads with multiple comments, show each comment with its author
- If there are zero unresolved threads, zero review body comments, zero issue comments, and no resolved threads to show, say so and skip the remaining output

Then update or check the active plan and proceed to any remaining task.

## Rules

- If the user wants to fix or reply to comments, direct them to use `$dd-resolve-pr-comments`.
