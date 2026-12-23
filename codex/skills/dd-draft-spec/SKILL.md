---
name: dd-draft-spec
description: "Guide a collaborative discussion that produces a specification document at .daily-dev/specs/<slug>.md. Use when the user asks to \"draft a spec\", \"create a spec\", \"write a spec\", \"discuss a project plan\", \"spec out a project\", \"design a system\", \"let's plan this project\", \"help me scope this\", \"architect a solution\", or \"let's discuss before building\"."
---

# Draft Spec

Guide a collaborative discussion to explore a project idea, then synthesize the conversation into a comprehensive specification at `<artifacts>/specs/<slug>.md`.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Capture the vision and pick a slug
2. Consult task-specific skills and docs
3. Deep-dive discussion and scope check
4. Draft the spec
5. Resolve open questions
6. Present and finalize

## Step 1: Capture the Vision and Pick a Slug

Absorb whatever the user has provided — a sentence, a paragraph, a brain dump. Do not interrupt or ask questions yet. Restate the vision back in two or three sentences to confirm understanding.

Pick a slug for the spec file derived from the project or feature name:

- Lowercase
- Replace non-alphanumeric characters with hyphens
- Collapse consecutive hyphens
- Trim leading and trailing hyphens
- Truncate to 40 characters at a word boundary

Example: "Notification Service v2" → `notification-service-v2`. The user may pass an explicit slug; if so, honor it.

If `<artifacts>/specs/<slug>.md` already exists, use `request_user_input` to ask whether to overwrite, append a numeric suffix (`-2`, `-3`, ...), or pick a different slug.

State the chosen slug and the resulting spec path before continuing.

Then use `request_user_input` to ask 1-3 focused opening questions targeting the biggest unknowns. Skip anything the user already answered. Prioritize from:

- What problem does this solve, and for whom?
- Is this greenfield or does existing code/infrastructure exist?
- Are there strong technology preferences or constraints?
- What does the MVP look like versus the full vision?
- Are there hard deadlines, budget limits, or team size constraints?

Ask the evidence questions among these, such as who has the problem or what they do today, open-ended, as the Discussion Guidelines in Step 3 describe.

## Step 2: Consult Task-Specific Skills and Docs

Ground architecture and tech-stack choices in current reality before the deep-dive discussion.

1. **Scan for matching skills.** Compare the vision and opening-question answers against available skill trigger descriptions. For each unambiguous match, run the skill by reading and following the installed skill instructions. This loads decision-level guidance (idiomatic patterns, known pitfalls, version constraints) before architectural choices are made. If unsure, do not load.
2. **Read the project's direction and vocabulary.** Read `STRATEGY.md` at the repository root, falling back to `PRODUCT.md` or `VISION.md` only when it is absent or lacks what is needed. Take its purpose, positioning, active tracks, and stated boundaries or non-goals by meaning, since heading names vary. Raise with the user in Step 3 a direction that pulls away from the active tracks or the positioning, or that lands inside a stated boundary or non-goal. When `CONCEPTS.md` exists at the root, write the spec with its canonical names for domain entities, named processes, and status concepts, not with synonyms.
3. **Look up library or framework docs.** For any library, framework, or platform the user mentioned or the project clearly needs, query documentation MCP tools (or WebSearch as a fallback) when the decision hinges on current capabilities, supported versions, or known constraints.
4. **Use what the user named.** A CLI, MCP server, URL, file, or artifact the user named is a required input, not a hint: use it, not a source that is easier to reach. When one fails or cannot be reached, say which and why, and do not put anything in its place without telling the user.
5. **Run requested research.** When the user asks for prior art, competitors, or best practices, run that research instead of answering from memory. Without web tools, say so and record what the spec relies on as a stated assumption, in the Overview or in the Design element it bears on. Put each finding in the spec where it changed a decision, in the requirement or Design element it shaped.
6. **Research unprompted when local evidence is thin.** Even without a request, research outside the repository before settling a Design decision when the topic is high-risk (security, payments, privacy, external APIs, migrations, compliance); the codebase has fewer than 3 direct examples of the needed pattern; local patterns exist only for an adjacent domain, in which case frame the query around that gap; the relevant technology layer is absent or thin; or the spec rests on an unsettled outside choice, such as which library or provider, that materially shapes it with no local or team choice behind it. Skip it when strong, recent, direct local examples exist or the user already knows the shape. Before recommending an outside API, OAuth flow, SDK, or third-party service, check its official docs or changelog for a deprecation, sunset, or breaking-change notice and the version the project pins, report what you found, and never recommend a deprecated one.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `plan` stage with the files the spec's work will touch, as far as they are known, and again when the discussion reaches a file outside that set, so the team's rules for this stage bind the spec; they are the project's own choices, which no Daily-Dev default overrides.

