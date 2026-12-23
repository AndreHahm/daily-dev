---
name: dd-update-pr
description: "Update an existing GitHub pull request's title and description to reflect the current state of the branch. Use when the user asks to \"update the PR\", \"update PR description\", \"update PR title\", \"refresh PR description\", or \"sync PR with changes\"."
---

# Update PR Title and Description

Read the current PR title and body, analyze what changed in the session, and draft an updated title and description that preserves the original writing style.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Step 1: Fetch Current PR

Fetch the current PR details:

```bash
gh pr view [PR] --json number,url,title,body,author,baseRefName,headRefName,updatedAt,commits
```

Pass the PR the user named, as a number or as its URL; omit it to auto-detect from the current branch. When none is found, ask the user for the PR URL; when no answer is possible, report that no PR was found, output any passed-in review findings in full and say they are recorded nowhere else, then update or check the active plan and proceed to any remaining task. Take `<host>`, `<owner>`, and `<repo>` from `url`, which names the base repository even in a fork checkout, and target them in every later `gh` call: `gh api --hostname "<host>"` with `<owner>/<repo>` written out, with `-R "<host>/<owner>/<repo>"` for `gh pr` and `gh issue`, and with `"<host>/<owner>/<repo>"` as the repository argument of `gh repo view`. Never use the `{owner}/{repo}` placeholders: `gh` fills them from the checkout's remotes, which in a fork checkout whose base is not the `upstream` remote are the fork's, and `gh api` asks `github.com` whatever host the remote names unless the call carries `--hostname` (gh 2.106.1, checked 2026-12-20). Shell state does not persist between calls, so give each call its own flag. A number or the current branch is looked up in the repository `gh` resolves from those remotes, so in a fork checkout pass the URL.

## Step 2: Analyze the Existing Style

Before drafting, study the current title and body to identify:

- **Title format** — length, prefix conventions (e.g., `feat:`, `fix:`), capitalization
- **Body structure** — headings, bullet points, sections, line length
- **Tone** — formal vs. casual, terse vs. detailed
- **Content patterns** — does it explain the "why", list changes, include test plans?
- **Diagrams** — does the body contain Mermaid code blocks (sequence, state, or other)?

Then look for a PR template: `pull_request_template.md` or `.txt` in `.github/`, `docs/`, or the repository root (GitHub matches the name in any case), a `PULL_REQUEST_TEMPLATE/` folder in those places (use the template the current body follows), and any contribution guide that the project instructions or the template point to.

## Step 3: Evaluate Whether an Update Is Needed

Get the time the body was last edited. `updatedAt` changes on any PR activity, so it cannot answer this. Query `lastEditedAt`, falling back to `createdAt` when the body was never edited:

```bash
gh api graphql --hostname "<host>" -f owner='<owner>' -f repo='<repo>' -F pr=<PR_NUMBER> -f query='
query($owner: String!, $repo: String!, $pr: Int!) {
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) { lastEditedAt createdAt }
  }
}' --jq '.data.repository.pullRequest | .lastEditedAt // .createdAt'
```

Also collect new screenshots to offer: image or video files the user names, and the files in the newest run folder under `.daily-dev/screenshots/<branch>/` (the current branch name with `/` replaced by `-`; run folders are named by their UTC start time) when that run started after the last body edit.

Compare that time against the `committedDate` of each entry in the Step 1 `commits` list. If no commit is newer than the last body edit, no new screenshots were found, and no review findings were passed in that the body does not list yet, the PR is already up to date — say so and stop. If no commit is newer but there are new screenshots or such findings, keep the current title and body unchanged apart from adding the findings by the Open Review Findings section below, and go to Step 6.

Otherwise, check the incremental diff from the parent of the oldest newer commit to assess significance:

```bash
git diff <oldest_newer_commit>^ HEAD --diff-filter=d --stat
```

If that commit has no parent (a root commit), diff from the empty tree instead: `git diff $(git hash-object -t tree /dev/null) HEAD --stat`.

Skip the update if the incremental changes are trivial (formatting, typos, config-only); when there are new screenshots or such findings, handle them as above and go to Step 6 instead. Proceed if they add, remove, or modify meaningful behavior.

## Step 4: Analyze the Full Diff

Derive the PR description from the full diff, not from individual commits. The description should reflect the net change — what the code looks like now vs. the base — not the development journey. Intermediate bug fixes, reverted approaches, and implementation pivots that happened during development are not relevant to the reader.

