---
name: dd-draft-plan
description: "Produce an implementation plan at .daily-dev/plans/<slug>.md. Use when the user asks to \"draft a plan\", \"draft the plan\", \"write an implementation plan\", \"plan this change\", \"create an implementation plan\", or needs a first-draft plan file before refinement."
---

# Draft Plan

Produce an implementation plan at `<artifacts>/plans/<slug>.md`. Capture the task, survey patterns, escalate decisions, discuss, and draft.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

Use `update_plan` to track each step:

1. Capture the task and pick a slug
2. Run `$dd-survey-patterns` skill
3. Consult task-specific skills and docs
4. Escalate product decisions
5. Deep-dive discussion and scope check
6. Draft and write the plan file
7. Present summary and finalize

## Step 1: Capture the Task and Pick a Slug

Absorb the user's request without interrupting. Restate the goal in one or two sentences and confirm.

Generate a slug for the plan file from the task title:

- Lowercase
- Replace non-alphanumeric characters with hyphens
- Collapse consecutive hyphens
- Trim leading and trailing hyphens
- Truncate to 40 characters at a word boundary

Example: "Add request caching to the API client" → `add-request-caching-to-the-api-client`.

If `<artifacts>/plans/<slug>.md` already exists, append `-2`, `-3`, etc. until the path is free. Do not overwrite.

The user may pass an explicit slug or path in their request (e.g., "draft plan as `auth-rewrite`"). If so, honor it. If `<artifacts>/plans/<slug>.md` exists in that case, use `request_user_input` to ask whether to overwrite, append a numeric suffix, or pick a different slug.

State the chosen slug and the resulting plan path before continuing.

### Spec-Derived Input

If the task references an existing spec at `<artifacts>/specs/<slug>.md` (when a spec path is passed as input), treat the spec as the source of truth for product decisions and discussion areas. Read the spec, then:

- In Step 4, skip escalation for any product decision the spec resolves. Only escalate questions the spec did not answer.
- In Step 5, skip deep-dive areas the spec covers. Only discuss areas the spec did not address.
- Forward the spec's slug as the plan slug so the plan and spec share a slug. If `<artifacts>/plans/<spec-slug>.md` already exists, do not auto-suffix (that would break the shared-slug invariant). Use `request_user_input` to ask whether to overwrite or pick a different slug, mirroring Step 1's explicit-slug collision handling. Whatever slug the plan ends up with, open its Context with `Drafted from <spec path>.` so a review finds the spec even when the slugs differ.
- Before the Step 5 Scope Check, confirm every spec requirement (each `R<N>`) will be planned by an Implementation Step or explicitly deferred. A deferral the spec does not already make is a scope cut, so name it in the call-outs. In Step 6, list each deferral under Scope Boundaries as Deferred to follow-up work, with its `R<N>` and the reason, marked *Confirmed by the user* once the Scope Check confirm covers it. A requirement that silently drops out surfaces only after implementation.
- Carry each decision the spec marks *Settled by the user* into Key Decisions with that label, its rejected alternative, and its reason. Research may contradict one only with evidence. When the evidence shows it is suboptimal but workable, keep it and add a conflict note to its Key Decisions line. When the evidence shows it cannot work, stop before drafting, report the decision and the evidence, drop the remaining steps from the plan with `update_plan`, then update or check the active plan and proceed to any remaining task.

A question is resolved by the spec only when the spec makes a definitive statement that answers it. Mentions without a chosen direction, open questions in the spec, and deferred decisions do not count as resolved; escalate those normally.

Step 2 (pattern survey) and Step 3 (consult skills and docs) still run in full. The spec describes what; `$dd-draft-plan` still surveys how.

## Step 2: Run `$dd-survey-patterns` Skill

Run the `$dd-survey-patterns` skill with the confirmed task description. Keep the returned findings in conversation context for use in Steps 5 and 6.

## Step 3: Consult Task-Specific Skills and Docs

Ground library and framework choices in current reality before escalating decisions.