A query to an outside service carries only public, subject-level terms: never put source fragments, private identifiers, internal hostnames, customer names, file paths, credentials, or secrets from the project into it, because the query leaves the machine and the provider logs it. When a documentation lookup is unavailable, continue from the local evidence, say the check did not run, and never invent a source.

Keep findings at the decision level: what tools can do, which approaches are idiomatic, which versions to target. Do not embed specific API signatures or code snippets into the spec. Those belong in implementation-time skill loads.

## Step 3: Deep-Dive Discussion

Interview the user relentlessly about every aspect of the project until you reach shared understanding. Gather behavioral requirements (the "what") before architectural design (the "how"), so design decisions land against a concrete set of requirements instead of being taken in the abstract. Track coverage internally but do not present the list as a rigid checklist. When the user jumps to architecture early, engage briefly then circle back to confirm the behavioral picture is complete.

### Requirements (gather first)

| Category | What to explore |
|---|---|
| **Users and personas** | Who uses this? Goals, pain points, technical sophistication |
| **Core behaviors** | Primary capabilities and user-facing workflows — the behaviors the system must exhibit |
| **Non-functional requirements** | Performance, security, accessibility, i18n, compliance. Before asking about them, read [references/nfr-questions.md](references/nfr-questions.md), which holds questions for the operational ones (scale, latency, availability, recovery, retention and privacy, compliance, cost, observability) and how to turn each target into a measurable requirement; explore security, accessibility, and i18n as the discussion needs |

### Design (gather after requirements are clear)

| Category | What to explore |
|---|---|
| **Architecture** | Client/server split, monolith vs services, real-time needs, offline support |
| **Tech stack** | Languages, frameworks, databases, hosting — preferences and constraints |
| **Data model** | Key entities, relationships, storage strategy |
| **Integrations** | Third-party APIs, auth providers, external data sources |
| **Failure modes** | What happens when a dependency, the network, storage, or a deploy fails at runtime: what users see, how operators notice, and whether the system handles it or the failure is tolerated. Recommend handling the user did not ask for only when it meets the bar the Discussion Guidelines set for additions |

### Cross-cutting

| Category | What to explore |
|---|---|
| **MVP scope** | What ships first? What is explicitly deferred? |
| **Open questions** | Unknowns needing research, prototyping, or external input |

### Discussion Guidelines

