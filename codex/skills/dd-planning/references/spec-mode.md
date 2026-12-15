# Planning: Spec Mode

Spec out the project and decompose into shells, then halt for the user to drive implementation. If the spec turns out to fit a single session, automatically switch to plan mode.

## Task Tracking

Use `update_plan` to track each phase:

1. Run `$dd-draft-spec` skill
2. Run `$dd-refine-plan` skill (spec)
3. Run `$dd-draft-shells` skill
4. Run `$dd-refine-plan` skill (shells)
5. Run `$dd-self-improve` skill
6. Summarize and halt

If Phase 3 writes no shell files, the flow switches to plan mode by following [plan-mode.md](plan-mode.md). Replace the active plan with new entries for [plan-mode.md](plan-mode.md)'s Phases 1-5 (Codex `update_plan` only supports `pending`/`in_progress`/`completed`, so call `update_plan` with the new step list to drop tasks 4-6 from this file).

## Phase 1: Run `$dd-draft-spec` Skill

Run the `$dd-draft-spec` skill with the user's task description. `$dd-draft-spec` guides the discussion and writes `<artifacts>/specs/<slug>.md`. Capture the spec path.

## Phase 2: Run `$dd-refine-plan` Skill (Spec)

Run the `$dd-refine-plan` skill with `spec <path>` from Phase 1.

## Phase 3: Run `$dd-draft-shells` Skill

Run the `$dd-draft-shells` skill, passing the spec path from Phase 1.

After it returns, check `<artifacts>/shells/<spec-slug>-*.md`:

- **Shells written** — capture the shell paths and continue with Phase 4.
- **No shells written** — the spec fits a single session. Switch to plan mode: read [plan-mode.md](plan-mode.md) and follow its phases, passing `<spec path>` from Phase 1 as the Phase 1 input. Phases 4-6 of this file do not run.

## Phase 4: Run `$dd-refine-plan` Skill (Shells)

Run the `$dd-refine-plan` skill with `shells <slug>` from Phase 3.

## Phase 5: Run `$dd-self-improve` Skill

Run the `$dd-self-improve` skill to compound planning learnings.

## Phase 6: Summarize and Halt

Present a brief summary of the finished spec and shell decomposition: the problem, the chosen solution, and how the work splits across shells, short enough to read at a glance so the user does not have to open the full spec. When the project delivers user-facing value, also present a short list of user stories capturing what users gain from it. Skip the stories for work with no user-facing gain, such as internal refactors or infrastructure. Fit both to the artifacts rather than a fixed template.

Then halt with this message:

> Spec and shells ready.
> - Spec: `<spec path>`
> - Shells: `<N>` shells in `<artifacts>/shells/`
>
> Planning context is likely full, and the artifacts above are comprehensive enough to continue fresh. Start a fresh Codex session with `/new`, then run `$dd-pick-next-shell` to pick the first shell and carry it through expand → refine → self-improve → halt. After that, run `$dd-implement-plan <slug>` in a fresh session to execute the plan and chain into `$dd-finalize`.

## Rules

- Hand shell implementation to the user via the Phase 6 halt; each shell is implemented in its own fresh session via `$dd-implement-plan` after `$dd-pick-next-shell` halts.
- When Phase 3 writes no shells, [plan-mode.md](plan-mode.md)'s phases replace Phases 4-6 here. The spec from Phase 1 and its refinement from Phase 2 already happened and remain the source of truth for the plan.
