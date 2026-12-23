---
name: dd-expand-shell
description: "Expand a shell into a full implementation plan. Verifies Consumes against the current codebase, runs a fresh pattern survey, escalates open questions, and fills in concrete file references and verification. Use when the user asks to \"expand a shell\", \"expand shell\", \"fill in the shell\", \"expand the shell\", or \"concretize the shell\"."
---

# Expand Shell

Expand a shell into a full implementation plan. The shell's Context, Produces, Consumes, Covers, and high-level Implementation Steps are authoritative. Expansion adds a pattern survey, concrete references, and verification, writes the plan to `<artifacts>/plans/<shell-slug>.md`, and deletes the source shell once the plan is in place.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

Use `update_plan` to track each step:

1. Load the shell and verify consumes
2. Run `$dd-survey-patterns` skill (shell-focused)
3. Escalate the shell's open questions
4. Write the plan
5. Verify the plan against the shell
6. Present summary and gate
7. Delete the shell

## Step 1: Load the Shell and Verify Consumes

Determine which shell to expand:

1. **Explicit path** — If a file path was passed, use it
2. **Single candidate** — Glob `<artifacts>/shells/*.md` and filter to shells whose `depends_on` are all satisfied (see satisfaction check below). If exactly one match, use it
3. **Multiple candidates** — If multiple matches, use `request_user_input` to let the user choose
4. **Nothing found** — If no shells exist in `<artifacts>/shells/`, say so and stop

A `depends_on` entry is satisfied when `<artifacts>/plans/<dep-slug>.md` exists with `status: done` in its frontmatter.

Read the shell file. Parse the YAML frontmatter:

- **spec** (source spec path)
- **depends_on** (list of shell slugs that must already be implemented)

Parse these body fields:

- **Title** (from the `# Plan:` heading)
- **Context** (the why)
- **Produces** (artifacts this shell creates)
- **Consumes** (dependencies this shell requires)
- **Covers Spec Requirements** (the spec sections this shell implements)
- **Implementation Steps (High-Level)** (named tasks without file paths)
- **Open Questions** (decisions deferred to now)

Read the spec at the shell's `spec` path and collect the Design lines marked *Settled by the user* that bear on the shell's Covers. If the spec is missing, mark nothing settled and say so.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `plan` stage with the files the shell's work will touch, and again when the expansion reaches a file outside that set, so the team's rules for this stage bind the plan; they are the project's own choices, which no Daily-Dev default overrides.

Compute the shell slug from the filename (basename without `.md`). The expanded plan will be written to `<artifacts>/plans/<shell-slug>.md`.

**Verify Consumes are present in the current codebase.** For each Consumes entry:

- If marked "from existing codebase," grep or read relevant files to confirm the artifact still exists at the expected conceptual location
- If the entry references a prior shell's Produces, verify that the corresponding plan at `<artifacts>/plans/<prior-slug>.md` has `status: done` AND that the artifact is actually present in the current codebase (the prior implementation may have diverged)

If any Consumes entry fails verification, escalate via `request_user_input`:

- **Adapt the shell** — open the shell for editing, adjust the shell's Consumes/Implementation Steps to match what actually exists, then re-verify
- **Skip this shell** — leave the shell in place and stop. Tell the user to run `$dd-pick-next-shell` again or resolve the prior work.
- **Stop and investigate** — halt without edits so the user can debug

Do not proceed to Step 2 until all Consumes verify cleanly.

## Step 2: Run `$dd-survey-patterns` Skill (Shell-Focused)

Run the `$dd-survey-patterns` skill with a task description built from the shell's structural content:

```
<shell title>

Context: <shell Context>
Produces: <shell Produces, as a bulleted list>
Implementation steps: <shell Implementation Steps, numbered>
```

This scopes the survey to the shell's concern area instead of a generic sweep. Keep the returned findings in conversation context for use in Step 4.

## Step 3: Escalate the Shell's Open Questions

For each entry in the shell's `Open Questions` field, present it via `request_user_input` and collect the answer. Frame each question with enough context from the shell for the user to decide.

Do **not** escalate other questions. If you identify a new question while reading the codebase, record it in the drafted plan's Open Questions: deferred to implementation when only implementation can answer it, otherwise for the user, who sees it at Step 6.

If the shell's Open Questions field is empty or contains "None," skip this step entirely and proceed to Step 4.