- If a question can be answered by exploring the codebase, explore the codebase instead
- Use `request_user_input` to ask one question at a time. Use options with descriptions to frame trade-offs and offer concrete suggestions. When choices are not mutually exclusive, ask the user free-form which combination applies.
- When the user gives a short answer, probe deeper before moving on
- When a requirement's necessity is unclear, ask **Why?**: challenge whether it is actually needed now, and drop it or defer it to MVP Scope when it is not (YAGNI)
- When a simpler approach looks viable for a requirement, ask **Simpler?**: check whether it meets the same need, and prefer it when it does (KISS)
- When challenging an answer, aim for the user's own precise statement of the point: quote their words back rather than paraphrasing, ask the sharper question without labeling their answer, and offer no recommended answer, since the reply should be theirs (they answer through "Other"). Repo evidence shows what exists, not what the user wants or means, so use it to sharpen a challenge ("the README says X; you said Y"), never to answer it for them. The challenge is done when the user states the point in one sentence; after two rounds without that, keep their answer as given and name your remaining concern as a call-out in the Scope Check
- Offer concrete suggestions and trade-off analysis — be a collaborator, not an interviewer
- Except for evidence questions (below), recommend an answer to each question with reasoning. Recommend something the user did not ask for (a requirement, guard, retry, fallback, option, or abstraction) only when an existing contract requires it, when leaving it out causes harm that would go unnoticed until it is costly to undo (lost or corrupted data, a silently wrong result), or when adding it later is expensive (stored data, a public interface, money, security). When unsure whether leaving one out lets such harm through, recommend it. Name any other addition you considered as a call-out in the Scope Check instead. This limit never trims requested scope: an addition, or a narrow reading of the request, that would delay, gate, cap, or skip part of what was asked is not recommended in its place, so the user decides that trade-off instead of finding the cut later
- Ask evidence questions open-ended, with no recommended answer: a question about the user's own experience, such as what has been tried, who uses this, or what people do today, has an answer only the user holds, and a suggested answer invites them to accept a guess (they answer through "Other")
- Walk down each branch of the design tree, resolving dependencies between decisions one-by-one
- Use `request_user_input` to offer **Prototype it** (Recommended) or **Keep going here** once, when you recognize that a decision about how something looks or behaves would be expensive to unravel once later planning and implementation treat it as given, and neither discussion nor a cheap one-decision sketch can settle it. A purely visual decision qualifies on the same terms as a behavioral one; a decision that is cheap to reverse does not, nor does routine UI that follows an existing pattern, token, type scale, or component library. On accept, run `$dd-prototype` with the named question, the surface, the hard constraints, and the spec path from Step 1, and build nothing here. On return, carry each decision from its `decisions.md` into the discussion, as *Settled by the user* only when the user picked the winner, continue with this step, and ignore its suggested next step. On decline, continue and do not offer again unless the decision itself changes
- Use `request_user_input` to offer **Run `$dd-bakeoff`** (Recommended) or **Keep going here** only when a consequential technical choice is still open, its alternatives need development before they can be compared, and reversing it later is costly. Stay on the ordinary path, and say why, when the choice is settled, the alternatives are already concrete enough to judge, the budget does not fit a competition, or the user said to just pick; prefer a discriminating probe when one can settle the choice. On accept, run `$dd-bakeoff` with the choice, the goal, the requirements, and the constraints and settled decisions; its result never overrides a settled decision or the user's scope. On decline, continue and do not offer again for that choice
- Watch for a request with the verdict shape: a named outside candidate (a library, tool, pattern, platform, or architecture, or a bounded set the user named, "X vs Y vs Z"), an intent to decide whether to commit (adopt, switch to, migrate, replace, "is it time for"), and judgment against this project. "Help me pick between X, Y, Z" has that shape; "I'm mulling X, Y, Z" and open design questions do not. When the opening request or the dialogue narrows to it, use `request_user_input` to offer `$dd-assess-adoption`, with a question that names the candidate and says why this is a decision rather than scoping, and a plain **Keep going here**. On accept, run `$dd-assess-adoption` with that question and carry its verdict into the discussion. Never switch silently, and do not offer again on the same framing. Skip the offer when the task description contains "the user declined $dd-assess-adoption for this framing"
- When all categories have sufficient depth or the user signals readiness, run the Scope Check

### Scope Check

Before writing anything, play the scope back in your own words, as what you understood rather than the user's answers read back:

- **The problem**: one or two sentences on who has it, what it costs them now, and what is true once it is solved. When the user never said why, give the reason you inferred so they can correct it.
- **What we're building**: one to three sentences on the shape that emerged.
- **Call-outs**: one-sentence bullets for what the user has not yet seen stated: bets you made without asking, additions you considered and did not recommend, deferrals the user did not make explicitly, and consequences of combining their answers that they are unlikely to have tracked.

