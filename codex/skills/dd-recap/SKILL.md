---
name: dd-recap
description: "Recap what happened in this repository over a time window: group related commits, add pull requests when GitHub is reachable, and quote the reasons the record gives. Use when the user asks to \"catch me up\", \"what happened since Monday\", \"what did I do this week\", \"what did I work on yesterday\", \"prep me for standup\", \"recap the last few days\", or names a window and little else, such as \"since last Friday\" or \"the past 3 days\"."
---

# Recap

Report what happened in this repository over a window, from the record: commits, pull requests, and the docs that changed with them. The report is printed; it is written to a file only when the user asks for one. This skill reads git and GitHub state and changes neither.

Only when the user asks to keep the recap as a file, read the artifact root first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Step 1: Resolve the Window and Scope

Turn the window into two concrete timestamps with the user's UTC offset, `<start>` and `<end>`. Take the timezone from the system (`date +%Z`) unless the user names another. Give each bound the offset in force on that bound's own date, not today's, so a window that crosses a daylight-saving change does not shift by an hour: `date -d '<start>' +%z` with GNU date, `date -j -f '%Y-%m-%d %H:%M' '<start>' +%z` with BSD date. When the user names another timezone, run those commands and every `git log` below with `TZ=<zone>` set, which also makes `--date=iso-local` print that zone. Resolve a window given in prose ("since last Monday", "the past 3 days", "this sprint") and one given as a token (`since:monday`, `since:v2.1.0`) the same way; a ref resolves to its commit date. The end is now unless the user names one. "Since Monday" starts at 00:00 on the most recent Monday; when today is Monday, it means today, and the report says so. "Yesterday" for a standup on a Monday means the previous working day, and the report says which day it used. With no window named, use the last 7 days and say so. When a named window cannot be resolved with confidence, use the closest reading and state it; never replace a window the user named with the default.

Resolve the scope:

- **Repository:** the current one (`git rev-parse --show-toplevel`), unless the user names others.
- **Author:** the user's own work, matched by `git config user.email` (and `user.name` when commits use another address), unless the user asks for the team, everyone, or a named person.
- **Branches:** every local and remote-tracking branch, so unmerged work counts. Remote branches are as fresh as the last fetch; this skill does not fetch, so the report states when that was (`stat` of `$(git rev-parse --git-common-dir)/FETCH_HEAD`, or "never fetched").

## Step 2: Gather the Record

Collect commits in the window, newest data first, cheapest sources first:

```bash
git log --branches --remotes --no-merges --since='<start>' --until='<end>' --author='<author>' \
  --date=iso-local --format='%H%x09%ad%x09%cd%x09%an%x09%s' --stat=120,40
```

`--since` filters on the commit date, which a rebase or amend resets, so older work rebased inside the window appears; show each commit's author date (`%ad`) and mention a rebase when it is days apart from the commit date (`%cd`). The same commit reached from several branches is listed once.

For the commits that make up real work, read the body (`git show -s --format=%B <sha>`). Read the docs added or changed in the window, such as plans, specs, decision records, and changelogs (`git log --since='<start>' --until='<end>' --name-status --format=%H -- '*.md'` across the same branches, filtered to the scope), and keep only the passage that states a decision or a problem.

Add pull requests only when `gh` responds for this repository. Run, with the author as `@me` or the named login:

```bash
gh pr list --state all --author '<login>' --search 'updated:>=<start-date>' \
  --json number,title,state,isDraft,createdAt,mergedAt,headRefName,url,body --limit 100
```

On any non-zero exit, record one line, "PR evidence unavailable: <first line of the error>", and continue with git alone. Never infer PR state from branch names.

## Step 3: Group the Work

Turn the commits into work items. Group commits that belong together: the commits of one branch or pull request, a change and its fixes or review follow-ups, and commits that share a scope and touch the same area. Order the items by date of their last commit.

For each item, find the reason in the record: a commit body, the pull request description, or a doc changed with it. Quote it short and cite the source (sha, `#<number>`, or `path:line`). When the record gives no reason, write "No reason recorded" rather than inferring one.

Fold mechanical commits (version bumps, release commits, formatting, typo fixes, dependency bumps with no follow-up) into one housekeeping line with their count and kinds.

## Step 4: Print the Report

When the window holds no commits, no pull requests, and no doc changes in scope, print that explicitly, with what was checked:

```
No activity by <author> in <repo> between <start> and <end> (<timezone>). Checked: local and remote branches (last fetch <when>)<, pull requests>.
```

Otherwise, print:

```
## Recap: <start> to <end> (<timezone>)

Scope: <repo>, <author or "all authors">, branches as of the last fetch (<when>)
<N> commits in <K> work items<, <P> pull requests>

### <Work item, in plain words>
- What: <one line> (<short shas or #PR>, <dates>)
- Why: "<quoted reason>" (<source>), or No reason recorded
- Touched: <main files or areas>
- State: <merged, open, draft, or unpushed branch>

Housekeeping: <count> commits (<kinds>)
<PR evidence unavailable: <reason>>
```

For a standup, add **In flight**: open or draft pull requests and branches with unpushed commits, one line each. Keep the evidence unchanged when the user asks for a shorter or team-facing version; never attribute others' commits to the user.

When the user asked for a file, write the same report to the path they name, or to `<artifacts>/recaps/recap-<start-date>-to-<end-date>.md`, and print its path.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Read-only: no fetch, checkout, commit, or edit, apart from the report file the user asked for.
