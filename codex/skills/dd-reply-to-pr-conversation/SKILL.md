---
name: dd-reply-to-pr-conversation
description: "Draft, confirm, and post a single conversational reply to GitHub PR conversation comments (issue comments). The reply addresses all tracked items in one natural-prose message. Use when the user asks to \"reply to PR conversation\", \"post PR conversation replies\", or \"draft PR conversation messages\"."
---

# Reply to PR Conversation

Draft a single reply that addresses a processed issue-comment list, confirm with the user, and post it as a new PR issue comment.

## Step 1: Run `$dd-github-voice` Skill

Run the `$dd-github-voice` skill to load voice rules and the insider-vs-outsider detection.

## Step 2: Compose the Reply

Use the processed-item list from conversation context. Each entry has: id, author, original comment body (to quote from selectively), category (`fix`, `skip`, `answer`, or `clarify`), and per-category payload.

Draft one reply that addresses every item as natural conversational prose. The output is a single piece of prose with flexible length and no rigid section structure.

**Use the category to interpret each payload:**

- **fix**: payload is a commit SHA. Mention "fixed in `<sha>`" where it fits the flow, plus a brief note when the fix diverges from what the commenter suggested.
- **skip**: payload is the skip reasoning. State it directly.
- **answer**: payload is answer text prepared upstream. Integrate it as the implementer's own words.
- **clarify**: payload is a user-directed question. Ask it as-is.

**Quote selectively.** Use `>` blockquotes only for the phrase being responded to. A single-topic reply quotes one sentence then responds; a multi-topic reply weaves quotes and responses together. Drop quotes entirely when @mentions plus context make the reply unambiguous.

**Quote handling:**

- Strip leading `>` from quoted lines so nested blockquotes don't misattribute.
- Replace fenced-code lines inside a quote with `> [code snippet]`.
- If the author login ends in `[bot]`, omit the suffix from the `@` mention.

Apply `$dd-github-voice` rules. Match the conversation's length and tone. An acknowledgment with emoji is fine when the discussion calls for it; a multi-paragraph response is fine when the items warrant it.

## Step 3: Confirm

Output the drafted reply as text for review:

```
**Draft comment**

<full comment body as it will be posted>
```

Then use `request_user_input` to ask whether to post. Offer:

- **Post** — post the comment
- **Cancel** — skip posting

## Step 4: Post the Comment

Use the PR passed in: a PR URL (`https://<host>/<owner>/<repo>/pull/<N>`), `<host>/<owner>/<repo>#<N>`, `<owner>/<repo>#<N>` for a PR on `github.com`, or a bare number, which `gh pr view <N> --json url --jq .url` turns into a URL. Otherwise take the open PR for the current branch: `gh pr list --head "$(git branch --show-current)" --state open --json url,headRepositoryOwner`, keeping only a PR whose `headRepositoryOwner.login` owns the remote the branch pushes to (the owner in `git remote get-url --push "$(git config "branch.$(git branch --show-current).remote")"`; a branch without that remote has no PR), because `--head` matches the branch name in every fork. An empty result means none; any non-zero exit, or more than one PR left, means unknown. Take `<host>`, `<owner>`, and `<repo>` from the PR's URL, which names the base repository even in a fork checkout, never from the checkout: `gh api` asks `github.com` whatever host the remote names unless the call carries `--hostname` (gh 2.106.1, checked 2026-12-20). When no PR is found or it is unknown, ask the user for the PR URL; when no answer is possible, post nothing, leave the drafted body in the output, then update or check the active plan and proceed to any remaining task.

Write the drafted body, followed by a final line `<!-- dd-reply -->`, to `.daily-dev/pr/comment.md` with `apply_patch`, then post via the issue-comments REST endpoint:

```bash
gh api --hostname "<host>" -X POST \
  "/repos/<owner>/<repo>/issues/<N>/comments" \
  -F body=@.daily-dev/pr/comment.md
```

Report the posted comment's URL.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Keep the final `<!-- dd-reply -->` line in every posted body. The hidden marker identifies the reply as Daily-Dev's, so a PR watch does not take it for new feedback.
- Never close the PR, resolve a thread, or edit existing comments. Only post a new issue comment.
- If the post fails, report the failure and leave the drafted body in the output so the user can post it manually.