Include only what would change the spec if it were wrong. Leave out file paths, names, and mechanical choices with no real alternative, and omit an empty section. Before playing the scope back, resolve a question the user can answer now and that cannot be defaulted. Name a question that needs input not yet available as headed for Open Questions.

Then use `request_user_input` to offer **Confirm and write the spec** (Recommended) or **Change something**. A change is not a confirmation: fold it in and play the scope back again. Write the spec file only after an explicit confirm.

## Step 4: Draft the Spec

Synthesize the consulted skill and doc context plus the entire discussion into `<artifacts>/specs/<slug>.md` using the slug picked in Step 1. Use the fixed skeleton below.

````markdown
# <Project or Feature Name>

## Overview

<One or two paragraphs stating the problem being solved and the vision for the solution.>

## Users

<Personas and their goals. Omit this section if the project has no meaningful user role distinction (e.g., a single-integrator internal library).>

## Requirements

Enumerated behavioral requirements with stable IDs. Number requirements `R1`, `R2`, `R3`, ... IDs must stay stable once drafted so downstream artifacts can reference them reliably.

Pick either format per requirement; both can appear in the same spec.

**EARS format** — for unambiguous, testable behaviors:

- **R1.** When <trigger or condition>, the system shall <expected behavior>.

Adapt the slot to the EARS pattern that fits: `When` (event-driven), `While` (state-driven), `Where` (optional feature), `If ... then` (unwanted behavior), or a bare `The system shall ...` (ubiquitous).

**User story format** — for user-facing capabilities with acceptance criteria:

- **R2.** As a <persona>, I want <capability> so that <outcome>.
  - Acceptance: <criterion 1>
  - Acceptance: <criterion 2>

Group related requirements under `### <Subheading>` when the list grows past ~8 items. IDs stay unique across subheadings and are never renumbered.

## Design

Technical approach that satisfies the requirements above. Cover the elements that apply:

- **Architecture** — component split, deployment shape, communication patterns
- **Tech stack** — languages, frameworks, libraries, hosting
- **Data model** — key entities, relationships, storage strategy
- **Integrations** — third-party APIs, auth providers, external data sources
- **Key flows** — sequence or data flow for any non-trivial interaction
- **Interface contract** — when the project exposes or changes a command-line, API, library, file-format, or configuration interface, specify it as described in [references/interface-contracts.md](references/interface-contracts.md)
- **Shared conventions** — when the work will be split into several shells, the conventions every part must follow (error or exit codes, output modes, naming, definition of done). Reuse conventions the project already defines instead of redefining them

State decisions, not options. Where a decision was deferred, move it to Open Questions. When the user made a decision with the trade-off in view, by choosing between shown options or approving a proposal shown with its trade-off, write it as a self-contained line: `<decision> — chosen over <alternative> because <reason>. *Settled by the user.*` A directive nobody examined is not settled.

## System Failure Modes

<How the system behaves when the things it depends on fail at runtime. Omit this section if it would be empty.>

| Failure | Impact | Detection | Mitigation |
|---|---|---|---|
| <what fails: a dependency, the network, storage, a deploy> | <what users or operators see, and which data is at risk> | <the signal that shows it: an alert, a health check, a log field, a user report; `R<N>` for one the system must add> | <the requirement that handles it (`R<N>`), or `accepted: <why>`> |

## Non-Goals

<What this project must not do or require, and which concerns belong to other work. Omit this section if there are none.>

## MVP Scope

<What ships first versus what is explicitly deferred. Omit this section if scope is not staged.>

## Open Questions

<Unresolved decisions needing further input, research, or prototyping. Omit this section if none remain after Step 5.>
````

### Drafting Rules

