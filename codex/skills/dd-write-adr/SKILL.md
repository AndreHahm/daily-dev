---
name: dd-write-adr
description: "Write a numbered Architecture Decision Record for one durable technical decision to `<artifacts>/adr/NNNN-<slug>.md`, or continue a numbered series the repository already keeps, with its context, drivers, considered options, decision, and consequences, keep the ADR index, and change an existing record's status when it is accepted, deprecated, or superseded. Use when the user asks to \"write an ADR\", \"record this decision\", \"log this decision\", \"document the architecture decision\", \"create a decision record\", \"accept ADR N\", \"deprecate ADR N\", or \"supersede ADR N\"."
---

# Write ADR

Record one decision as a numbered ADR and keep the index in step.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

Use `request_user_input` for each question below when it is available in the current mode, and otherwise ask the user directly. When you cannot ask, as in a sub-agent, take at each question the choice its step names for a sub-agent, and say so.

When the request only changes an existing record's status to `accepted` or `deprecated`, find the record and its series as Step 2 describes, read it in full, change only its status, update its index row as Step 5 describes, and skip Steps 1, 3, and 4. When it accepts a record that supersedes others, mark each of them superseded as Step 5 describes for an accepted record.

## Step 1: Gather the Decision

Take the decision from the invocation input (the text after the skill name, from the user or a calling skill), the conversation, and any plan, spec, or bake-off decision record passed in or named in this session; read each such file in full. Collect:

- **Title**: the decision as a short noun phrase, such as "Event store for order history".
- **Context**: the problem, the forces and constraints behind it, and what made a decision necessary now.
- **Decision drivers**: the qualities and constraints that decided between the options.
- **Considered options**: only the options someone weighed, each with its pros and cons; when only one was weighed, say so.
- **Decision**: what was chosen and the reasons that decided it.
- **Consequences**: what gets easier, what gets harder, and the follow-up work the decision creates.
- **Status**: `accepted` when the decision has been made, `proposed` when it still awaits one.

A record holds one decision. When the input holds several durable decisions, list them as text and use `request_user_input` to choose which to record; a sub-agent records each as its own ADR with status `proposed`. When a field cannot be filled from these sources, leave it for the draft to name as open, rather than inventing content.

## Step 2: Find the Series and Number the Record

Look for numbered decision records the repository already keeps outside `<artifacts>/adr/`, such as under `docs/adr/` or `doc/architecture/decisions/`. When one exists, name its folder and use `request_user_input` to choose between continuing that series there (Recommended) and starting one in `<artifacts>/adr/`; a sub-agent uses `<artifacts>/adr/` and names the other folder in its report. Below, the ADR folder is the one chosen, and the index is its `README.md`. When continuing an existing series, follow its file naming, number width, template, status format, and index file; the naming, template, and index below apply to a new series.

List the ADR folder for files named `NNNN-<slug>.md`. The new number is one above the highest, padded to four digits, starting at `0001`. The slug is the title in lowercase kebab case.

When the decision replaces earlier ADRs, or the request names one to supersede, read each of them in full and note its number and file name.

## Step 3: Draft the Record

Get today's date with `date +%Y-%m-%d`. Draft the record from this template, filling every section from Step 1:

```markdown
# NNNN. <Title>

- **Status:** <proposed | accepted>
- **Date:** <YYYY-MM-DD>
- **Supersedes:** <[NNNN](NNNN-<slug>.md), ...>

## Context

<problem, forces, and constraints>

## Decision Drivers

- <driver>

## Considered Options

### <Option>

- **Pros:** <...>
- **Cons:** <...>

## Decision

<the chosen option and the reasons that decided it>

## Consequences

- **Positive:** <...>
- **Negative:** <...>
- **Follow-ups:** <...>
```

List one **Supersedes** link per record it replaces, and drop the line when it replaces nothing. Write for a reader who joins the project later: name the systems and constraints, not the conversation that produced the decision. Keep secrets, credentials, and personal data out, because the record may be committed.

## Step 4: Confirm the Record

Output the draft as text, with each open field named. Then use `request_user_input` with these options:

- **Write it** (Recommended): write the record with the status shown.
- **Write as proposed**: write it with status `proposed`. Offer this only when the draft's status is `accepted`.
- **Revise**: the user says what to change; apply it, output the draft again, and ask again.

A sub-agent writes the record with status `proposed`.

## Step 5: Write the Record and the Index

Write the record to `<ADR folder>/NNNN-<slug>.md`.

When the new record is `accepted` and supersedes earlier ADRs, change only each earlier record's **Status** line to `superseded by [NNNN](NNNN-<slug>.md)`, and leave the rest of it as written: an accepted record keeps its content, and a changed decision gets a new record. When the new record is `proposed`, leave the earlier records unchanged; they are marked superseded when it is accepted.

Then update the index, creating it when missing, keeping any text outside its table as written. The table holds one row per record in number order:

```markdown
# Architecture Decision Records

| ADR | Title | Status | Date |
|---|---|---|---|
| [NNNN](NNNN-<slug>.md) | <Title> | <status> | <YYYY-MM-DD> |
```

Add the new record's row, and update the status of each record this run changed. Leave committing the files to the user.

Report the path of each record this run wrote or changed, each record it superseded, and each open field. Then update or check the active plan and proceed to any remaining task.
