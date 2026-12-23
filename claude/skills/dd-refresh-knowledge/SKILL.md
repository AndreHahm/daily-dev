---
name: dd-refresh-knowledge
description: "Audit a repository's agent knowledge layers (root and nested CLAUDE.md, AGENTS.md, CLAUDE.local.md, .claude/rules/, the project's auto memory, project skills, and the project glossary `CONCEPTS.md`, `CODING_STANDARDS.md` files, and the team playbook) against the current tree for accuracy and worth, give each note one outcome (Keep, Update, Consolidate, Replace, or Delete), and apply the proposed edits after approval. Use when the user asks to \"refresh knowledge\", \"audit CLAUDE.md\", \"check if the instructions are stale\", \"clean up memory\", \"prune outdated notes\", \"are our agent docs still accurate\", or \"refresh project skills\"."
---

# Refresh Knowledge

Check every note in the repository's agent knowledge layers against the current tree, decide whether each still earns its place, and apply the changes the user approves. This skill changes only those notes, never product code, and leaves every change unstaged.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Scope

When a scope was passed in (a layer, a path, a topic), audit only the notes it matches; otherwise audit every layer below. Words that describe the run rather than name a note, layer, path, or topic (`refresh`, `audit`, `check`, `clean up`, a request to check only for drift) are not a scope: strip them first, and when nothing remains, audit every layer. A scope that matches no note never widens to the whole set: say what matched nothing, mark the remaining tasks deleted via `TaskUpdate`, then use the TaskList tool and proceed to any remaining task.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Inventory the knowledge layers
2. Investigate each note
3. Resolve contradictions
4. Classify each note
5. Validate the proposed text
6. Present the plan and ask for approval
7. Apply the approved changes
8. Report

## Step 1: Inventory the Knowledge Layers

Work from the repository root (`git rev-parse --show-toplevel`). Collect the notes in these layers:

- **Instruction files** — `CLAUDE.md`, `CLAUDE.local.md`, and `AGENTS.md` at the root and in subdirectories (resolve symlinks, and audit a file reached twice once), and every file under `.claude/rules/`, recursively. Follow `@path` imports to files inside the repository.
- **Auto memory** — the project's memory folder, which the auto-memory block in your context names. Without that block, use the `memory/` folder of the main checkout's project folder in `~/.claude/projects/`, unless an `autoMemoryDirectory` setting names another folder. All worktrees of a repository share that one folder (Claude Code docs, code.claude.com/docs/en/memory, checked 2026-12-19), and a linked worktree's own project folder has no `memory/`, so derive the name from the main checkout, the parent of `git rev-parse --path-format=absolute --git-common-dir`: its absolute path with every character other than a letter or digit replaced by `-` (local evidence, not documented: `/home/u/.config` became `-home-u--config`, and `.claude/worktrees` became `--claude-worktrees`; Claude Code 2.1.325, checked 2026-12-19). Its `MEMORY.md` is an index: audit the files it lists, and keep its lines in step with them.
- **Project skills** — `.claude/skills/`, or the folder `projectSkills.dir` names. Read the folder setting first: run `.daily-dev/bin/dd-config get projectSkills.dir` from the repository root, using `projectSkills.dir` (default unset). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When it is set, that folder is where project skills live. Leave out skills an installer manages, such as a folder with the same name as one in `~/.daily-dev/repo/claude/skills/`: their updates overwrite local edits.
- **Project glossary** — `CONCEPTS.md` at the repository root, when it exists: the project's shared vocabulary, one entry per term.
- **Coding standards** — every `CODING_STANDARDS.md` that governs the scope: the one at the root and those in the subdirectories it covers.
- **Playbook** — when `<artifacts>/playbook/PLAYBOOK.md` exists, the rule files its rules table lists. Its loading contract and generated tables are not notes.

A note is one memory file, one rules file, one skill, one glossary entry, one coding-standards rule, one playbook rule (by its ID) or rule file's frontmatter, or one top-level section of an instruction file. List the notes with their layer and whether git tracks them (`git ls-files --error-unmatch <path>`): an untracked note, such as `CLAUDE.local.md` or a memory file, has no history in this repository to restore it from.