- `## Overview`, `## Requirements`, and `## Design` are mandatory. `## Users`, `## System Failure Modes`, `## Non-Goals`, `## MVP Scope`, and `## Open Questions` are omitted when they would be empty. Non-Goals rules things out entirely; MVP Scope stages work that will still happen.
- State the Overview's objective as the outcome, what is true for users or operators afterwards, phrased so it would still read as the goal under a different implementation. If a reader who does not know the changed component's internals could not tell whether it was met, it is stated at the wrong level, and the objective is whatever depended on that component. When the request supplies an approach ("move X to Y"), record it on its own line as the means, and take the objective from the dialogue or the project's stated problem.
- Use concrete details from the discussion, not vague generalizations.
- Every Design element must trace to at least one requirement. If a design element has no requirement to justify it, either add the requirement or drop the element.
- Every specified component (data model entity, API endpoint, utility, service) must trace to a consumer in the spec. If a component exists only to "support future work," either spec the future work as a requirement or defer the component.
- Keep the spec mutually exclusive and collectively exhaustive. Together, the requirements must cover every part of the Overview's goal, with no gaps; add a requirement or narrow the Overview where they do not. Requirements, Design sections, and components must not overlap: each behavior is specified in one place, so merge or split entries that describe the same thing twice.
- List in System Failure Modes only the failures the Step 3 discussion found for this design. A mitigation the system must carry is a requirement, usually in the EARS `If ... then` form, and the table names its ID. A detection signal the system must add is a requirement as well, named the same way in the Detection cell. A failure the user chose to tolerate is `accepted` with the reason. A failure whose handling is still undecided goes to Open Questions.
- Where the user deferred a decision, capture it in Open Questions.
- Where recommendations were accepted, state them in Design with brief rationale.

Create the `<artifacts>/specs/` directory if it does not exist. Accept a different output path if the user provides one.

## Step 5: Resolve Open Questions

If the spec's Open Questions section is empty, contains "None," or does not exist, skip this step.

For each open question:

1. Analyze the question against the spec, prior discussion, and consulted-docs context from Step 2. State the trade-offs of the leading options in plain text so the user can see the reasoning.
2. Use `request_user_input` to offer up to 2 concrete resolution options with short descriptions, plus a **Defer to implementation** option (leaves the question in Open Questions to be surfaced again when shells are expanded). Mark the strongest option "(Recommended)" and place it first. The auto-appended "Other" lets the user supply a freeform answer.
3. Fold the chosen answer into the relevant spec section and remove the question from Open Questions.

If the user selects "Other" and provides a freeform answer, accept it and proceed.

When an open question meets the Step 3 bar for `$dd-prototype` and has not been offered yet, make that offer before asking for its resolution.

Default to resolving. Defer only when the answer genuinely needs codebase or pattern-survey context that is not yet available. If every question resolves, delete the Open Questions section entirely.

## Step 6: Present and Finalize

Present a brief summary of the drafted spec: the problem, the chosen solution, and the shape of the requirements, short enough to read at a glance so the user does not have to read the full spec. Fit the summary to the spec rather than a fixed template.

Then use `request_user_input` to offer two paths:

- **Approve** (Recommended) — the spec is final.
- **Revise** — the user describes what to change, whether specific edits or areas to rethink. Apply the edits, reopening the Step 3 discussion when the change needs exploration, then re-summarize and re-present.

After approval, mark this skill's steps completed, then update or check the active plan. If steps from outside this skill remain, proceed to them. If none remain, the skill ran standalone, so tell the user the next step:

> The spec is ready at the resolved spec path. To break it into shells, run `$dd-draft-shells`.

## Rules

- Never skip Step 3 — even with extensive initial context, confirm understanding and probe gaps
- The spec is the only output, apart from what a delegated `$dd-prototype` or `$dd-bakeoff` run writes in its own run directory or records in the spec — do not create code, scaffolding, or other project files
- If the project is trivially small (single-file script, simple config), say so and suggest skipping the spec process
- To draft on a stronger model, start this session on it (`codex -m <model>`, or `model` in `config.toml`). A sub-agent cannot do the drafting for you: it sees only the brief it is given, not this discussion
