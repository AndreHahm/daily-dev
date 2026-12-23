---
name: dd-refine-plan
description: "Iteratively review and revise a planning artifact until no new findings survive evaluation. Supports plans, shells, and specs. Use when the user asks to \"refine the plan\", \"refine the shells\", \"refine this spec\", \"iterate on the plan\", \"iterate on the shells\", \"tighten the plan\", \"tighten the shells\", \"tighten the spec\", \"improve the plan\", \"improve the shells\", or \"improve the spec\"."
---

# Refine Plan

Loop the review pipeline over a planning artifact until no new findings are accepted. Writes back to the artifact file(s) in place. Supports plans, shells, and specs.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start of every invocation (including re-runs from Step 5), use `update_plan` to track each step:

1. Resolve the artifact
2. Run `$dd-review-plan` skill
3. Run `$dd-evaluate-findings` skill
4. Run `$dd-apply-findings` skill
5. Re-run `$dd-refine-plan` skill if changed

## Step 1: Resolve the Artifact

Ignore an `iteration=<N>` argument when resolving the type, path, or slug; Step 5 reads it.

### Determine Artifact Type

1. **Explicit argument** — If the user specified a type (e.g., "refine plan", "refine shells", "refine spec"), use it
2. **Conversation context** — Infer from conversation (e.g., if `$dd-draft-plan` just ran, type is plan)
3. **Auto-detect** — Check `<artifacts>/` for existing artifacts. If multiple types exist, use `request_user_input`

### Resolve the Artifact File(s)

#### Plan

1. **Explicit path** — use it
2. **Explicit slug** — resolve to `<artifacts>/plans/<slug>.md`
3. **Single file** — Glob `<artifacts>/plans/*.md`. If exactly one file exists, use it
4. **Most recent** — most recently modified file
5. **Legacy fallback** — `.daily-dev/plan.md` if `<artifacts>/plans/` does not exist
6. **Nothing found** — tell the user to run `$dd-planning` (for a new task) or `$dd-pick-next-shell` (for existing shells) and stop

#### Shells

1. **Explicit spec slug** — Glob `<artifacts>/shells/<slug>-*.md`
2. **Explicit spec path** — derive slug from filename, glob as above
3. **Single spec** — Glob `<artifacts>/specs/*.md`. If exactly one, derive slug and glob for shells
4. **Most recent spec** — most recently modified spec, derive slug and glob
5. **Nothing found** — tell the user to run `$dd-draft-shells` first and stop

For shells, read each shell file and extract from its YAML frontmatter: `spec` (source spec path) and `depends_on`. Verify the source spec exists. State the spec path, number of shells, and each shell's filename.

#### Spec

1. **Explicit path** — use it
2. **Explicit slug** — resolve to `<artifacts>/specs/<slug>.md`
3. **Single file** — Glob `<artifacts>/specs/*.md`. If exactly one, use it
4. **Most recent** — most recently modified
5. **Legacy fallback** — `.daily-dev/spec.md` if `<artifacts>/specs/` does not exist
6. **Nothing found** — tell the user to run `$dd-draft-spec` first and stop

If multiple candidates exist and the choice is non-obvious, use `request_user_input`.

State the resolved path(s) before continuing.

## Step 2: Run `$dd-review-plan` Skill

Run the `$dd-review-plan` skill on the resolved artifact.

Always run this step even if the artifact looks polished.

## Step 3: Run `$dd-evaluate-findings` Skill

Run the `$dd-evaluate-findings` skill on the review findings from Step 2.

From iteration 2 on, also pass the round ledger `.daily-dev/rounds/refine-plan.md`, so findings that earlier rounds already settled are not judged again.

## Step 4: Run `$dd-apply-findings` Skill

Run the `$dd-apply-findings` skill on the evaluated results.

Then record this round in the round ledger `.daily-dev/rounds/refine-plan.md`. In iteration 1, replace the file; in later iterations, append. Add a `## Round <N>` section that lists each evaluated finding with its location, a one-line issue, a short verbatim quote of the text it concerns, and its outcome: applied, skipped with the reason, or the user's decision on an escalation.

## Step 5: Re-run `$dd-refine-plan` Skill if Changed

Check whether the artifact file(s) were edited during Step 4. Any edit counts.

Before the gates below, read the settings: run `.daily-dev/bin/dd-config get oracleEscalation refinePlan.maxAutoIterations` from the repository root, using `oracleEscalation` (default `ask`) and `refinePlan.maxAutoIterations` (default `2`). M below is `refinePlan.maxAutoIterations`, the number of runs before the hard cap. When `oracleEscalation` is `off`, leave out the oracle option. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

The iteration number below refers to the `$dd-refine-plan` run currently executing Step 5. It is not the iteration number of a prospective re-run. Iteration 1 is the initial run, and iterations 2 to M+1 are automatic re-runs; later iterations exist only when the user opts in at the hard-cap ask. Iterations 1 to M always follow the classification gate (they never trigger the hard cap at their own Step 5, even when the automatic re-run they start would be iteration M+1). The hard cap fires at the end of iteration M+1 and every iteration after it. Carry the count in the arguments: every re-run passes `iteration=<N+1>`, where N is the current run's iteration, alongside its other arguments. A run that receives no `iteration` argument is iteration 1.

**Iterations 1 to M, if changes were made**, classify what Step 4 edited:

- **Structural edits** — run `$dd-refine-plan` again by reading and following the installed skill instructions, passing the artifact type and resolved path. If the round contains both structural and prose-only edits, treat it as structural and re-run automatically.
- **Prose-only edits only** (reworded sentences in place, fixed stale examples, clarified existing text without changing meaning) — output a summary of what changed, then use `request_user_input` to ask whether to run one more round or stop here. Do not silently continue or silently stop.

**Iterations 1 to M, if changes were made but you believe re-running is unnecessary**, use `request_user_input` to ask for skip permission. Do not skip silently.

**Iteration M+1 or later, if Step 4 of this run made changes**, the hard cap is reached. This replaces the classification gate above for iteration M+1 and every iteration after it. Output a summary of what is still changing and whether it is structural or prose-only. Then use `request_user_input` to offer these options: continue for another iteration, stop here and accept the artifact as-is, or, unless `oracleEscalation` is `off`, escalate to `$dd-consult-oracle` for a different perspective on the remaining issues.

The re-invocation is a full, fresh run of this skill. Every step (1-5) executes with its own task tracking and skill invocations.

Then update or check the active plan and proceed to any remaining task.

### Structural Edit Examples by Type

- **Plan** — added or removed steps, new or removed design decisions, rewired dependencies between steps, changed testing strategy
- **Shells** — added or removed shells, changed Produces/Consumes/Covers Spec Requirements wiring, changed frontmatter `depends_on`, added or removed spec requirement coverage
- **Spec** — added or removed sections, new or removed requirements, rewired cross-references, changed acceptance criteria

## Rules

- Every step must run in every iteration. `$dd-evaluate-findings` is a judgment gate that must run before `$dd-apply-findings` touches the artifact. Each step must invoke its designated skill by reading and following the installed skill instructions.
- Re-invocations from Step 5 are full runs with fresh task tracking and complete skill invocations.
- The artifact file(s) are the only files that should change. For shells, do not modify the source spec.
