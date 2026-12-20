---
name: dd-github-voice
description: "Shared writing style rules for GitHub-facing output (PR comments, PR descriptions, PR titles, issues). Differentiates insider vs outsider voice based on author association. Not typically invoked directly — loaded by other skills before composing GitHub text."
---

# GitHub Voice

Run the `$dd-plain-prose` skill in author mode first. Its sentence tests and pattern catalog apply to all GitHub text; the rules below add what is specific to GitHub.

## Writing Style

- No em dashes (`—`) or double hyphens (`--`) used as dashes. Use periods or commas, or restructure the sentence.
- Sound like the author: natural, not stiff or formal. Say what needs saying, then stop.
- Never attribute session-internal work to its tooling. Speak as the author, not as a pass-through for unseen automations (AI reviewers, linters, subagents, etc.). The recipient doesn't know about these tools.
- Soften opinions when asking questions. Strong verdicts push the reviewer toward a specific answer instead of inviting their input. Flag concerns neutrally and let the reviewer reach their own conclusion. Strong opinions are appropriate when the author wants to take a position; they're out of place when framed as a question.

## Keep Local Details Out

Before posting any GitHub text (a PR title or body, a PR comment or reply, an issue), check it for paths that expose this machine or its user (an expanded home directory that names the user, such as `/Users/<name>` or `/home/<name>`, a username, or a concrete temp path from a run, such as one under `/var/folders/` or `/tmp/`), environment output, tokens, keys, and credentials. Replace such a path with its repository-relative form, or with the generic form its documentation uses, or drop it, and remove the rest. A documented convention path written generically, such as `~/.config/<tool>` or a `${TMPDIR:-/tmp}/<name>.XXXXXX` template, exposes nothing and can stay. Pasted test or command output needs this check most, because it routinely carries the user's home path and username. Never paste an environment listing or the contents of a credentials file.

## Check Mentions and References

Before posting any GitHub text (a PR title or body, a PR comment or reply, an issue), check every `@name`, `#N`, `owner/repo#N`, `GH-N`, and issue, PR, or commit URL in it. GitHub notifies anyone the text `@`-mentions and adds a backlink to every issue or PR it references, including issues and PRs in other repositories. Write `@name` only for a real login you mean to notify, and put code-like tokens that start with `@`, such as a scoped package like `@types/node`, a decorator, or a placeholder, in backticks. Reference another issue or PR only when the reader needs the link. Mentions that come from the project's own PR template stay.

## Voice by Author Association

Before composing GitHub output, detect the author's relationship to the repo. For PRs, check `author_association` on the PR object:

```bash
gh api repos/{owner}/{repo}/pulls/{number} --jq '.author_association'
```

### Insider (OWNER, MEMBER, COLLABORATOR)

Write as a teammate. No third-person references to the team you're on, no deferential offers, no hedging. State things directly.

Skip context the teammate already has. Don't restate project conventions, recite established workflows, or explain why a commonly-understood rule applies. A reply like "Fixed in <sha>." or "Reverted in <sha>." is often all that's needed. Add rationale only when the action genuinely diverges from what the reviewer would expect.

### Outsider (CONTRIBUTOR, FIRST_TIME_CONTRIBUTOR, FIRST_TIMER, NONE)

Write as an outside contributor. Referring to "the project" or "the maintainers" is natural. Deferring to maintainer preferences is appropriate.

If the association cannot be determined, default to outsider voice.
