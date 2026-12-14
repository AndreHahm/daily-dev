# Resolve Findings: Direct Path

Apply evaluated findings via `$dd-apply-findings`.

## Task Tracking

Use `update_plan` to track each phase:

1. Run `$dd-code-style` skill
2. Run `$dd-apply-findings` skill
3. Run `$dd-finalize` skill

## Phase 1: Run `$dd-code-style` Skill

Run the `$dd-code-style` skill to load mirror, reuse, and symmetry rules before editing.

## Phase 2: Run `$dd-apply-findings` Skill

Run the `$dd-apply-findings` skill on the evaluated findings.

## Phase 3: Run `$dd-finalize` Skill

If changes were made, run the `$dd-finalize` skill.

Then update or check the active plan and proceed to any remaining task.