## Step 4: Write the Plan

Expand the shell into a full plan using:

1. The shell's Context as the plan's Context (preserve verbatim or lightly edit)
2. The shell's high-level Implementation Steps as the skeleton, concretizing each with `file_path` references and named functions or symbols from the pattern survey
3. A Pattern Survey section with the Step 2 findings
4. A Verification section with specific test commands and expected observable results for this shell's work
5. A Context Files section listing the files an implementer needs to read in full

Create `<artifacts>/plans/` if it does not exist. Write the plan to `<artifacts>/plans/<shell-slug>.md` using this structure:

````markdown
---
status: draft
spec: <spec path from original shell frontmatter>
---

# Plan: <Task Title>

## Context

<Shell Context, preserved verbatim or lightly edited.>

## Pattern Survey

<Insert the structured findings from `$dd-survey-patterns`: Analogous Features, Reusable Utilities, Convention Anchors, Proposed Alignment. Use the same format the survey returned.>

## Key Decisions

- **<Decision>** — chosen over <the alternative(s)> because <reason>. <*Settled by the user.* when it is>

## Implementation Steps

1. **<Step 1 title>**
   - <Concrete action with `file_path` references and named functions or symbols>
2. **<Step 2 title>**
   - ...
3. ...

## Verification

- **Success cases** — <specific test command, manual smoke check, or MCP tool invocation, with its expected observable result>
- **Failure cases** — <invalid input, missing dependency, or failing operation, with the expected error and the state it leaves behind>
- **Behavioral invariants** — <properties that must always hold, such as no writes in preview mode or deterministic output>

## Scope Boundaries

- **Non-goals:** <what this work deliberately leaves out, including boundaries you inferred that the user never stated, marked as inferred>
- **Deferred to follow-up work:**
  - <Tangential work noticed while planning, or work planned for a separate PR, issue, or repository> — <where it goes or why it waits>

## Considered and Not Built

- <Guard, retry, option, or abstraction that was considered> — <why it is not built>

## Open Questions

- **Deferred to implementation:** <question only implementation can answer> — <the run, measurement, or code reading that will answer it>
- **For the user:** <conflict or decision left open> — <the options and what each costs>

## Context Files

- `<path/to/file1>` — <why it matters>
- `<path/to/file2>` — <why it matters>
````

The plan carries `spec` forward as provenance. `depends_on` and the structural contract (Produces, Consumes, Covers) are locked in at expansion and do not need to persist on the plan.

State the plan path before proceeding.

### Content Rules for the Plan

- **Implementation Steps**: Use concrete `file_path` references and named functions or symbols. Reference existing functions and utilities from the Pattern Survey instead of reinventing them. Each step describes a discrete unit of work that can be tracked independently during execution.
- **Verification**: Describe how to know the change actually works. Prefer specific test commands, named test files, or named smoke checks over vague phrases like "run the tests." Cover success cases, failure cases, and behavioral invariants; omit a group only when it does not apply. Failure cases cover the failure behavior the plan builds; a failure listed under Considered and Not Built needs no failure case. If the change has no observable behavior, say so explicitly.
- **Key Decisions**: List each decision that shapes this shell's implementation, with what it was chosen over and why. Mark a decision *Settled by the user* only when it is one of the settled spec decisions collected in Step 1, and carry its rejected alternative and reason with it; a choice made during expansion is not settled. Only evidence from the pattern survey may contradict a settled decision. When the evidence shows it is suboptimal but workable, keep it and add a conflict note to its Key Decisions line. When it shows it cannot work, stop before writing the plan, leave the shell in place, report the decision and the evidence, drop the remaining steps from the plan with `update_plan`, then update or check the active plan and proceed to any remaining task.
- **Unrequested safeguards**: Add a guard, retry, fallback, option, or abstraction the request did not ask for only when an existing contract requires it, when leaving it out causes harm that would go unnoticed until it is costly to undo (lost or corrupted data, a silently wrong result), or when adding it later is expensive (stored data, a public interface, money, security). When unsure whether leaving one out lets such harm through, build it. Something that notices the failure counts; an instruction asking a person to avoid it, or to clean up by hand afterward, does not. A second guard or recovery mode around a needed mechanism must pass this test on its own. List every other one you considered under Considered and Not Built with the reason. This rule never trims requested scope: a safeguard, or a narrow reading of the request, that would delay, gate, cap, or skip part of what was asked is not built in its place. Plan the request as asked and record the conflict under Open Questions, so the user decides the trade-off instead of finding the cut later.
- **Open Questions**: Record a question only implementation can answer (how code behaves at runtime, what a measurement shows, what a call returns) as deferred to implementation, with what will answer it, instead of planning as if it were settled. A question the codebase or docs can answer now is answered before writing, not deferred. A "For the user" entry is a question or conflict this skill has no step to ask about, such as one found after Step 3 or a survey conflict with the shell's contract; the user sees it at Step 6. Omit the section when it is empty.
- **Scope Boundaries**: Tangential work noticed while planning (an adjacent refactor, a "while we're here" cleanup, a feature nobody asked for) goes under Deferred to follow-up work, not into Implementation Steps, unless the user explicitly asked for it, and work that would add to the shell's Produces is a candidate for a new shell. Work planned for a separate PR, issue, or repository goes there too, apart from the non-goals. Write non-goals, including scope boundaries you inferred and the user never stated, as non-goals. An unrequested guard or retry is not tangential work: the unrequested-safeguards rule decides it, and Considered and Not Built records it. Omit the section when it is empty.
- **Context Files**: Curate the minimum set needed to become productive. Do not dump every file touched — only the ones that anchor understanding.
- **Scope**: Plan content describes what to build. Do not include task tracking, skill loading, or commit instructions — those are execution-wrapper concerns. Test commands belong in Verification only, not in Implementation Steps.

