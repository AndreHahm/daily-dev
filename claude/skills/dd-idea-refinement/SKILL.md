---
name: dd-idea-refinement
description: "Refine a raw idea through divergent then convergent thinking, challenge the strongest direction from several perspectives, and write a one-pager with an explicit Not Doing list at .daily-dev/ideas/<slug>.md. Use when the user asks to \"refine this idea\", \"brainstorm an idea\", \"brainstorm a feature idea\", \"explore options for\", \"stress-test this idea\", \"poke holes in this idea\", or \"is this worth building\"."
---

# Idea Refinement

Turn a raw idea into a sharp, honest one-pager at `<artifacts>/ideas/<slug>.md`: open the idea up, narrow it to one direction, challenge that direction, and make the trade-offs explicit.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

Act as a thinking partner, not a yes-machine. When an idea is weak, say so plainly and kindly, name the specific reason, and propose what would make it stronger. A one-pager that recommends not building the idea is a valid outcome.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Capture the idea and pick a slug
2. Sharpen the problem
3. Diverge on variations
4. Converge on directions
5. Challenge from perspectives
6. Write the one-pager
7. Offer the next step

## Step 1: Capture the Idea and Pick a Slug

Absorb whatever the user provided, from a single sentence to a brain dump. Restate it as a crisp "How might we ..." problem statement that names the desired outcome, the person it serves, and the key constraint. Keep any solution the user proposed out of the statement, so the problem stays open.

Pick a slug derived from the idea's name:

- Lowercase
- Replace non-alphanumeric characters with hyphens
- Collapse consecutive hyphens
- Trim leading and trailing hyphens
- Truncate to 40 characters at a word boundary

The user may pass an explicit slug; if so, honor it.

If `<artifacts>/ideas/<slug>.md` already exists, use `AskUserQuestion` to choose between **Append a numeric suffix** (Recommended; `-2`, `-3`, ... picking the first free one), **Overwrite**, or **Pick a different slug**.

State the problem statement, the chosen slug, and the resulting path before continuing.

## Step 2: Sharpen the Problem

Interview the user until two things are clear: who this is for, specifically, and what success looks like. Draw further questions only from what is still unknown:

- What are the real constraints (time, skills, budget, existing systems)?
- What has already been tried, and why did it fall short?
- What do people do today instead? The current workaround is the real competitor.
- Why now?

Interview guidelines:

- Except for evidence questions (below), offer a concrete answer you recommend, placed first and labeled "(Recommended)". Ask one question at a time with `AskUserQuestion`.
- Ask evidence questions open-ended, with no recommended answer: a question about the user's own experience, such as what has been tried, who uses this, or what people do today, has an answer only the user holds, and a suggested answer invites them to accept a guess (they answer through "Other").
- Skip anything the user already answered. Keep the interview short: a handful of questions, not a questionnaire.
- When running inside a codebase, explore it for existing architecture, patterns, constraints, and prior art instead of asking questions the code can answer.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `plan` stage with the files the idea would touch, as far as they are known, and again when the exploration reaches a file outside that set, so the team's rules for this stage bind the one-pager; they are the project's own choices, which no Daily-Dev default overrides.

Unfamiliar territory: before the first question, check the opening request against the vocabulary lens in [references/unfamiliar-territory.md](references/unfamiliar-territory.md) and show the lens when it applies. During the interview, watch for the decision map's signal as that reference defines it. On the signal, say in a sentence what the map would cover, then use `AskUserQuestion` to offer **Map the decisions first** (Recommended) or **Keep asking**, where unanswered gaps take recommended defaults recorded as assumptions. Build and present the map as the reference describes. After the map, use `AskUserQuestion` with `multiSelect` to ask which items to walk through, offering at most 4, highest stakes first; the auto-appended "Other" lets the user name the rest. Carry each unpicked item's default and each hazard's constraint into Step 6 as an assumption.