If no layer holds a note, say so, mark the remaining tasks deleted via `TaskUpdate`, then use the TaskList tool and proceed to any remaining task.

## Step 2: Investigate Each Note

`<skill-dir>/scripts/validate-claims.py` checks a note's mechanical claims: cited paths exist, cited line numbers fall within their file, commit hashes resolve and are reachable from the remote default branch, relative links resolve, and no template placeholder is left. Run it with `python3`, adding `--repo <repository root>` for a note outside the repository. Every FLAG and NOTE is a candidate you judge; the script never fixes anything.

Investigate in this conversation when the notes are few enough to verify without crowding it. Otherwise delegate in batches: notes that overlap or share a subject go in the same batch, so the investigators can compare them.

Before launching any subagent, read the subagent settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so.

Use the Agent tool to launch one generic subagent per batch in a single assistant message so they run concurrently; state the number of batches when emitting the calls. Each Agent call uses the subagent `model` and `effort` from the settings, sets no `subagent_type`, and does not set `run_in_background`. Each prompt gives:

- an instruction to read `<skill-dir>/references/knowledge-investigator.md`, given as an absolute path, and follow it
- the repository root, the absolute path of `validate-claims.py`, and the batch's notes, each with its path, heading when it is a section, and a one-line summary
- the paths and summaries of the other notes, for overlap checks
- the user's scope limits, that the subagent is read-only and changes no file, and that it reports anything that did not go as briefed

Wait for every batch. When one fails, retry it once with the same model and scope; if it fails again, investigate that batch here and say so in the report.

For notes you investigate in this conversation, read `<skill-dir>/references/knowledge-investigator.md` and run its checks yourself, also scanning the auto-memory block in your context for same-domain notes. Its section "When You Run as a Subagent" does not apply here: keep the evidence for Steps 3 and 4, write no Status block, and continue with Step 3.

## Step 3: Resolve Contradictions

Before judging any note on its own, find the statements that contradict each other: between two notes, between a note and a skill or instruction file it names, or between layers (a memory note against an instruction file). A contradiction misleads whichever side the agent reads first, so it outranks individual staleness. For each one, decide which side current code follows and plan the other side's outcome from that. When the code witnesses neither side, the user decides: carry it into Step 6 as a question.

## Step 4: Classify Each Note

Give every note exactly one outcome:

| Outcome | Meaning | Action |
|---|---|---|
| **Keep** | Accurate and worth keeping | No edit; report it as reviewed |
| **Update** | The guidance still holds; references drifted (paths, names, links, commands, snippets), or some claims are stated by a named artifact | Fix in place, or trim the recoverable claims |
| **Consolidate** | Two notes cover the same problem and both are correct | Merge the unique content into one, delete the other |
| **Replace** | The guidance now misleads, and evidence supports a trustworthy successor | Rewrite it, removing the old text |
| **Delete** | No longer useful, applicable, or distinct | Remove it and clean up its decorative inbound links |

Rules that decide the hard cases:

- **Age alone is not staleness.** An old note that matches the code is a Keep; age is only a reason to inspect harder.
- **Unverifiable is not false.** A claim nothing in the repository can confirm (an operational practice, an environment behavior, a user preference) stays. Act only on contradiction, where the code demonstrably does otherwise, and list the verification gap in the report.
- **Update or Replace.** Changing what a note recommends is Replace; fixing its references or cutting claims another artifact states is Update. Replace needs real evidence from the investigation, the conversation, or the user. Without it, Keep the note and report it as unsettled rather than guess at a successor.
- **Guidance against code.** When independent evidence says a note's guidance still governs and the code stopped following it, Keep the note and report the conflict as a possible regression. This skill does not change code.
- **Consolidate or keep apart.** Would someone looking up this topic later be better served by separate notes (different problems, different audiences, different subtrees), or would two notes only drift apart? Two notes about different problems stay separate even when they cite the same file. When the subsumed note adds nothing unique, it is a Delete.
- **Auto memory.** A signal that comes only from auto memory never justifies Replace or Delete of another note on its own; it corroborates codebase evidence or prompts a deeper look.
- **Glossary entries.** An entry defines a concept, not its implementation: code that no longer exists is no evidence the concept is gone, so retiring an entry needs positive evidence naming what replaced or removed it. An entry that names file paths, symbols, versions, or values that change is an Update that cuts them. Two entries for one concept Consolidate into the better word, keeping the other as an alias. A retired term readers will still meet in old material keeps one line under `## Retired` at the end of the file instead of a Delete.
- **Retire condition met.** When the investigation finds a note's recorded retire condition met, the outside premise its guidance rested on is gone: classify the note from that evidence. While the tree still holds the workaround the note explains, the note stays (Keep, or Update where the evidence contradicts one of its claims) and the report recommends removing the workaround; a met condition is a reason to verify that removal, not proof it is safe. An unmet condition decides nothing, and one that could not be checked falls under **Unverifiable is not false**.
- **Coding standards.** Retire a rule that a check now fully covers, quoting the rule and the check, and narrow one that a check covers in part. A note that is really an unenforced rule (a standing always or never about a defect a reviewer can see in a diff, with no reasoning beyond the rule) moves into the nearest existing `CODING_STANDARDS.md` when the rule meets the bar for a rule in the `dd-draft-standards` skill's `references/review-docs.md` and that file is inside the scope: plan it as an Update of the standards file, which adds the rule, and a Delete of the note that depends on that Update, since the note is then recoverable under the worth test. When the standards file is outside the scope, or the rule misses the bar, keep the note and list it under **Move up a form**. When a check could hold the rule, leave the note and recommend the check; when no standards file exists, leave the note.
- **Playbook rules.** An `applies-to` glob that matches no tracked file (`git ls-files ':(glob)<glob>'` prints nothing) is an Update that fixes or removes it. A rule whose guarded code is gone, that a check now enforces, or that newer code contradicts while Step 3 found the code to be right is an Update or a Delete. In the playbook, Delete means retire: the rule keeps its text and ID, so a discussion that cites it still finds it.
- **Repeated lessons.** When two or more notes record the same lesson (the same problem, root cause, and solution, not just a shared topic), the note form has failed to stop the repeat. Besides classifying them, report them as a candidate to move up a form, to a check or a coding standard, naming the notes and the proposed rule text. This skill writes no check itself.
- **No churn.** Never edit for wording, typos, or style alone.

**Worth test.** A note is worth its place unless its reasoning lives elsewhere. Delete or trim a note only when a named artifact, such as a test, a lint rule, a coding standard, or an instruction file, states the same reasoning in its own text, and quote that sentence in the plan. Topical overlap is not coverage. When every claim is recoverable, Delete; when some are, Update and cut those, pointing at the artifact in one line where a reader would look for the cut text; when none are, Keep. A note whose only content is a session narrative, a list of what changed, or a restatement of a contract another file owns has no claim of its own and is a Delete.

**Before any Delete**, check two things:

1. **The problem area is gone, not just its files.** Missing files prove the implementation moved. When the repository still deals with what the note addresses, the outcome is Replace, not Delete. A worth-based Delete passes this check through its quoted artifacts, because the lesson survives there.
2. **Inbound links.** Search the repository's Markdown and the other notes for the note's file name or heading, and read the context. Decorative links (a see-also pointer, a principle the citing text already states) allow the Delete, with the links cleaned up in the same change. A substantive link (the citing text relies on the note's content) means Replace instead. When it is unclear, Keep and report it.

## Step 5: Validate the Proposed Text

Draft the new text for every Update, Consolidate, and Replace, including a rule moved into a `CODING_STANDARDS.md`, which is its own Update row. Write each draft into a temporary folder made with `mktemp -d "${TMPDIR:-/tmp}/daily-dev-refresh.XXXXXX"` and check it as if it were saved at its target:

```bash
python3 <skill-dir>/scripts/validate-claims.py --as <target-path> <draft-file>
```

Add `--repo <repository root>` for a memory note. Resolve each FLAG: fix the draft, mark the claim as historical in its prose, or confirm it is intentional and say why. A local-only commit hash changes when its branch is squash-merged, so cite the pull request instead. Re-run until the script reports clean or every remaining flag is confirmed. Then delete the temporary folder.

## Step 6: Present the Plan and Ask for Approval

Output the plan as text:

```
| # | Note | Layer | Outcome | Evidence | Change |
|---|------|-------|---------|----------|--------|
| 1 | CLAUDE.md "Build" | Instruction file | Update | `make check` was renamed; see Makefile:12 | Replace the command |
| 2 | memory/old-api.md | Auto memory | Delete | Rule now stated in tests/api_test.py:40: "<quote>" | Remove file and index line |
```

For each Delete, Consolidate, and Replace, give two to four evidence bullets below the table, with the quoted artifact for any worth-based change, and say when the note is untracked, because its removal cannot be undone from history. For a rule moved into a `CODING_STANDARDS.md`, link its Update and Delete rows (the Delete is applied only when its Update is), and flag it when the source note is untracked or personal (such as a memory file or a local instruction file), since the move publishes it in a tracked team file. Keeps are listed in one line. Then list the contradictions from Step 3 that the code does not settle.

If you are a subagent, `AskUserQuestion` is not available: apply nothing, mark Step 7 deleted via `TaskUpdate`, and report the plan as recommended changes in Step 8. Otherwise, use `AskUserQuestion` with **Apply all** (Recommended), **Choose per item**, and **Apply none**, and add one question for each open contradiction, offering its two sides, in further calls when they do not fit in one. On **Choose per item**, use `AskUserQuestion` again with one question per change that is not a Keep, each with **Apply** (Recommended) and **Skip**, up to four questions per call. On **Apply none**, or when nothing is approved, make no changes, mark Step 7 deleted via `TaskUpdate`, and go to Step 8.

## Step 7: Apply the Approved Changes

Use `TaskCreate` to add one task per approved edit to a project skill ("Run `/dd-create-skill` for <skill-name>") and one per approved playbook change ("Run `/dd-playbook` for <rule ID>") before applying anything. Then:

1. **Instruction files, rules, coding standards, and the glossary** — Edit in place, matching the file's tone and format, and outside any block another tool manages (marked by lines such as `<!-- NAME_START -->` and `<!-- NAME_END -->`), since that tool rewrites the block on its next sync. An addition goes after the block; a change that belongs inside one is not applied, and Step 8 lists it under **Not applied**.
2. **Auto memory** — Edit or remove the memory file, and update or remove its line in `MEMORY.md`.
3. **Project skills** — An edit to a project skill goes through `/dd-create-skill`: run it for each approved edit, passing the change and its evidence. A Delete of a whole skill removes its folder directly.
4. **Playbook** — Never edit a rule file or `PLAYBOOK.md` directly. Run the `/dd-playbook` skill in `edit` mode for each approved Update or Replace and for the side of a Consolidate that stays, and in `retire` mode for each Delete and the side merged away, passing the rule ID, or the rule file's path for a change to its frontmatter such as a stale `applies-to`, with the change and its evidence.
5. **Deletes** — Outside the playbook, remove the file or section, and clean up the decorative inbound links found in Step 4.

Run `validate-claims.py` again on every file you wrote, and resolve new flags the same way as in Step 5. Leave every change unstaged and uncommitted.

## Step 8: Report

Output:

- a summary line: notes reviewed, and the count of each outcome
- **Applied** — each change with its note and outcome
- **Not applied** — changes the user skipped or that could not be applied, with why
- **Move up a form** — repeated lessons, each with its notes and proposed rule text, and notes a check could hold, with that check
- **Open questions** — contradictions still open, workarounds whose retire condition is now met, possible regressions where code stopped following guidance, and unsettled notes
- **Verification gaps** — unverifiable claims kept, and script flags confirmed as intentional
- one line saying the changes are unstaged and left for the user to review and commit

Then use the TaskList tool and proceed to any remaining task.