## Step 5: Verify the Plan Against the Shell

Re-read the shell at `<artifacts>/shells/<shell-slug>.md` and the drafted plan at `<artifacts>/plans/<shell-slug>.md`. Confirm the plan honors the shell's structural contract by checking each item below:

- **Produces** — Every artifact listed in the shell's Produces is created by at least one Implementation Step in the plan.
- **Consumes** — Every dependency listed in the shell's Consumes is referenced in the Implementation Steps, Context Files, or Pattern Survey.
- **Covers** — Every spec requirement listed in the shell's Covers is addressed by the Implementation Steps.
- **Context fidelity** — The plan's Context preserves the intent of the shell's Context (verbatim or lightly edited, not reinterpreted).
- **Scope** — The plan does not add artifacts or responsibilities beyond the shell's Produces. Scope creep belongs in a new shell, not this plan. Nor does it shrink the contract: no safeguard or narrow reading delays, gates, caps, or skips part of a Produces or Covers entry. Such a conflict is planned as the shell states it and recorded under Open Questions.

If every item passes, proceed to Step 6. If any item fails, revise the plan to close the gap and re-verify before proceeding. Do not delete the shell while any check is failing.

## Step 6: Present Summary and Gate

Present a brief summary of the expanded plan: the essence of what it builds and the key decisions behind it, short enough to read at a glance so the user does not have to read the full plan file. When the plan delivers user-facing value, also present a short list of user stories capturing what someone gains from it. Skip the stories for changes with no user-facing gain, such as internal refactors or infrastructure work. Fit both to the plan rather than a fixed template. Then list each "For the user" entry under the plan's Open Questions, so the user sees what stays open before approving.

Then use `request_user_input` to offer two paths:

- **Approve** (Recommended) — the plan is final; proceed to delete the shell.
- **Revise** — the user describes what to change. Apply the edits to the plan file while keeping the shell's structural contract intact, re-verify against the shell as in Step 5, then re-summarize and re-present.

Do not delete the shell until the user approves.

## Step 7: Delete the Shell

Delete the source shell at `<artifacts>/shells/<shell-slug>.md`. The plan is now the authoritative artifact for this work.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never proceed past Step 1 if Consumes verification fails.
- The shell's structural contract (Produces, Consumes, Covers) is authoritative. If the pattern survey reveals conflicts, record them under the plan's Open Questions for the user rather than altering the contract.
- The plan file is the only output. Do not write code, scaffolding, or other project files.
- Delete the source shell only after the plan file has been written successfully, Step 5 verification has passed, and the user has approved the plan at Step 6. Never delete before.
- Do not run `$dd-review-plan` or any review skills here.
- Do not embed task tracking, skill loading, or `$dd-finalize` invocation in the plan file.
