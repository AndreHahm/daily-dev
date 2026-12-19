---
name: dd-planning
description: "Analyze task complexity and route to a mode by artifact: direct fix for clear-scope changes, plan file when the approach needs to be written down, or spec and shells for multi-session projects. Use when the user asks to \"planning\", \"run planning\", \"plan this task\", \"daily-dev plan mode\", \"plan and implement\", or \"use planning instead of plan mode\"."
---

# Planning

Analyze task complexity to recommend an execution mode, then let the user set the final route.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Ask Must-Have Questions

First, check whether the request holds more than one outcome that could be planned and delivered on its own: each has its own value or its own definition of done, and is useful without the others. One outcome that spans several subsystems or sessions is not a split; that is what Spec mode is for. Shared users or shared code do not make a split either. When the request does hold several such outcomes, output a short breakdown in plain words, naming only the relationships known now: which outcome depends on or enables another, which share a rule, and which stand alone. Then use `request_user_input` to ask which outcome this run owns, offering the one you would start with first, marked "(Recommended)", unless the user already chose one. The chosen outcome alone is the task from here on; the others are context for it, never scope, and the task description handed to the chosen mode names them as such. Keep the work together when the outcomes are not useful or checkable apart, or when separating them would mean inventing the behavior they share.

Then check whether the task is missing information that would change which mode fits (how many subsystems or sessions the work spans, or whether the approach is known), or that blocks every mode (the objective or what counts as done). Answer what you can from a quick read of the codebase first. Leave product and design questions to the chosen mode, which discusses them in its own steps. If nothing material is missing, skip the rest of this section.

Otherwise, use `request_user_input` to ask only those must-have questions, at most 3 per call. Each question offers 2-3 options in total: the recommended option first, marked "(Recommended)", and a **Use defaults** option that proceeds with stated assumptions. If the user picks it, list the assumptions in a short numbered list.

Carry the answers and assumptions into the task description handed to the chosen mode.

## Assess Complexity

Categorize the user-supplied task along these dimensions using subjective judgment. This analysis makes the recommendation informed:

- **Scope**: single feature / single subsystem vs multi-feature / multi-subsystem
- **Stakes**: one-off change vs long-lived project with architectural implications
- **Unknowns**: clear approach vs needs exploration and product decisions

Modes are named by what they produce: no plan, a plan file, or a spec plus shells.

| Mode | Criteria | Route |
|---|---|---|
| **Direct** | Clear scope and a known approach, ready to implement. Goes straight to `$dd-implement`. | Read [references/direct-mode.md](references/direct-mode.md) and follow its steps. |
| **Plan** | The approach warrants writing down before implementing — to survey patterns, align with the user, or survive a fresh session. Fits a single implementation session and touches one or two related subsystems. Produces a plan file. | Read [references/plan-mode.md](references/plan-mode.md) and follow its steps. |
| **Spec** | Spans multiple subsystems, requires multiple implementation sessions, or has architectural decisions that need a spec-level discussion before planning begins. Produces a spec plus shells. | Read [references/spec-mode.md](references/spec-mode.md) and follow its steps. |

## Recommend and Confirm the Route

Form a recommended route from the dimensions and criteria above. Output the recommendation as text: the recommended route and a line or two on why it fits over its neighbors.

Two tasks are not ready for any mode, because each mode assumes the outcome is known. For a bug whose cause is unknown, a plan would plan a guess, so the recommended route is `$dd-investigate`. When the product shape is unclear (who it is for, which problem it solves, or what to build), the recommended route is `$dd-idea-refinement`. If the user picks that skill, read and follow its installed instructions with the task description in place of a mode, and end here: once the cause or shape is known, the user runs `$dd-planning` again.

Then use `request_user_input` to have the user set the final route. Offer the recommended route first, marked "(Recommended)". When it is a mode, follow it with the other two modes; when it is a skill, follow it with only the mode that fits best, since the question takes at most three options. The auto-appended "Other" lets the user describe a different path or name another mode.

Carry a confirmed mode into its reference file from the table above and follow its steps.

## Rules

- Diff size, perceived task simplicity, and context window concerns are not reasons to skip the chosen mode's phases.
