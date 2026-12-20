# Review Docs

## What Each File Holds

Each file has a different reader, so a rule in the wrong file is either missed or loaded where nobody needs it.

- **`CODING_STANDARDS.md`** holds the rules code in this repository follows: defect classes an author must avoid while writing and a reviewer can see in a diff. Rules are grouped by area. A subdirectory with its own agent-instructions file may have its own `CODING_STANDARDS.md`, which adds rules for its subtree. The file ends with a short "Maintaining this file" section that states the bar for a rule.
- **`REVIEW.md`** holds how review behaves here: what each severity means in this repository, what not to flag, and the evidence a finding needs. Its first line after the title is `@CODING_STANDARDS.md` on a line of its own, so Claude Code Review (the GitHub review app), which reads `REVIEW.md` but not the standards file, gets the rules too.
- **The agent-instructions file nearest each review doc** (`CLAUDE.md` or `AGENTS.md`; when one `@`-includes the other, the one with the content) keeps commands, setup, permissions, and process. For that review doc it carries one pointer line saying what the file is and when to read it: before writing or reviewing code, and to update it when a change establishes or retires a rule.

Commands, setup, and anything a linter, type checker, or CI check enforces belong in none of the review docs.

When the repository uses another AI code reviewer that reads a file of its own, that file gets a pointer to the review docs, never a copy of the rules. A reviewer counts as used when its comments appear in the pull request history or its file already exists in the repository.

## The Bar for a Rule

A defect class enters `CODING_STANDARDS.md` only when it could recur elsewhere in the code, no check covers it, and the team has shown it enforces it: in a review finding the author fixed, a fix commit, a cleanup that removed it across the codebase, or a rule the team already wrote down in an agent-instructions or AI reviewer file. State the class as a condition in a few sentences that stay true without naming volatile numbers or symbols. No two rules may prescribe different things for the same line: when a narrow rule carves an exception out of a broad one, write the carve-out into the broad rule too.

A category enters `REVIEW.md`'s "What not to flag" only when the team declined findings of that kind in at least three pull requests. A severity definition enters only when the history shows what this team treats as urgent.

## When a Rule Retires

Retire a rule when a check starts enforcing it, the code it guards is gone, or the team declined findings under it in at least three pull requests.

## Skeletons

`CODING_STANDARDS.md`:

```markdown
# Coding Standards

<One sentence: the rules code in this repository follows, drawn from its review history.>

## <Area>

- **<Rule name>.** <The defect class as a condition, and why it matters here.>

## Maintaining This File

A rule belongs here only when it could recur, no lint, type, or CI check covers it, and the team has shown it enforces it: a review finding the author fixed, a fix commit, a codebase-wide cleanup, or a rule already written down. Retire a rule when a check starts enforcing it, the code it guards is gone, or the team keeps declining findings under it.
```

`REVIEW.md`:

```markdown
# Review Policy

@CODING_STANDARDS.md

<One sentence: this file holds the repository's review policy.>

## Severity

- **<Level>:** <what it means in this repository>

## What Not to Flag

- <Category> — <why the team declines it>
```

Leave out a section the history does not support, and keep the title, the `@CODING_STANDARDS.md` line, and the opening sentence even when every section is empty.