1. **Use the resources the user named.** A CLI, MCP server, URL, file, or artifact the user named is a required input, not a suggestion. Look for it (`command -v`, read, fetch) before concluding it is unavailable, and use it in place of a generic alternative. When one is missing or fails, say so and use `request_user_input` to offer **Fix it or point me to it** (Recommended), **Use <the alternative you would use>**, or **Stop**; when you cannot ask, stop and report what is missing. Never substitute silently, because the user would believe the plan rests on the source they chose.
2. **Read the project's direction and vocabulary.** Read `STRATEGY.md` at the repository root, falling back to `PRODUCT.md` or `VISION.md` only when it is absent or lacks what is needed. Take its purpose, positioning, active tracks, and stated boundaries or non-goals by meaning, since heading names vary. A plan decision that pulls away from the active tracks or the positioning, or that lands inside a stated boundary or non-goal, goes to the user as a Step 4 decision. When `CONCEPTS.md` exists at the root, plan with its canonical names for domain entities, named processes, and status concepts, not with synonyms.
3. **Scan for matching skills.** Compare the task description against available skill trigger descriptions. For each unambiguous match, run the skill by reading and following the installed skill instructions. This loads decision-level guidance (idiomatic patterns, known pitfalls, version constraints) before product decisions are made. If unsure, do not load. When the plan will write or change code, tests, dependency manifests, build configuration, shell scripts, or CI workflows, also run the `$dd-dev-standards` skill, so the Verification section names the project's own checks, and the standard's checks only for the gates the plan adds. Anything the standard would name in its final report, such as a gate it leaves missing or a version it could not verify, goes under Scope Boundaries or Open Questions. When the repository, the spec, or the request settles the JavaScript profile, use that answer; when none does, the open profile choice becomes a Step 4 decision.
4. **Look up library docs.** For libraries or frameworks the task clearly depends on, query documentation MCP tools (or WebSearch as a fallback) when the decision hinges on current library state such as whether a feature exists, which versions support it, or whether an API has been deprecated.
5. **Run requested external research.** When the user asks for prior art, competitors, alternatives, or best practices, that research is required and runs here with the web search or fetch tools, even when local patterns look sufficient. Without such tools, say so and state in the plan's Context that the research did not run and which conclusions rest on assumption, rather than answering from memory as if researched. Put each finding where it changed a decision, such as a Key Decision's reason, not in a separate summary.
6. **Research unprompted when local evidence is thin.** Even without a request, research outside the repository before fixing a decision when the topic is high-risk (security, payments, privacy, external APIs, migrations, compliance); the codebase has fewer than 3 direct examples of the needed pattern; local patterns exist only for an adjacent domain, in which case frame the query around that gap; the relevant technology layer is absent or thin; or the plan rests on an unsettled outside choice, such as which library or provider, that materially shapes it with no local or team choice behind it. Skip it when strong, recent, direct local examples exist or the user already knows the shape. Before recommending an outside API, OAuth flow, SDK, or third-party service, check its official docs or changelog for a deprecation, sunset, or breaking-change notice and the version the project pins, report what you found, and never recommend a deprecated one.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `plan` stage with the files the plan will touch, and again when the plan reaches a file outside that set, so the team's rules for this stage bind the plan; they are the project's own choices, which no Daily-Dev default overrides. Also note which `implement` and `test` rules that loading section selects for those files, by ID and rule file, for the plan's Verification and Context Files (Step 6).

A query to an outside service carries only public, subject-level terms: never put source fragments, private identifiers, internal hostnames, customer names, file paths, credentials, or secrets from the project into it, because the query leaves the machine and the provider logs it. When a documentation lookup is unavailable, continue from the local evidence, say the check did not run, and never invent a source.

Keep findings at the decision level: what a library can do, which approach is idiomatic, which version to target. Do not embed specific API signatures or code snippets into the plan. Those belong at execution time, where the same skills are re-loaded.

## Step 4: Escalate Product Decisions

Identify product or design decisions the user's request did not resolve. Escalate these via `request_user_input` before drafting steps.

**Escalate when:**