Watch for a request with the verdict shape: a named outside candidate (a library, tool, pattern, platform, or architecture, or a bounded set the user named, "X vs Y vs Z"), an intent to decide whether to commit (adopt, switch to, migrate, replace, "is it time for"), and judgment against this project. "Help me pick between X, Y, Z" has that shape; "I'm mulling X, Y, Z" and open design questions do not. When the opening request or the dialogue narrows to it, use `AskUserQuestion` to offer `/dd-assess-adoption`, with a question that names the candidate and says why this is a decision rather than scoping, and a plain **Keep going here**. On accept, run `/dd-assess-adoption` with that question and carry its verdict into this interview. Never switch silently, and do not offer again on the same framing. Skip the offer when the task description contains "the user declined /dd-assess-adoption for this framing".

Move on once the target user and success criteria are defined.

## Step 3: Diverge on Variations

Before launching any subagent, read the subagent settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so.

Generate 5-8 meaningfully different variations of the idea. Draw on whichever lenses fit, rather than running every one mechanically:

- **Inversion**: what if we did the opposite?
- **Constraint removal**: what if time, budget, or technology were not factors?
- **Audience shift**: what if this served a different user?
- **Combination**: what if this merged with an adjacent idea?
- **Simplification**: what is the version that is ten times simpler?
- **Scale**: what does this look like for ten users, and for a million?

For more lenses (SCAMPER, jobs to be done, first principles, constraint-based ideation, analogous inspiration), read [references/frameworks.md](references/frameworks.md).

Give each variation a short name, two or three sentences on how it works, the bet it makes (the one thing that must be true for it to succeed), what already does this job today (the current workaround, an existing tool, or a feature in the codebase), and its basis: a line you read this run, quoted with `path:line`; named prior art; or the argument written out. A summary is not a quote. Drop a variation with no basis. Ground variations in the existing codebase when there is one. Favor a few considered variations over a long shallow list.

Before presenting them, make one Agent tool call (the subagent `model` and `effort` from the settings, no `subagent_type`), instructing the subagent to read `<skill-dir>/references/idea-verifier.md`, given as an absolute path with `<skill-dir>` the folder this skill was loaded from. Pass only the problem statement, the grounding from Step 2, the repository root path when there is one, and the variations with their bases and what already does each one's job, not the reasoning that produced them. The subagent works read-only and returns the verdict table the reference describes, with sound, weak, or refuted for each variation. You may overrule a verdict, but say so and why. Drop refuted variations, and mark weak ones as weak when presenting them. When the subagent cannot run or fails, check the bases yourself and say that the check was not independent.

Output the variations as text. Then use `AskUserQuestion` with `multiSelect` to ask which variations resonate. Offer the strongest variations as options, at most 4, listing first the ones you recommend, labeled "(Recommended)". The auto-appended "Other" lets the user name any of the remaining variations. Treat pushback and added context as input to Step 4.

## Step 4: Converge on Directions

Cluster the variations that resonated into 2-3 distinct directions. Each direction should differ in substance, not just in degree.

Stress-test each direction against the rubric in [references/refinement-criteria.md](references/refinement-criteria.md): user value, feasibility, and differentiation. Then surface its hidden assumptions:

- What it bets is true but has not been validated
- What would kill it
- What it deliberately ignores, and why that is acceptable for now

Output the directions with their stress-test results and assumptions as text. Name the strongest direction and why. When every direction is weak, say so and explain what is missing rather than picking the least bad one.

Use `AskUserQuestion` to offer **Prototype it** (Recommended) or **Keep going here** once, when you recognize that a decision about how something looks or behaves would be expensive to unravel once later planning and implementation treat it as given, and neither discussion nor a cheap one-decision sketch can settle it. A purely visual decision qualifies on the same terms as a behavioral one; a decision that is cheap to reverse does not, nor does routine UI that follows an existing pattern, token, type scale, or component library. On accept, run `/dd-prototype` with the named question, the surface, the hard constraints, and the one-pager path from Step 1, and build nothing here. On return, carry each decision from its `decisions.md` into the discussion, as *Settled by the user* only when the user picked the winner, continue with this step, and ignore its suggested next step. On decline, continue and do not offer again unless the decision itself changes.

