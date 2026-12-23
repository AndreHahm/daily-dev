---
name: dd-create-pr
description: "Create a GitHub pull request with a drafted title and description. Use when the user asks to \"create a PR\", \"create a pull request\", \"open a PR\", or \"submit a PR\"."
---

# Create Pull Request

Draft a title and description for a PR that explain what the diff cannot show: what is now possible, fixed, or different, why it takes this shape, and what the reviewer still has to judge. When the changes involve clear runtime flows or state transitions, include Mermaid diagrams.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Step 1: Analyze Changes

If git is in a feature branch, examine all commit messages and the full diff against the base to understand the overall changes. First resolve the target repository, the one `gh` resolves: `gh repo view --json url,isFork,parent`, where `url` gives `https://<host>/<owner>/<repo>`. In a fork checkout whose base is not the `upstream` remote, that is the fork itself (gh 2.106.1, checked 2026-12-20), so when `isFork` is true and `parent` is set, use `request_user_input` to ask whether to open the PR against the parent, `<parent.owner.login>/<parent.name>` (Recommended), or against the fork; when no answer is possible, open no PR and report that the target repository needs the user's choice, since a PR in either repository is public. With the parent, `<owner>/<repo>` is the parent's on the same host, and the head is `<fork-owner>:<branch>`, where `<fork-owner>` owns the fork; otherwise the head is the branch name. The base is the branch the user named, or else the target's default branch (`gh repo view "<host>/<owner>/<repo>" --json defaultBranchRef --jq .defaultBranchRef.name`). Resolve its remote once: the remote in `git remote -v` whose URL points at the target repository, or else the remote of the branch's upstream (`git config "branch.$(git branch --show-current).remote"`). Fetch it with `git fetch "<remote>" "<base>"`; the base ref is `<remote>/<base>`, and every later step uses that ref. Diff with `git diff "<base-ref>...HEAD"`. Analyze the diff for diagram opportunities (see Diagrams section below).

Look for a PR template: `pull_request_template.md` or `.txt` in `.github/`, `docs/`, or the repository root (GitHub matches the name in any case), a `PULL_REQUEST_TEMPLATE/` folder in those places, and any contribution guide that the project instructions or the template point to. A folder can hold several templates; pick the one that fits the change and name it alongside the draft.

Collect issue references from the branch name, the commit messages, and the conversation (see Issue References below).

Collect the other contributors: the authors of the commits in `<base-ref>..HEAD` (`git log --format='%an <%ae>' "<base-ref>..HEAD"`) and the people their trailers name (`git log --format='%(trailers:key=Co-authored-by,valueonly)' "<base-ref>..HEAD"`), leaving out bot accounts and the person shipping. One person can commit under several emails, so match the person shipping by name or email (`git config user.name` and `user.email`) or by GitHub login (`gh api --hostname "<host>" user --jq .login`, which a noreply email such as `<id>+<login>@users.noreply.github.com` carries). When there are any, read the repository's squash settings: `gh api --hostname "<host>" 'repos/<owner>/<repo>' --jq '[.allow_squash_merge, .squash_merge_commit_message]'`. A `null` field counts as unreadable, since the field can be missing for an account without push access. Give every `gh api` call `--hostname "<host>"` and write `<owner>/<repo>` out: without it, `gh api` asks `github.com` whatever host the remote names (gh 2.106.1, checked 2026-12-20), and shell state does not persist between calls.

Collect screenshots to offer: image or video files the user names, and the files in the newest run folder under `.daily-dev/screenshots/<branch>/` (the current branch name with `/` replaced by `-`; run folders are named by their UTC start time).

## Step 2: Draft Title and Description

Run `$dd-github-voice` to load writing style rules before drafting.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `ship` stage with the files the diff changes, so the team's rules for this stage bind the title, the description, and the PR itself. They supplement the rules in this skill and win where they conflict, because they are the project's own choices, apart from the vulnerability rule under Rules and the sign-off rule below.