- A plan step requires choosing between user-facing behaviors the request did not specify (opt-in vs opt-out, strict vs lenient, sync vs async)
- The plan assumes product requirements that were not stated
- Design trade-offs affect UX or product direction rather than technical implementation
- Multiple valid approaches exist and the choice is a matter of product preference, not technical merit
- The plan would introduce a pattern not yet established in this codebase, or follow one sourced from outside it

**Do not escalate** technical decisions the agent can make autonomously: which data structure, which existing pattern to follow, internal implementation approach. The boundary is product intent.

Present each decision as a concise trade-off with options. Mark the strongest option "(Recommended)" and place it first. Draft plan steps that depend on these decisions only after the user responds.

Use `request_user_input` to offer **Run `$dd-bakeoff`** (Recommended) or **Keep going here** for a technical choice only when it is consequential and still open, its alternatives need development before they can be compared, and reversing it later is costly. Stay on the ordinary path, and say why, when the choice is settled, the alternatives are already concrete enough to judge, the budget does not fit a competition, or the user said to just pick; prefer a discriminating probe when one can settle the choice. On accept, run `$dd-bakeoff` with the choice, the goal, the constraints and settled decisions, and the pattern-survey findings; its result never overrides a settled decision or the user's scope. On decline, continue and do not offer again for that choice.

When a user-facing decision here is about how something looks or behaves, would be expensive to unravel, and cannot be settled by discussion or a cheap sketch, use `request_user_input` to offer **Prototype it** (Recommended) or **Keep going here**. On accept, run `$dd-prototype` with the named question, the surface, the hard constraints, and the plan path from Step 1 (not written yet), and build nothing here. On return, carry each decision from its `decisions.md` into the discussion, as *Settled by the user* only when the user picked the winner, continue with this step, and ignore its suggested next step. On decline, continue and do not offer again unless the decision changes.

## Step 5: Deep-Dive Discussion

Interview the user relentlessly about every aspect of the implementation shape until you reach shared understanding. Use `request_user_input`, one question at a time. Use the pattern survey findings to frame choices. Cover whichever of these matter for the task. Do not present a rigid checklist:

| Area | What to explore |
|---|---|
| **Reuse vs new** | Which survey findings should the new work build on? Which should it deliberately not follow, and why? |
| **File placement** | Where do new files live? Which existing files are modified? |
| **Data flow** | How does data move through the change? Any new boundaries or contracts? |
| **Edge cases** | Which failures and edge states the change's users will actually meet, and who notices when one happens; handling follows the unrequested-safeguards rule in Step 6 |
| **Tests** | Which existing test patterns apply? Where do new tests live? |
| **Scope cut** | Anything to explicitly defer? |

### Discussion Guidelines

- If a question can be answered by exploring the codebase, explore the codebase instead.
- Make recommendations with reasoning, not just questions. Be a collaborator, not an interviewer.
- Walk down each branch of the design tree, resolving dependencies between decisions one-by-one.
- When the user says "you decide," make the call and explain why.
- Probe short answers before moving on.
- When the shape is clear or the user signals readiness, run the Scope Check.

### Scope Check

Before writing anything, play the scope back in your own words, as what you understood rather than the user's answers read back:

- **The problem**: one or two sentences on who has it, what it costs them now, and what is true once it is solved. When the user never said why, give the reason you inferred so they can correct it.
- **What we're building**: one to three sentences on the shape that emerged.
- **Call-outs**: one-sentence bullets for what the user has not yet seen stated: bets you made without asking, deferrals the user did not make explicitly, and consequences of combining their answers that they are unlikely to have tracked.

Include only what would change the plan if it were wrong. Leave out file paths, names, and mechanical choices with no real alternative, and omit an empty section. Before playing the scope back, escalate any product decision still open under Step 4's criteria, so the call-outs carry only the remaining bets and no open question sits beside them.

