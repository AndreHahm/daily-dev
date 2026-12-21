# Parallel Waves

Read this in Step 3, after taking the record of uncommitted changes and before the first edit, when a plan in context has Implementation Steps that may not depend on each other. It decides whether the plan runs serially or in parallel waves, and on the parallel path how each wave is checked, dispatched, and integrated. Serial is the default. This session stays the orchestrator: workers only edit files, and this session inspects the tree, verifies, and owns every git operation. Nothing is committed here; Step 6 commits as usual.

## 1. Find the Layers

Treat each Implementation Step as a unit. A unit depends on an earlier one when it uses something that unit builds (a function, type, file, setting, migration), edits a file that unit edits, or the plan orders them on purpose. Decide by reading the files and contracts in question, not by the step text alone. When a dependency stays uncertain after reading, treat the units as dependent.

Layer 1 holds the units with no dependency. Each later layer holds the units whose dependencies all sit in earlier layers.

## 2. Safety Check

For each layer with two or more units, a unit joins the layer's parallel set only when all of these hold:

- **Disjoint files.** The files it will create or edit, the plan's named paths and the likely unnamed ones (its tests, fixtures, index or registry files), overlap no other unit in the set.
- **No hidden contention.** No other unit in the set writes the same lockfile or package manifest, generated file or snapshot, migration sequence, or shared config, schema, type, or API surface, and none runs a formatter over shared files. A hidden write surface may instead be assigned to exactly one unit. No two units need the same environment singleton: one dev-server port, a shared database, a browser session, or a package install.
- **Copies and shared rewrites.** Byte-identical copies of a file count as one file, so every copy goes to the same unit; find them by hashing files and grouping by basename, where one basename with several hashes is drift to report. When units apply one rewrite whose strings refer to each other across files, this session writes the mapping (old string, new string, reason, files) before dispatch and gives it to each such worker, who applies it verbatim and reports any occurrence it does not cover instead of improvising.
- **No question mid-flight.** The unit needs no decision from the user while it runs, because workers cannot ask.

A unit that fails the check leaves the parallel set and runs serially; the rest of its layer stays in the set. A set with fewer than two units runs serially.

## 3. Choose Serial or Parallel

If no layer has a parallel set of two or more units, say in one line why the plan runs serially, then make the change as Step 3 describes.

Otherwise output the layers, each parallel set, and each unit that left its set with the reason, as text. When this run's request asks for serial or parallel execution, use that (parallel still only for units in a parallel set) and say so in one line. Otherwise, when no parallel set holds at least two substantial units, enough work each to outweigh the time a fresh worker spends reading context, run serially and say why in one line. Otherwise use `request_user_input` with these options:

- **Parallel waves (Recommended)** — workers build each parallel set at the same time.
- **Serial** — this session makes every change in plan order, as Step 3 describes.