1. Check `git diff origin/<base>...HEAD` for the full scope of changes — this is the primary source of truth
2. Use the incremental diff (since last body edit) to understand what's new, but frame everything in the context of the whole PR
3. Check if the changes introduce runtime flows or state transitions that warrant diagrams (see Diagrams section below)
4. Collect new issue references from the branch name, the commit messages, and the conversation (see Issue References below)
5. Collect the other contributors: the commit authors in the Step 1 `commits` list (each `authors` entry carries a name, email, and login) and the people their trailers name (`git log --format='%(trailers:key=Co-authored-by,valueonly)' "origin/<base>..HEAD"`), leaving out bot accounts and the person shipping, the PR's `author`. One person can commit under several emails, so match that person by GitHub login or by any name or email that the commits with that login carry. When there are any, read the repository's squash settings: `gh api --hostname "<host>" 'repos/<owner>/<repo>' --jq '[.allow_squash_merge, .squash_merge_commit_message]'`. A `null` field counts as unreadable, since the field can be missing for an account without push access.

## Step 5: Draft Updated Title and Description

Run `$dd-github-voice` to load writing style rules before drafting.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `ship` stage with the files the full diff changes, so the team's rules for this stage bind the updated title and description. They supplement the rules in this skill and win where they conflict, because they are the project's own choices.

Write an updated title and body that:

- **Matches the original style** — same structure, tone, formatting, and level of detail
- **Reflects the net change** — describe what the full diff shows, not the development history
- **Preserves what still applies** — keep existing text that remains accurate
- **Adds what's new** — integrate new changes naturally into the existing structure
- **Removes what's stale** — drop descriptions of work that was reverted or replaced
- **Updates diagrams** — if existing Mermaid diagrams are present, update them to reflect the current state; if they describe reverted code, remove them; if new changes warrant diagrams, add them
- **Keeps the template** — if Step 2 found a template, keep its headings, fields, and checklists even when the current body dropped some, and follow any PR rules the contribution guide sets; when the template, the guide, or the project instructions ask for exactly the template, add no other sections and put any diagram inside the closest template section or leave it out
- **Ticks only what this run verified** — tick a template checkbox only for what this run verified, such as a check it ran or a fact it confirmed in the diff, and leave the rest unticked, saying why next to the box when the reason is not obvious, because a ticked box tells the reviewer the item was done; keep boxes already ticked in the current body, and point out next to the draft any that the new changes may have made untrue
- **Adds no breaking marker** — when the title takes a type prefix, prefer `fix:` over `feat:` when both fit, and add no `!` to the title or `BREAKING CHANGE:` line to the body unless the user confirms it, keeping one the current title or body already has. A squash merge can turn the title and body into the commit message, and release tooling that reads Conventional Commits can treat the marker as a breaking change and raise the version for it: to a new major version, or, in projects still before 1.0, depending on how the tool is configured, to a new minor one
- **Keeps contributor credit** — a squash merge lands the PR as one commit with one author, so other contributors keep their credit only through `Co-authored-by:` trailers in its message, which can be taken from the PR body. Add trailers only when `allow_squash_merge` is true and `squash_merge_commit_message` is `PR_BODY`, because only then does the squash commit's message come from the body. With the default `COMMIT_MESSAGES` (and with `BLANK`, which keeps no body), GitHub builds the message itself, and with `COMMIT_MESSAGES` it adds the co-author trailers on its own (seen on a squash commit of a repository with that setting, checked 2026-12-19); when squash merges are off, a merge keeps every commit and its author, so add no trailers either. Keep the existing trailers; when Step 4 found contributors the body does not credit yet and those settings hold, add one `Co-authored-by: Name <email>` line each, keeping all trailers as the last paragraph after any template sections so git parses them. Copy each name and email exactly as recorded and never invent one; credit a contributor without a recorded email by name in the prose. When the settings could not be read, say next to the draft that the merge settings could not be determined and ask whether to add the trailers; when no answer is possible, add none and say so
- **Records open review findings and the deploy note** — by the Open Review Findings and Deploy and Rollback sections below; when the template must be used exactly, put their content inside the closest template section
- **Keeps issue references** — keep every existing closing reference (any GitHub closing keyword such as `Fixes`, `Closes`, or `Resolves`, in any form or case, including cross-repo references) and every `Related:` reference unless the user asks to remove one; add new ones by the Issue References rules below

## Step 6: Confirm with User

Output the drafted title and description as text, alongside the original for comparison, and list the screenshots Step 3 found, each with its proposed alt text. Then use `request_user_input` for confirmation. When Step 3 found screenshots, ask which to attach in the same `request_user_input` call, as a question whose options are "Attach none" first and "Attach all listed", with no option marked as recommended; the user names a subset in the free-form answer.

## Step 7: Apply the Update