Read the setting first: run `.daily-dev/bin/dd-config get draftPlan.confirmScope` from the repository root, using `draftPlan.confirmScope` (default `true`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the default; if it exits 1, use the default and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Then, unless `draftPlan.confirmScope` is `false`, use `request_user_input` to offer **Confirm and write the plan** (Recommended) or **Change something**. A change is not a confirmation: fold it in and play the scope back again. Write the plan file only after an explicit confirm.

When it is `false`, play the scope back all the same, continue to Step 6 without waiting, and say in one line that settings skipped the confirmation. The plan's Context then ends with `Scope confirmation skipped by the draftPlan.confirmScope setting.`, and no deferral is marked *Confirmed by the user* on the strength of the skipped wait. The setting skips only this wait; every other question and gate in this skill, Step 7's approval included, still runs.

## Step 6: Draft and Write the Plan File

Synthesize the task description, pattern survey findings, consulted skill and doc context, resolved product decisions, and deep-dive discussion outcomes into a complete plan document.

Create `<artifacts>/plans/` if it does not exist. Write the plan to `<artifacts>/plans/<slug>.md` using the slug picked in Step 1 (or the override path from Step 1) using this structure:

````markdown
---
status: draft
---

# Plan: <Task Title>

## Context

<Why this change is being made — the problem or need it addresses, what prompted it, the intended outcome. One or two paragraphs.>

## Pattern Survey

<Insert the structured findings from `$dd-survey-patterns`: Analogous Features, Reusable Utilities, Convention Anchors, Proposed Alignment. Use the same format the survey returned.>

## Key Decisions

- **<Decision>** — chosen over <the alternative(s)> because <reason>. <*Settled by the user.* when it is>

## Implementation Steps

1. **<Step 1 title>**
   - <Concrete action with `file_path` references and named functions or symbols>
   - <Another action>
2. **<Step 2 title>**
   - ...
3. ...

## Verification

How to verify the change works end-to-end after implementation:

- **Success cases** — <specific test command, manual smoke check, or MCP tool invocation, with its expected observable result>
- **Failure cases** — <invalid input, missing dependency, or failing operation, with the expected error and the state it leaves behind>
- **Behavioral invariants** — <properties that must always hold, such as no writes in preview mode or deterministic output>
- **Playbook rules** — <IDs of the `implement` and `test` rules the change will meet>

## Scope Boundaries

- **Non-goals:** <what this work deliberately leaves out, including boundaries you inferred that the user never stated, marked as inferred>
- **Deferred to follow-up work:**
  - <Tangential work noticed while planning, work planned for a separate PR, issue, or repository, or a deferred spec requirement with its `R<N>`> — <where it goes or why it waits; *Confirmed by the user* for a confirmed deferral>

## Considered and Not Built

- <Guard, retry, option, or abstraction that was considered> — <why it is not built>

## Open Questions

- **Deferred to implementation:** <question only implementation can answer> — <the run, measurement, or code reading that will answer it>
- **For the user:** <conflict or decision left open> — <the options and what each costs>

## Context Files

Files to read in full before starting implementation:

- `<path/to/file1>` — <why it matters>
- `<path/to/file2>` — <why it matters>
- ...
````

### Content Rules for the Plan

- **Context**: State the objective as the outcome, what is true for users or operators afterwards, phrased so it would still read as the goal under a different implementation. If a reader who does not know the changed component's internals could not tell whether it was met, it is stated at the wrong level, and the objective is whatever depended on that component. When the request supplies an approach ("move X to Y"), record it on its own line as the means, and take the objective from the dialogue or the project's stated problem.
- **Implementation Steps**: Use concrete `file_path` references and named functions or symbols. Reference existing functions and utilities from the Pattern Survey instead of reinventing them. Each step describes a discrete unit of work that can be tracked independently during execution.
- **Verification**: Describe how to know the change actually works. Prefer specific test commands, named test files, or named smoke checks over vague phrases like "run the tests." Cover success cases, failure cases, and behavioral invariants; omit a group only when it does not apply. Failure cases cover the failure behavior the plan builds; a failure listed under Considered and Not Built needs no failure case. If the change has no observable behavior, say so explicitly. When Step 3 noted playbook rules, cite on the **Playbook rules** line the IDs of the `implement` and `test` rules the change will meet; omit the line when the project has no playbook.
- **Key Decisions**: List each decision that shapes the implementation, with what it was chosen over and why. Mark a decision *Settled by the user* only when the user made it with the trade-off in view, by choosing between shown options or approving a proposal shown with its trade-off, in Step 4 or Step 5, or when the source spec marks it settled. A proposal of yours that the user did not object to, a call the user left to you ("you decide"), or a directive nobody examined is not settled.
- **Unrequested safeguards**: Add a guard, retry, fallback, option, or abstraction the request did not ask for only when an existing contract requires it, when leaving it out causes harm that would go unnoticed until it is costly to undo (lost or corrupted data, a silently wrong result), or when adding it later is expensive (stored data, a public interface, money, security). When unsure whether leaving one out lets such harm through, build it. Something that notices the failure counts; an instruction asking a person to avoid it, or to clean up by hand afterward, does not. A second guard or recovery mode around a needed mechanism must pass this test on its own. List every other one you considered under Considered and Not Built with the reason. This rule never trims requested scope: a safeguard, or a narrow reading of the request, that would delay, gate, cap, or skip part of what was asked is not built in its place. Plan the request as asked and put the conflict to the user as a Step 4 decision, recording it under Open Questions only when the user leaves it open, so the user decides the trade-off instead of finding the cut later.
- **Open Questions**: Record a question only implementation can answer (how code behaves at runtime, what a measurement shows, what a call returns) as deferred to implementation, with what will answer it, instead of planning as if it were settled. A question the codebase, docs, or user can answer now is answered before writing, not deferred. A "For the user" entry is a conflict or decision the user chose to leave open when asked, with the options and what each costs. Omit the section when it is empty.
- **Scope Boundaries**: Tangential work noticed while planning (an adjacent refactor, a "while we're here" cleanup, a feature nobody asked for) goes under Deferred to follow-up work, not into Implementation Steps, unless the user explicitly asked for it. Work planned for a separate PR, issue, or repository, and a spec requirement deferred under Spec-Derived Input with its `R<N>`, go there too, apart from the non-goals. Write non-goals, including scope boundaries you inferred and the user never stated, as non-goals. An unrequested guard or retry is not tangential work: the unrequested-safeguards rule decides it, and Considered and Not Built records it. Omit the section when it is empty.
- **Context Files**: Curate the minimum set needed to become productive. Do not dump every file touched — only the ones that anchor understanding. When Step 3 noted playbook rules, also list the playbook's `PLAYBOOK.md` and each `implement` and `test` rule file it selected, by their paths from the repository root, so the plan's implementer loads them.
- **Scope**: Plan content describes what to build. Do not embed task tracking, skill loading, `$dd-finalize` invocation, or commit instructions in the plan content — those are execution-wrapper concerns. Test commands belong in Verification only, not in Implementation Steps.

## Step 7: Present Summary and Finalize

Present a brief summary of the drafted plan: the essence of what it builds and the key decisions behind it, short enough to read at a glance so the user does not have to read the full plan file. When the plan delivers user-facing value, also present a short list of user stories capturing what someone gains from it. Skip the stories for changes with no user-facing gain, such as internal refactors or infrastructure work. Fit both to the plan rather than a fixed template. Then list each "For the user" entry under the plan's Open Questions, so the user sees what stays open before approving. When a Key Decision is durable, hard to reverse or one that later work builds on, say that `$dd-write-adr` can record it.

Then use `request_user_input` to offer two paths:

- **Approve** (Recommended) — the plan is final.
- **Revise** — the user describes what to change. Apply the edits to the plan file, then re-summarize and re-present.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never skip the pattern survey.
- Never skip decision escalation for questions left unanswered. When entering from a Spec-Derived Input, questions the spec already resolves are considered answered and may be skipped.
- The plan file is the only output, apart from what a delegated `$dd-prototype` or `$dd-bakeoff` run writes in its own run directory or records in the document this skill passed it. Do not write code, scaffolding, or other project files.
- Do not run `$dd-review-plan` or any review skills here.
- To draft on a stronger model, start this session on it (`codex -m <model>`, or `model` in `config.toml`), and set `subagents.codex.model` with `$dd-config` so `$dd-review-plan` uses it too. A sub-agent cannot do the drafting for you: it sees only the brief it is given, not this discussion.