When `request_user_input` is unavailable, or `spawn_agent` is, as when this skill runs inside a sub-agent (Codex's default `agents.max_depth` of 1 lets a sub-agent spawn none of its own), run serially and say so. On the serial path, make the change as Step 3 describes and leave the rest of this file.

## 4. Prepare the Run

Before spawning any sub-agent, read the sub-agent settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this file passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so.

Step 3's record is the user's work in progress and stays as it was taken; do not take it again between waves. When a unit in any parallel set will edit a file in that record, ask Step 3's question now, before the first wave, covering every such file, because no worker can ask it.

Likewise, when an Open Questions entry marked **For the user:** that is still open bears on a unit in any parallel set, put it to the user with `request_user_input` now, before the first wave, because no worker can ask it. When `request_user_input` is unavailable, that unit leaves its parallel set and runs serially, where Step 3 holds the step that depends on the entry.

When Step 2 loaded `$dd-dev-standards` and a unit in any parallel set touches JavaScript or TypeScript files whose profile the repository does not settle, settle the profile now as the standard says, before the first wave, because no worker can ask it.

Run the layers in order. A wave is the parallel set of one layer, at most five workers, and fewer when other sub-agents of this session are still open, since Codex runs at most `agents.max_threads` (default 6) at once; a larger set runs as several waves. Units of the layer outside its set run serially in this session after its waves are integrated, and the next layer starts only after that.

## 5. Pick Each Wave's Workspace

- **Isolated.** Each worker edits its own git worktree, which this session creates before dispatch: record the base commit with `git rev-parse HEAD`, make a folder with `mktemp -d "${TMPDIR:-/tmp}/daily-dev-wave.XXXXXX"`, and add one detached worktree per worker with `git worktree add --detach <folder>/<unit> <base>`. This holds only when no unit in the wave needs uncommitted state: no file it reads or edits is in Step 3's record or was changed by an earlier wave, and none of its dependencies is uncommitted, because uncommitted changes never reach a worktree. Give every worker the base commit, which it checks before editing. When creating a worktree fails, run the wave shared or serially. When a git command in a worker's worktree is refused, as a sandbox can refuse it, build that unit serially in this session. A unit whose owned files sit inside a submodule, or that changes a gitlink, never runs isolated; run it shared or serially. The carry-over in section 8 drops an uncommitted edit inside a submodule without a word, and turns a commit made inside one into a gitlink change that `git apply` skips while still exiting 0, so the commit then exists only in the worktree and is lost when it is removed (git 2.56.1, checked 2026-12-20). Because this skill leaves commits to Step 6, every earlier wave's work is uncommitted, so in practice only layer 1 can run isolated.
- **Shared.** Workers edit this repository directly, under the contract in section 6.
- **Serial.** When neither holds, the wave's units run serially in this session.

## 6. Shared-Workspace Contract

A shared wave runs only while all of these hold; a unit that cannot meet one runs serially:

- **Baseline.** Just before dispatch, record `git status --short --untracked-files=all` and the `git hash-object` of each listed path that exists, so that a later write to an already-changed file shows up as a changed hash.
- **Exclusive ownership.** Each file a worker may write is owned by exactly one worker, hidden write surfaces included; a surface no unit owns is off limits to all.
- **No worker git.** Workers run no git command at all, since even `git status` can write the shared index.
- **Orchestrator-owned verification.** Workers run only their own unit's focused tests, and only tests that write no shared state; no installs, builds that write shared output, full suites, dev servers, or migrations. The authoritative runs happen after the wave.

## 7. Dispatch the Wave

Just before dispatching every wave, isolated ones too, take the baseline section 6 describes, so that a worker's stray write into this repository shows up at integration.

Spawn one Codex sub-agent per unit with `spawn_agent`, all in one batch, with the sub-agent settings. Each prompt passes:

- An instruction to read and follow `<skill-dir>/references/wave-worker.md`, given as an absolute path, with `<skill-dir>` the folder this skill was loaded from.
- The plan path and the unit's step text verbatim, with the Key Decisions, Verification items, Considered and Not Built entries, and Open Questions that bear on it, and the Context Files it needs. Never "read the whole plan" as the brief.
- The files it owns, the hidden write surfaces it owns, and the files other units own, which it must leave alone.
- Its workspace: isolated with the base commit, or shared with the repository root.
- The user's limits from this run that bear on the unit, in the user's words, including limits the plan does not record.
- When Step 2 loaded `$dd-dev-standards`: the `standards.mode` value it used, the settled JavaScript profile when the unit touches JavaScript or TypeScript, and the absolute path of each of its references that applies to the unit's files (`<standards-dir>/references/<name>.md`, with `<standards-dir>` the folder it was loaded from), with the instruction to read each with its own call, follow it under that mode, and list under **Not as briefed** anything the standard asks a final report to name.

Each worker builds exactly one unit; never send a worker a second unit. When Codex refuses a spawn because too many sub-agents are open, leave that unit for the next wave. Wait for every worker in the wave with `wait_agent` before integrating.

## 8. Integrate the Wave

Never trust a worker's report alone; inspect the tree it left.

1. **Find what changed.** For an isolated worker, run `git -C <worktree> status --short --untracked-files=all` and read its diff. For every wave, isolated ones too, compare this repository's `git status` and the hashes with the baseline; in an isolated wave a change there lies outside every worker's owned files, since a worker owns files only in its worktree. Reported paths are a hint, not the answer. The worktrees this session made for this wave are not writes.
2. **Stop on unowned writes.** A change that lies outside every worker's owned files and that no worker reports aborts the wave: integrate nothing further from it, launch no further waves this run, and leave the change in place, since it may be the user's. Add its paths to Step 3's record, so staging treats them as not this task's, name them in one line and in the final summary, and finish the remaining units serially. A change outside its owned files that a worker does report is reviewed with its unit; when it touches another unit's files or a hidden write surface, launch no further waves.
3. **Integrate in plan order.** For each unit: review its diff against its step and owned files. For an isolated worker, apply its work to this repository with `git -C <worktree> add -A` and `git -C <worktree> diff --cached --binary --no-renames HEAD | git -C "<repo-root>" apply`, with `<repo-root>` resolved once with `git rev-parse --show-toplevel`; this leaves this repository's index untouched, and pinning the root keeps a run from a subdirectory from dropping the paths outside it. Run the unit's focused tests here, and fix any failure before the next unit. When the apply fails, or two results conflict in meaning even though their files are disjoint, do not force it: build that unit again serially on the integrated tree. When a git command in its worktree is refused, as a sandbox can refuse it, build that unit serially as well.
4. **Retire finished workers.** Before removing a worktree, run `git -C <worktree> status --porcelain --ignored`: `add -A` skips ignored paths, so the apply never carried them, and removing the worktree deletes them (git 2.56.1, checked 2026-12-20). When an ignored path (`!!`) is one of the unit's owned files or outputs, copy it to the same path in this repository explicitly, or build the unit again serially, and name it in the final summary; mention other discarded ignored paths in the final summary only when they are not dependency or build caches. Only after a unit's work is applied and its tests pass, close its sub-agent with `close_agent` and remove its worktree with `git worktree remove --force <worktree>`. Remove the wave's folder once its last worktree is gone.
5. **Keep open steps open.** A step a worker held, was refused, or left unverified keeps its unit open. Finish it in this session when your permissions and the user's limits allow, without the route the worker was told not to take; otherwise report it as a blocker in the final summary.
6. **Keep the evidence.** Carry each worker's test evidence into Step 4 and the final summary, and each item the standard asked a worker's report to name into the closing message. Where a worker left it out, say what is unverified rather than reconstructing a failing-test observation nobody made.

Start the next wave or layer only after every unit of this one is integrated. When results collide or a worker edits broadly beyond its unit, launch no further waves and finish the rest serially.

After the last layer, the change is made: continue with Step 4.
