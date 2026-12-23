---
name: dd-create-issues
description: "File findings as GitHub issues: gather them from an audit, the improvements backlog, a suggested-features list, or the conversation, check each against existing issues, draft the issues, and create the ones the user confirms. Use when the user asks to \"create issues\", \"file issues\", \"open issues for these findings\", \"turn the audit into issues\", \"file the backlog as issues\", or \"create GitHub issues\"."
---

# Create Issues

Turn findings into GitHub issues for the current repository. Issues are visible to everyone with access to the repository, so nothing is created without the user's confirmation, and drafts never contain secrets, credentials, or details from outside the repository.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

Optional: the invocation input (the text after the skill name, from the user or a calling skill) names the source (a file path, "audit", "improvements", or "suggested features") or selects findings.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Gather findings
2. Check for existing issues
3. Run `$dd-github-voice` skill
4. Draft issues
5. Confirm
6. Create issues
7. Report

## Step 1: Gather Findings

Take the findings from the first source that applies:

1. The source or findings named in the invocation input
2. Findings in the conversation, such as review results or an analysis the user just discussed
3. The local working files: `<artifacts>/audit.md`, `<artifacts>/improvements.md`, and a suggested-features list in the conversation or in `<artifacts>/`. When more than one exists, use `request_user_input` to ask which to file.

For each finding, note its summary, evidence (file paths, symbols, observations), suggested direction, and where it came from. Set aside any finding that describes an unfixed vulnerability: it is not filed, because an issue shows the flaw to everyone who can read the repository before a fix exists. Step 7 lists it for the user instead, with the advice to build the fix locally and describe it by the behavior it changes, not by the exploit; when the fault is in an upstream project, name that project's private reporting channel (its security policy or private vulnerability reporting). If no findings remain to file, tell the user, with any vulnerabilities set aside and their next steps, call `update_plan` with a shortened step list that omits the remaining steps, and skip to the continuation line at the end of Step 7.

## Step 2: Check for Existing Issues

Confirm the repository with `gh repo view --json nameWithOwner,visibility`. For each finding, search open and closed issues with at least two phrasings: the finding's own distinctive keywords, and the words a reporter who ran into the problem would use, such as the symptom they saw rather than its cause. One phrasing misses an issue that describes the same problem in other words.

```bash
gh issue list --state all --search "<phrasing>" --json number,title,state,stateReason,url --limit 5
```

Read each hit (`gh issue view <number> --json title,body,state,stateReason,url`) before classing the finding by it, because a title alone does not show what an issue covers. For a closed issue, `stateReason` is `COMPLETED`, `NOT_PLANNED`, or `DUPLICATE` (gh 2.106.1, checked 2026-12-20); treat a closed issue without one as completed, and class a `DUPLICATE` hit by the issue it duplicates. `gh issue view --json` has no field for that issue, so read it through GraphQL, with `<owner>/<repo>` from the `nameWithOwner` above:

```bash
gh api graphql -f owner='<owner>' -f repo='<repo>' -F n=<number> -f query='
query($owner: String!, $repo: String!, $n: Int!) {
  repository(owner: $owner, name: $repo) {
    issue(number: $n) { duplicateOf { number url state stateReason } }
  }
}' --jq '.data.repository.issue.duplicateOf'
```

When it prints `null`, read the closing comments for the issue they name (gh 2.106.1, checked 2026-12-20). Classify each finding as:

- **New:** no issue covers it.
- **Duplicate:** an open issue already covers it.
- **Declined:** an issue closed as `NOT_PLANNED` covers it, whatever its wording, when filing the finding would ask for the same change. The maintainers already refused it, and that refusal stands for this run and later ones, so it is not filed again.
- **Regression:** an issue closed as completed covers it and the evidence shows the problem is back. It is filed as a new issue that links the old one.
- **Resolved:** an issue closed as completed covers it and the evidence shows it is still fixed.
- **Related:** an issue touches it without covering it; link it in the draft.

## Step 3: Run `$dd-github-voice` Skill

Run the `$dd-github-voice` skill to load the writing style for GitHub text.

## Step 4: Draft Issues

For each new finding and each regression, draft:

- **Title:** the problem or the change, in a short imperative or descriptive phrase
- **Body:** what is wrong or missing and why it matters, the evidence with repository-relative file paths, a suggested direction, and links to related issues; for a regression, a link to the earlier issue and a note that it was fixed and the problem is back
- **Labels:** only labels that already exist in the repository (`gh label list --json name --limit 100`); leave them out when none fit

Leave out local working-file paths under `.daily-dev/` or `<artifacts>/` and anything that identifies the user's other projects. Write each body to `<artifacts>/issues/<slug>.md` with `apply_patch`.

## Step 5: Confirm

Output the drafts as text, followed by the duplicate, declined, and resolved findings with their issue links. Mention whether the repository is public. Then use `request_user_input` to ask what to create, with **Create all new issues** (Recommended), **Choose per issue**, and **Create none** as options. For **Choose per issue**, ask about each draft in turn, offering create, edit, and skip. If the user creates none, call `update_plan` with a shortened step list that omits the remaining steps and skip to the continuation line at the end of Step 7.

## Step 6: Create Issues

Create each confirmed issue:

```bash
gh issue create --title "<title>" --body-file <artifacts>/issues/<slug>.md [--label "<label>"]
```

If a finding came from an entry in `<artifacts>/improvements.md`, add the issue URL to that entry so it is not filed twice.

## Step 7: Report

List the created issues with their URLs, the findings skipped as duplicates or resolved with their existing issues, the findings skipped as declined with the earlier issue and that its maintainers closed it as not planned, the drafts the user declined, and the unfixed vulnerabilities Step 1 set aside, each with its next step.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never create, edit, or close an issue without the user's confirmation in Step 5.
- Never file an unfixed vulnerability as an issue or a comment.
- Never comment on or change existing issues; link them in the report instead.
- Never put secrets, credentials, personal data, or local paths outside the repository into an issue.