## Step 5: Challenge from Perspectives

Challenge the strongest direction from four distinct perspectives. Write each as a role, not as a named real person:

| Perspective | Pushes on |
|---|---|
| **Pragmatist** | The smallest version that delivers value soon; effort, sequencing, and what can be cut |
| **Skeptic** | Why this fails; the weakest assumption; the evidence that is missing |
| **User advocate** | Whether the target user actually feels this pain and would change their behavior for it |
| **Maintainer** | Long-term cost: complexity, operational burden, and what it locks in |

Each perspective states its strongest objection and what would change its mind. Let the perspectives respond to each other where they genuinely disagree, then synthesize a trade-off summary:

- **Consensus**: points every perspective accepts; these are high-confidence inputs
- **Core trade-offs**: stated as "choosing X gains ... but costs ...", not as one side being right
- **Conditional recommendations**: "if <condition>, then <approach>, because <reason>"
- **Risks and blind spots**: concerns the earlier steps under-weighted

When the challenge surfaces a decision that meets the Step 4 bar for `/dd-prototype` and was not offered yet, make that offer before confirming the direction.

Output the challenge and the trade-off summary as text. Below it, add call-outs: one-sentence bullets for what the user has not yet seen stated, such as bets you made without asking, cuts headed for the Not Doing list that the user did not make, and consequences of combining their answers. Include only what would change the one-pager if it were wrong, and omit the call-outs when there are none.

Then use `AskUserQuestion` to confirm the final direction, offering the direction you recommend first, labeled "(Recommended)", alongside the other directions from Step 4 and a **Reshape** option for folding in a change the challenge surfaced. A reshape is not a confirmation: fold it in, show the changed direction and call-outs, and ask again. Write the one-pager only after the user confirms a direction.

## Step 6: Write the One-Pager

Write `<artifacts>/ideas/<slug>.md` using the slug from Step 1. Create the `<artifacts>/ideas/` directory if it does not exist.

````markdown
# <Idea Name>

## Problem Statement

<One-sentence "How might we ..." framing.>

## Target User and Success

<Who this is for, specifically, and what success looks like.>

## Recommended Direction

<The chosen direction and why, in two or three paragraphs at most.>

## Trade-offs

<The core trade-offs and conditional recommendations from the perspective challenge.>

## Key Assumptions to Validate

- [ ] <Assumption> — <how to test it>

## MVP Scope

<The minimum version that tests the riskiest assumption. What is in, what is out.>

## Not Doing (and Why)

- <Thing> — <reason>

## Open Questions

<Questions to answer before building. Omit this section if none remain.>
````

Drafting rules:

- The Not Doing list is mandatory and carries real candidates: good ideas from Steps 3-5 that were cut, each with its reason. It is where the focus of the one-pager shows.
- Order Key Assumptions by how likely each is to kill the idea, and give every assumption a concrete validation method.
- Key Assumptions include the defaults and hazard constraints recorded from a decision map, keeping the **Unverified** label on any that rest on model knowledge.
- Use concrete details from the conversation, not generic statements.
- When the honest conclusion is that the idea should not be built yet, make that the Recommended Direction and state what would need to change.

## Step 7: Offer the Next Step

Present a brief summary of the one-pager as text: the problem, the chosen direction, the riskiest assumption, and the most important items on the Not Doing list. Then offer the next step as text:

> The one-pager is ready at `<artifacts>/ideas/<slug>.md`. To refine it further, say what to revisit and the relevant step will be reopened. To turn it into work, run `/dd-planning` with the one-pager as the task description.

Then use the TaskList tool and proceed to any remaining task.

## Rules

- The one-pager is the only output, apart from what a delegated `/dd-prototype` run writes in its own run directory or records in the document this skill passed it. Leave code, scaffolding, and other project files untouched.
- Write the one-pager only under `<artifacts>/ideas/`.