After confirmation, write the drafted body to `.daily-dev/pr/<PR_NUMBER>-body.md` with `apply_patch`, then update the PR:

```bash
gh pr edit <PR_NUMBER> -R "<host>/<owner>/<repo>" --title "<TITLE>" --body-file .daily-dev/pr/<PR_NUMBER>-body.md
```

Attaching uploads a file to GitHub, where anyone who can see the PR can open it, so attach only the files the user picked; when you cannot ask, attach only files the user already asked to attach. Pass each picked file as `--attach '<path>#<alt text>'`, with alt text that says what the view shows; gh appends the attachments to the body. If the command exits non-zero but prints the PR URL, some uploads failed: the title and body are already updated, so do not attach the uploaded files again, and name the files that failed.

Then update or check the active plan and proceed to any remaining task.

## Issue References

A closing keyword closes the issue when the PR merges, so it is an action, not decoration.

- Treat a number from the branch name or a commit message as a candidate until the issue itself matches the change (`gh issue view <N> -R "<host>/<owner>/<repo>"`). If no issue exists under that number, or it does not match the change, leave the number out.
- Write `Fixes #N` on its own line only when the PR fully resolves the issue and its base (`baseRefName` from Step 1) is the default branch (`gh repo view "<host>/<owner>/<repo>" --json defaultBranchRef --jq .defaultBranchRef.name`). GitHub ignores closing keywords in PRs to other branches, so the line would mislead.
- Write `Related: #N` on its own line for partial work, follow-ups, a non-default base, or when it is unclear whether the PR fully resolves the issue.
- Keep a related issue number out of sentences that say fix, close, or resolve. Describe the scope in prose and leave the number to its own line.
- If a branch commit message carries a closing keyword for an issue the PR only partly resolves, point it out next to the draft. Commit messages that reach the default branch close issues too, whatever the body says.
- If an existing closing reference no longer fits (the base moved off the default branch, or the fix shrank), keep it and point it out next to the draft in Step 6 for the user to decide.

## Open Review Findings

The request can pass in a list of unapplied findings, review findings that were justified but not applied, each with its severity, its `file:line` when it has one, a title, the suggested fix when there is one, why it was deferred, and which review raised it. Record them in the body so the reviewer can tick off each one they close:

```markdown
## Open review findings

- [ ] <severity> · `<file:line>` · <title>
  Suggested fix: <fix>
  Deferred because <reason>; raised by <review>.
```

Leave out the location or the `Suggested fix` line when the finding has none. Keep the entries the body already has, ticked boxes included, add the passed-in findings not listed yet, and drop an entry only when this run's diff fixed it, saying so next to the draft. Leave the section out when it has no entries. Listing a finding grants no permission to act on it.

## Deploy and Rollback

When the full diff includes a migration, a backfill, a background job, a limit change, or a rollout-sensitive path, the body carries a `## Deploy and rollback` section, so whoever deploys knows what proves success and what triggers a rollback. Keep and update an existing one, and add one when the new changes bring such a step. It covers each item that applies:

- The data invariants that must hold before and after the deploy.
- Read-only baseline queries to run before deploying, with the expected values; any deviation means stop.
- Each destructive step, with its batching, locks, and rollback.
- Verification queries to run after deploying, compared with the baseline.
- Whether rollback is possible (dual write, backup, partial, or none, and why that is acceptable).
- What to watch in the first 24 hours: the behavior changes that are expected, the ones that would be regressions, and the signal that triggers a rollback.

Each item names the command or observable signal that proves it. Write the queries and signals from the change's own code and schema, never invent an expected value, and leave out schema-drift findings the review already made.

## Diagrams

GitHub renders Mermaid natively in PR descriptions via ` ```mermaid ` code blocks. Include diagrams only when they add clarity a text description can't.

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

- Keep diagrams focused — max ~10 nodes/transitions
- Use descriptive labels on arrows (method names, HTTP verbs)
- Place diagrams after the summary paragraph under a `## Flow` or `## State Machine` heading
- One diagram per type max — don't include both unless the PR truly has both patterns

## Rules

- If the existing body is empty or minimal, infer a style from the title and commit messages
- Keep titles under 72 characters
- Preserve any existing sections the user clearly cares about (test plans, checklists, links)
- When review findings were passed in and the body does not get them, because the user cancels or the update fails, output them in full and say they are recorded nowhere else
- Don't reference Daily-Dev's working files, in `.daily-dev/` or the artifact root (filenames, requirement IDs, shell references, headings), in the title or body. Gitignored files are missing for anyone reading without local copies, and a tracked artifact root holds working notes that move or get deleted, so these references would not stay meaningful.
