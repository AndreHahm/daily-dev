# Planning: Plan Mode

Draft → refine → self-improve → mark ready → halt to produce a plan file the user implements in a fresh session.

## Task Tracking

Use `update_plan` to track each phase:

1. Run `$dd-draft-plan` skill
2. Run `$dd-refine-plan` skill
3. Run `$dd-self-improve` skill
4. Mark plan ready
5. Summarize and halt

## Phase 1: Run `$dd-draft-plan` Skill

Run the `$dd-draft-plan` skill with the input. The input may be a freeform task description, an explicit slug, or a spec path. Capture the resolved plan path from `$dd-draft-plan`'s output for the next phases.

## Phase 2: Run `$dd-refine-plan` Skill

Run the `$dd-refine-plan` skill with `<path>` from Phase 1.

## Phase 3: Run `$dd-self-improve` Skill

Run the `$dd-self-improve` skill to compound planning learnings.

## Phase 4: Mark Plan Ready

Update the plan's YAML frontmatter to `status: ready`.

## Phase 5: Summarize and Halt

Present a brief summary of the finished plan: the essence of what it builds and the key decisions behind it, short enough to read at a glance so the user does not have to open the full plan file. When the plan delivers user-facing value, also present a short list of user stories capturing what someone gains from it. Skip the stories for changes with no user-facing gain, such as internal refactors or infrastructure work. Fit both to the plan rather than a fixed template.

Then halt with this message:

> Plan ready at `<plan path>`.
>
> Planning context is likely full, and the plan is comprehensive enough to continue fresh. Start a fresh Codex session with `/new`, then run `$dd-implement-plan <slug>` to implement.

## Rules

- Route revisions through `$dd-refine-plan` or `$dd-draft-plan`.
- Hand implementation to the user via the Phase 5 halt; the user runs `$dd-implement-plan` in a fresh session.
