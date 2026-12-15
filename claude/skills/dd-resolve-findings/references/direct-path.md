# Resolve Findings: Direct Path

Apply evaluated findings via `/dd-apply-findings`.

## Task Tracking

Use `TaskCreate` to create a task for each phase:

1. Run `/dd-code-style` skill
2. Run `/dd-apply-findings` skill
3. Run `/dd-finalize` skill

## Phase 1: Run `/dd-code-style` Skill

Run the `/dd-code-style` skill to load mirror, reuse, and symmetry rules before editing.

## Phase 2: Run `/dd-apply-findings` Skill

Run the `/dd-apply-findings` skill on the evaluated findings.

## Phase 3: Run `/dd-finalize` Skill

If changes were made and the `resolveFindings.autoFinalize` value read in Step 1 is not `false`, run the `/dd-finalize` skill. When it is `false`, skip finalizing, say that the changes are applied but not yet finalized, and continue with the rest of the workflow.

Then use the TaskList tool and proceed to any remaining task.