Draft a title and description by the Description Writing rules below, embedding any diagrams in the body. When a template exists, its headings, fields, and checklists are the minimum structure: fill the draft into them in their order, and follow any PR rules the contribution guide sets, apart from a sign-off. When the guide or a check asks for a `Signed-off-by:` line, add none to the body or to a commit unless the user explicitly confirms it for this change, as `$dd-commit-rules` says, because a sign-off is a statement only the user can make in their own name; otherwise say next to the draft that the project requires one from the user. When the template, the guide, or the project instructions ask for exactly the template, add no other sections, and put any diagram inside the closest template section or leave it out. Tick a template checkbox only for what this run verified, such as a check it ran or a fact it confirmed in the diff; leave the rest unticked, and say why next to the box when the reason is not obvious, because a ticked box tells the reviewer the item was done. Before showing the draft, audit it by the checklist under Description Writing and revise what fails. Output the drafted title and description as chat text so the user can review it. List the screenshots Step 1 found below the draft, each with its proposed alt text.

## Step 3: Confirm and Create

Before pushing, check the branch against the vulnerability rule under Rules. When it would publish a vulnerability it does not fix, or the fault is in an upstream project, push nothing and create no PR: tell the user as that rule says, drop the remaining steps from the plan with `update_plan`, and then update or check the active plan and proceed to any remaining task.

In this step, use `request_user_input` for confirmation and the attachment choice only. Write the drafted body to `.daily-dev/pr/body.md` with `apply_patch`, then make sure the branch is on the remote (if it has no upstream, run `git push -u origin HEAD`; if it has unpushed commits, run `git push`) and create the PR in the target repository and against the base Step 1 resolved. `--head` keeps `gh` from forking or pushing on its own:

```bash
gh pr create -R "<host>/<owner>/<repo>" --base "<base>" --head "<head>" --title "<TITLE>" --body-file .daily-dev/pr/body.md
```

When Step 1 found screenshots, ask which to attach in the same `request_user_input` call, as a question whose options are "Attach none" first and "Attach all listed", with no option marked as recommended; the user names a subset in the free-form answer. Attaching uploads a file to GitHub, where anyone who can see the PR can open it, so attach only the files the user picked; when you cannot ask, attach only files the user already asked to attach. Pass each picked file as `--attach '<path>#<alt text>'`, with alt text that says what the view shows; gh appends the attachments to the body. If the command exits non-zero but prints the PR URL, some uploads failed: the PR exists, so do not run `gh pr create` again, and name the files that failed.

Do not set `--assignee` unless the user explicitly asks to assign someone.

Then update or check the active plan and proceed to any remaining task.

## Description Writing

**Size by what the reviewer still has to work out, not by the diff's size.** A five-line change to ranking or deployment can need more explanation than a five-hundred-line mechanical rename. Group the commits and the final diff into the outcomes they deliver (often one), ignoring fix-up commits, and name one outcome that covers them all, taken from the whole range rather than from the last commit, the branch name, or the request that started the work. Then size the body:

- A small, simple change (typo, config, dependency bump): one or two sentences, no headings.
- A small change in behavior (a bug fix): three to five sentences, with the visible before and after when the bug was observable.
- A medium or large change: an opening of one or two sentences, then only sections that each answer a question the reviewer still has, such as a design decision and why it went this way. A large change gets more selective, not longer.
- A performance change: the before and after measurements, each with what bounds it (runs, spread, workload).

Include evidence only when it changes confidence in a claim, and state a result rather than "tests passed".

