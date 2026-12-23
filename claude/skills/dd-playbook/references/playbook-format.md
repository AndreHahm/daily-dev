# Playbook Format

## Contents

- Layout
- Rule files
- Rules
- The bar for a rule
- Retiring a rule
- Sections and linked sources
- Pointers in the instruction files

## Layout

```text
<artifacts>/playbook/
├── PLAYBOOK.md      # loading contract, sections, linked sources, generated rules table
├── common/          # applies at every stage
├── plan/            # ideas, specs, plans, ADRs, design
├── implement/       # writing and fixing code
├── test/            # test plans, smoke and exploratory testing
├── review/          # code, plan, and pull request review
├── ship/            # commits, pull requests, changelog, versioning, release
└── <section>/       # a custom section that joins one or more stages
```

The stage names are fixed: `plan`, `implement`, `test`, `review`, `ship`, plus `common`. A rule file belongs to the stage of its folder and sits directly in it, never in a subfolder. A rule that spans stages goes in `common/` or in a section that joins those stages. Create a folder only for a file that goes in it.

## Rule Files

One file covers one topic. Name it in kebab case after the topic (`api-error-handling.md`). Its frontmatter holds flat `key: value` lines:

```markdown
---
summary: How API handlers validate input and report errors
applies-to: ["src/api/**"]
level: must
status: active
---

# API Error Handling
```

- `summary`: one line for the rules table. Required.
- `applies-to`: optional list of globs relative to the repository root (`**` as a whole path segment, as in `src/**/*.py`, crosses folders, and `*` does not; a `**` inside a segment, such as `src/**.py`, draws a warning from `check`, because git reads it differently; write `*` there). Omit it when the file covers the whole repository. Each glob must match at least one tracked file.
- `level`: `must` or `should`, the default for the file's rules. Omit it for `must`.
- `status`: `active`, `proposed`, or `retired`. Omit it for `active`.
- `origin`: written by `playbook.py install` on shipped files, with a hash of the shipped text. Leave it as it is; `check` uses it to tell an untouched copy from an edited one. A shipped file without frontmatter, such as an opt-in file, carries the same record as a `<!-- dd-playbook:origin … -->` comment on its last line, and `PLAYBOOK.md` records its loading contract's hash on the `<!-- dd-playbook:contract-sha … -->` line.

## Rules

```markdown
## API-01: Validate every request parameter at the handler boundary

**Rule:** One or two imperative sentences.

**Why:** The incident, pull request, commit, or decision behind it (`#412`, `a1b2c3d`, ADR 0007), or "Stated by the team" with the date.

**Verify:**
- A plain check a reviewer or agent can mark compliant, non-compliant, or N/A

**Level:** should
```

- The heading is `## <PREFIX>-<NN>: <title>`. One file uses one prefix of capital letters, which no other file uses. Take the next number from the `prefixes` that `playbook.py index` prints; never reuse a number, even a retired one.
- `**Rule:**` and `**Verify:**` with at least one item are required, and `**Why:**` is expected. Each Verify item is observable in the work or the diff.
- `**Level:**` overrides the file's level for one rule, and `**Status:** retired` or `**Status:** proposed` sets one rule's status. Retired and proposed rules stay where they are, so a discussion that cites the ID still finds it.
- Other `##` headings (an appendix, a mapping) are allowed; only headings with an ID are rules.

## The Bar for a Rule

A rule enters the playbook as `active` only when all of these hold:

- The team stated it, or evidence backs it: an incident, a review finding the author fixed, a fix commit, a decision record, or a rule already written down in the repository.
- It is specific enough that its Verify list can be checked against the work.
- No linter, type checker, test, or CI check already enforces it. A check that enforces it makes the rule redundant.
- It does not contradict another rule in the playbook or a rule in the instruction files, `.claude/rules/`, or a linked source. When a narrow rule carves an exception out of a broad one, write the carve-out into the broad rule too.
- It governs how a stage's work is done. A fact about the project belongs in the instruction files, a procedure in a project skill, and a personal preference in the user's own instructions.

A candidate that meets every point except evidence enters as `proposed`. A candidate that fails another point stays out, and the preview says which point it failed.

## Retiring a Rule

Retire a rule when a check starts enforcing it, the code it guards is gone, the team decided against it, or the team keeps declining findings under it. Retire by setting `**Status:** retired` on the rule, or `status: retired` in the frontmatter for a whole file, and keep the text. A shipped common file is never deleted: retire the rules the team disagrees with.

## Sections and Linked Sources

A section is a folder other than a stage, with a row in the sections table of `PLAYBOOK.md`: its `joins` (the stages it loads for), its opt-in file when the team must agree to it, `enabled` (`yes`, `no`, or `undecided`; only `yes` loads), and its `mode` when it offers several. An opt-in file holds the question that turns the section on and what each answer means.

A linked source is a rule file outside the playbook, such as `CODING_STANDARDS.md`, a `.claude/rules/` file, or a docs page, listed with the stages it governs. The playbook routes to it and its owner keeps maintaining it.

`playbook.py section` and `playbook.py link` write these tables, and `index` writes the rules table; edit none of them by hand.

## Pointers in the Instruction Files

Each of `CLAUDE.md` and `AGENTS.md` at the repository root carries this section, with `<playbook>` replaced by the playbook's path from the repository root (`.daily-dev/playbook` by default):

```markdown
## Playbook

Team rules for each development stage live in `<playbook>/`. Before you plan, implement, test, review, or ship, read `<playbook>/PLAYBOOK.md` and follow its loading section for that stage.
```

`CLAUDE.md` also gets the line `@<playbook>/PLAYBOOK.md` at the end of that section, so Claude Code loads the index at the start of every session. `AGENTS.md` gets only the pointer. When `CLAUDE.md` is a link to `AGENTS.md`, write the section once, with the import line. Place the section outside any block another tool manages (marked by lines such as `<!-- NAME_START -->` and `<!-- NAME_END -->`), since that tool rewrites the block on its next sync.
