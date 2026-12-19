---
name: dd-reply-to-pr-threads
description: "Draft, confirm, and post replies to GitHub PR review threads. Handles per-category reply formatting, re-fetches thread resolution state so auto-resolved threads are skipped, and posts through the REST reply endpoint, confirming each reply is submitted. Use when the user asks to \"reply to PR threads\", \"post PR thread replies\", or \"draft PR reply messages\"."
---

# Reply to PR Threads

Draft replies for a processed review-thread list, confirm with the user, and post the surviving drafts.

## Step 1: Run `$dd-github-voice` Skill

Run the `$dd-github-voice` skill to load voice rules and the insider-vs-outsider detection.

## Step 2: Re-fetch Thread State

Auto-detect owner, repo, and PR number from the current branch if not provided, then query the current resolution state:

```bash
gh api graphql --paginate -F owner='{owner}' -F repo='{repo}' -F pr=<pr_number> -f query='
query($owner: String!, $repo: String!, $pr: Int!, $endCursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reviewThreads(first: 100, after: $endCursor) {
        pageInfo { hasNextPage endCursor }
        nodes { id isResolved comments(first: 1) { nodes { fullDatabaseId } } }
      }
    }
  }
}' --jq '.data.repository.pullRequest.reviewThreads.nodes[] | "\(.id) \(.isResolved) \(.comments.nodes[0].fullDatabaseId)"'
```

Use `-F` (not `-f`) for owner and repo: only `-F` fills the `{owner}` and `{repo}` placeholders from the current repository.

The third field is the thread's root comment id, which Step 5 replies to. A GitHub Enterprise Server too old to have `fullDatabaseId` rejects the whole query; there, ask for `databaseId` in its place, in the query and in `--jq`. Drop threads whose `isResolved` is now true. Reviewers or bots such as CodeRabbit may resolve threads after the original fetch, and drafting replies for them is wasted work.

Then check whether the user has an unsubmitted review on this PR. Only its author can see a pending review, so any result is the user's own:

```bash
gh api --paginate repos/{owner}/{repo}/pulls/<pr_number>/reviews --jq '.[] | select(.state == "PENDING") | .id'
```

If it prints an id, do not draft or post. A thread reply posted while the user holds a pending review can land in that draft: the call can return a comment id as if it succeeded, but the reviewer sees nothing until the draft is submitted. Tell the user they have an unsubmitted review on this PR that must be submitted or discarded before the replies can be posted, and report that nothing was posted. Skip Steps 3 to 5, then update or check the active plan and proceed to any remaining task. Never submit or discard the review yourself; it holds the user's unsent writing.

## Step 3: Draft Replies

Use the processed-thread list from conversation context. Each entry has: thread id, file path, line, category (`fix`, `skip`, `answer`, or `clarify`), and per-category payload.

Keep every reply to one or two sentences. No bullet-point reasoning. No bolded labels.

**fix**: payload is a commit SHA, optionally with a divergence note.

```
Fixed in <commit-sha>.
```

Only add a brief sentence after the SHA when the fix meaningfully diverges from what the reviewer suggested. Otherwise the SHA alone is enough.

**skip**: payload is the skip reasoning. State the reasoning directly. Do not apologize or hedge.

**answer**: payload is raw answer text from `$dd-answer-reviewer-questions`. Tighten to one or two sentences and apply `$dd-github-voice` rules (no em dashes, natural tone). Do not cite session history or mention the AI assistant. The reply reads as the implementer's own explanation.

**clarify**: payload is a user-directed question. Draft it as directed.

## Step 4: Present Drafts and Confirm

Output all drafts as text, grouped by file:

```
### <file-path>

**Thread <id>** (<category>, line <line>)
Reviewer: <original comment, truncated if long>
Reply: <drafted reply>
```

Then use `request_user_input` to ask whether to post. Offer:

- **Post** — post all drafts as shown
- **Cancel** — skip posting

## Step 5: Post Replies

For each approved draft, write the drafted reply, followed by a final line `<!-- dd-reply -->`, to `.daily-dev/pr/thread-<thread-id>.md` with `apply_patch`, then post it as a reply to the thread's root comment (`<root-comment-id>` from Step 2) through the REST endpoint:

```bash
gh api --method POST repos/{owner}/{repo}/pulls/<pr_number>/comments/<root-comment-id>/replies -F body=@.daily-dev/pr/thread-<thread-id>.md --jq '.node_id'
```

Do not use GraphQL's `addPullRequestReviewThreadReply`: like the reply Step 2 guards against, it can land in the user's pending review while the call reports success. `-F body=@<file>` sends the file's text, line breaks included; `-f` would send the literal `@...` string.

After each post, re-run the pending-review check from Step 2. If it prints an id, stop posting: report which replies were posted, that they may be held in that pending review, and that the rest were not posted. Never submit or discard the review. Otherwise read the reply back with the `node_id` the post printed:

```bash
gh api graphql -f query='query($id: ID!) { node(id: $id) { ... on PullRequestReviewComment { state body } } }' -f id='<node-id>' --jq '.data.node'
```

The reply counts as posted only when `state` is `SUBMITTED` and `body` matches the file once both have their line endings turned into `\n` and the whitespace at their end trimmed; every line break inside the text must still match. Otherwise report it as not posted, with what was wrong, and do not post it again, since a second post would duplicate it.

Substitute `<thread-id>`, `<root-comment-id>`, and `<node-id>` for each post. Report what was posted and what was skipped (due to auto-resolution between re-fetch and posting).

Then update or check the active plan and proceed to any remaining task.

## Rules

- Keep the final `<!-- dd-reply -->` line in every posted body. The hidden marker identifies the reply as Daily-Dev's, so a PR watch does not take it for new feedback.
- Never resolve or dismiss a review thread. Only reply. Let the reviewer resolve.
- If a post fails because the thread is already resolved, log the skip and continue with the rest.