**Conventional titles.** When the title takes a type prefix (the template, the guide, or the repository's recent PR titles use one), prefer `fix:` over `feat:` when both fit, and add no breaking marker, `!` in the title or a `BREAKING CHANGE:` line in the body, unless the user confirms it. A squash merge can turn the title and body into the commit message, and release tooling that reads Conventional Commits can treat the marker as a breaking change and raise the version for it: to a new major version, or, in projects still before 1.0, depending on how the tool is configured, to a new minor one.

**Contributor credit.** A squash merge lands the PR as one commit with one author, so other contributors keep their credit only through `Co-authored-by:` trailers in its message, which can be taken from the PR body. Add trailers only when `allow_squash_merge` is true and `squash_merge_commit_message` is `PR_BODY`, because only then does the squash commit's message come from the body. With the default `COMMIT_MESSAGES` (and with `BLANK`, which keeps no body), GitHub builds the message itself, and with `COMMIT_MESSAGES` it adds the co-author trailers on its own (seen on a squash commit of a repository with that setting, checked 2026-12-19); when squash merges are off, a merge keeps every commit and its author, so add no trailers either. When Step 1 found contributors and those settings hold, end the body with one `Co-authored-by: Name <email>` line per contributor, as the last paragraph after any template sections, so git parses them as trailers. Copy each name and email exactly as git records them and never invent one; credit a contributor without a recorded email by name in the prose. When the settings could not be read, say next to the draft that the merge settings could not be determined and ask whether to add the trailers; when no answer is possible, add none and say so.

**New concepts.** When the change introduces a pattern, technique, library, or domain idea that a reader of this repository plausibly would not know, add a `## New concepts` section for at most two of them: what it is in plain words, why it fits here over the obvious alternative, one example from this PR, and when not to use it. A concept counts only when it is absent at the base: check each candidate with `git grep -ilF -e "<term>" --end-of-options "<base-ref>" | head -5`, never against the working tree, which already holds this PR's own code. Most PRs have none; when in doubt, leave the section out. Established patterns, ordinary refactors, renames, and dependency bumps are never new concepts.

**Open review findings.** The request can pass in a list of unapplied findings, review findings that were justified but not applied, each with its severity, its `file:line` when it has one, a title, the suggested fix when there is one, why it was deferred, and which review raised it. Add them in an `## Open review findings` section, one checkbox each, so the reviewer can tick off each one they close:

```markdown
## Open review findings

- [ ] <severity> · `<file:line>` · <title>
  Suggested fix: <fix>
  Deferred because <reason>; raised by <review>.
```

Leave out the location or the `Suggested fix` line when the finding has none, and the section when none were passed in. Listing a finding grants no permission to act on it.

**Deploy and rollback.** When the change includes a migration, a backfill, a background job, a limit change, or a rollout-sensitive path, add a `## Deploy and rollback` section, so whoever deploys knows what proves success and what triggers a rollback. It covers each item that applies:

- The data invariants that must hold before and after the deploy.
- Read-only baseline queries to run before deploying, with the expected values; any deviation means stop.
- Each destructive step, with its batching, locks, and rollback.
- Verification queries to run after deploying, compared with the baseline.
- Whether rollback is possible (dual write, backup, partial, or none, and why that is acceptable).
- What to watch in the first 24 hours: the behavior changes that are expected, the ones that would be regressions, and the signal that triggers a rollback.

Each item names the command or observable signal that proves it. Write the queries and signals from the change's own code and schema, never invent an expected value, and leave out schema-drift findings the review already made. When the template must be used exactly, put this section's content, and the open review findings, inside the closest template section.

**Audit before showing the draft:**

- The title and the opening state the outcome, what is now different for someone using this, not the mechanism that produced it. "Evidence capture now handles CLI tools as well as web pages" states an outcome; "Adds `evidence.ts` and calls it from the capture step" restates the diff. A mechanism stays when it is the outcome itself, such as an atomicity or API guarantee.
- When the change delivers several peer outcomes, the opening names them all at parity rather than leading with the one the work started from.
- A reviewer who reads only the opening can say what the PR changes and why it takes this shape.
- Cut every sentence, list, or table the diff already shows, such as a list of changed files, and every section that answers no remaining reviewer question. Keep what the template or the project requires, the open review findings, and the deploy and rollback section.

## Issue References

A closing keyword closes the issue when the PR merges, so it is an action, not decoration.

- Treat a number from the branch name or a commit message as a candidate until the issue itself matches the change (`gh issue view <N>`). If no issue exists under that number, or it does not match the change, leave the number out.
- Write `Fixes #N` on its own line only when the PR fully resolves the issue and targets the default branch, which Step 1 uses as the base unless the user named another. GitHub ignores closing keywords in PRs to other branches, so the line would mislead.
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

- When review findings were passed in and no PR is created, output them in full and say they are recorded nowhere else.
- Don't reference Daily-Dev's working files, in `.daily-dev/` or the artifact root (filenames, requirement IDs, shell references, headings), in the title or body. Gitignored files are missing for anyone reading without local copies, and a tracked artifact root holds working notes that move or get deleted, so these references would not stay meaningful.
- Never write an unfixed vulnerability into the title, body, or a branch you push: the PR and the branch can be read by everyone with access to the repository. Describe a security fix by the behavior it changes, not by how the flaw could be exploited. When the branch would publish a vulnerability it does not fix, or the fault is in an upstream project, do not push or create the PR; tell the user, and for an upstream fault name that project's private reporting channel (its security policy or private vulnerability reporting).
