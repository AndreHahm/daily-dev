---
name: dd-self-improve
description: "Extract lessons from the current session and route them to the appropriate knowledge layer (project AGENTS.md, auto memory, the project glossary, existing skills, or new skills). Use when the user asks to \"self-improve\", \"distill this session\", \"save learnings\", \"update CLAUDE.md with what we learned\", \"capture session insights\", \"remember this for next time\", \"extract lessons\", \"update skills from session\", or \"what did we learn\"."
---

# Self-Improve

Review the current conversation to extract durable lessons and route each one to the right knowledge layer.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Detect context
2. Identify session skills and scan for lessons
3. Filter
4. Route each lesson
5. Present routing plan
6. Execute

## Step 1: Detect Context

Available destinations:

- **Project CLAUDE.md / AGENTS.md** — The root `.claude/CLAUDE.md` (may be a symlink to `../AGENTS.md` — resolve it), plus any nested `CLAUDE.md` / `AGENTS.md` files in subdirectories. Claude Code loads a subdirectory's file on demand when files in that subtree are accessed, so a lesson scoped to one subtree belongs in the nearest enclosing file, with the root reserved for project-wide rules.
- **Auto memory** — The project-specific memory directory at `~/.claude/projects/<project-hash>/memory/`. Read `MEMORY.md` there if it exists.
- **Project glossary** — `CONCEPTS.md` at the repository root: one entry per project-specific term. Optional; it may not exist yet.
- **Playbook** — `<artifacts>/playbook/PLAYBOOK.md` and the rule files its rules table lists. Optional; it may not exist yet.
- **Skills** — Project skills at `skills/` or `.claude/skills/` (resolve symlinks), or in the folder `projectSkills.dir` names. Read the folder setting first: run `.daily-dev/bin/dd-config get projectSkills.dir` from the repository root, using `projectSkills.dir` (default unset). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When it is set, that folder is where project skills live.

Discover the project CLAUDE.md/AGENTS.md files (the root file and any nested ones in subdirectories) and read them, then read MEMORY.md and, when they exist, `CONCEPTS.md` and the playbook's `PLAYBOOK.md` and rule files. List all skill directories but do not read them yet — Step 2 needs to run first so you know what to look for.

### Daily-Dev Skill Detection

Look for the `daily-dev` command-line tool: `command -v daily-dev`, then `"$(uv tool dir --bin)/daily-dev"` when that file is executable. Below, `daily-dev` means the one found. With it, run `daily-dev status --json`: `clone.repoMode` is the repo mode, and `installs.claude.skills` is the installed skills folder `<skills>`. When `installs.claude` is null and the output has no `warnings`, Daily-Dev is not installed for Claude Code here: no installed skill counts as a daily-dev skill, so skip the identification below and route no lesson to **Existing daily-dev skill**; the **Exception** for the daily-dev repo itself still applies. When the tool is missing, the command fails, or its `warnings` say it could not read an install, read `~/.daily-dev/config.json` for `repoMode`, and take `<skills>` from the next paragraph.

In either case, if `repoMode` is `"fork"` or `"source"`, daily-dev skill improvements can be contributed upstream.

On that path, the installed skills folder `<skills>` is `<root>/.claude/skills` when the current repository has a Repository install of Daily-Dev (a file in `~/.daily-dev/projects/` whose `claude.root` is the repository's top level (`git rev-parse --show-toplevel`) or, in a linked worktree, its main checkout (the parent of `git rev-parse --path-format=absolute --git-common-dir`, or, in a bare repository (first `git worktree list --porcelain` entry marked `bare`), the current worktree's own top-level, since a bare repository has no checkout at that parent)), and `~/.claude/skills` otherwise.

If `~/.daily-dev/repo/` exists, identify which installed skills are daily-dev skills:

- List directories in `~/.daily-dev/repo/claude/skills/`
- Any skill in `<skills>/` that has a matching directory in `~/.daily-dev/repo/claude/skills/` is a daily-dev skill
- Skills only in `<skills>/` (no match in the repo) are user/project skills

**Verification rule (mandatory before routing in Step 4):** For every candidate skill that is about to be routed as daily-dev, confirm with a fresh `test -d ~/.daily-dev/repo/claude/skills/<name>` check that the skill actually lives in the daily-dev repo. Do not rely on remembered listings from earlier in the session, filename hits in grep output, or assumptions based on where a SKILL.md was read from. A miss here mislabels a user/project skill as daily-dev, triggers the contribution flow unnecessarily, and can introduce session-specific content into a shared skill — so the check is not optional.

**Exception:** If the current project IS the daily-dev repo (i.e., the working directory contains this skill collection), route daily-dev skill lessons through the **Existing user/project skill** destination in Step 4 — edits go directly to `claude/skills/<name>/` in the project, with no installed-copy indirection and no contribution flow.

## Step 2: Identify Session Skills and Scan for Lessons

### Identify Session Skills

Before scanning for lessons, identify which skills were loaded during this session:

- Scan the conversation for Skill tool invocations and SKILL.md reads from `<skills>/`
- Build a list of session skills, marking each as daily-dev or user/project skill (using the detection from Step 1)
- This list informs routing in Step 4: when a lesson clearly arose from a specific skill's workflow, that skill is the natural routing target

### Scan for Lessons

Scan the full conversation with this priority:

1. **Corrections** — Where the user interrupted, said "no", "actually", "stop", "not like that", redirected, or manually fixed something Claude did wrong. Highest-value lessons.
2. **Repeated guidance** — Instructions the user gave more than once.
3. **Skill-shaped knowledge** — Domain expertise that was needed repeatedly, tool/API integration details that had to be looked up, decision frameworks that emerged for evaluating options, content templates or writing conventions that were refined, and multi-step workflows where ordering mattered (as reusable domain knowledge, not the workflow itself — see #4).
4. **New workflows** — Did this session establish a novel multi-step procedure, coordination pattern, or automation that worked? A successful workflow that would need to be repeated is a prime skill candidate — even if it ran fine this time. Distinct from #3: this captures the procedure itself as a repeatable artifact, not knowledge about how to do it. Flag it.
5. **Preferences** — Formatting, naming, style, or tool choices the user expressed.
6. **Failure modes** — Approaches that failed, with what worked instead. For tool or script call failures, trace back to the information source that led to the error and route the fix there (e.g., clarify a reference file, update skill instructions, add missing documentation).
7. **Domain knowledge** — Facts or conventions Claude needed but did not have.
8. **Improvement opportunities** — Out-of-scope improvements noticed during work: code that could be refactored, missing tests, performance issues, readability concerns, or feature ideas that were intentionally skipped to stay focused. **Skipped findings count here**: when code simplification or code review identified a genuine improvement or issue but it was skipped for this session, route it as a project improvement so it isn't lost.
9. **Trusted reviewer feedback** — Human PR review comments that reveal project conventions, patterns, or corrections. Trusted reviewers are repo collaborators with `admin` or `maintain` roles (determine via `gh api repos/{owner}/{repo}/collaborators --jq '.[] | select(.role_name == "admin" or .role_name == "maintain") | .login'`). Their feedback takes precedence over other reviewers and AI bots when there are contradictions.

After scanning, read all skill SKILL.md files (they are small). This gives Step 4 full context for routing.

## Step 3: Filter

Keep only lessons that are:
- **Stable** — likely to remain true across future sessions
- **Non-obvious** — Claude would not already know this
- **Actionable** — can be expressed as a rule or instruction, or, for a project-specific term, as a definition
- **Not already documented** — absent from the files read in Step 1. A lesson documented only in an unrelated subtree's CLAUDE.md/AGENTS.md still counts as undocumented for the subtree it actually applies to. A lesson that came back although a note already covers it is not "already documented": the note failed to prevent it. Keep it, and give it a stronger form in Step 4.
- **Still a concern** — the issue is not already fixed by changes made in this session. If a bug was found and fixed, or a missing feature was added, future sessions will see the corrected code — they don't need a reminder about the old problem. **Exception: successful workflows and procedures are not "resolved" — they're skill candidates precisely because they worked and will need to be repeated.** Likewise, a defect class that could recur elsewhere and meets the conditions of form 4 in Step 4 (a coding standard) goes on to Step 4 even when this session fixed its instance.

Discard anything session-specific, speculative, one-off, or already resolved by code changes in this session (but not successful workflows — see exception above). If no lessons survive filtering, tell the user, mark the remaining tasks as deleted via `TaskUpdate`, then use the TaskList tool and proceed to any remaining task.

## Step 4: Route Each Lesson

Assign each surviving lesson to exactly one destination.

**Skill-first rule (mandatory):** Before consulting the table below, check whether the lesson corrects, refines, or adds a guardrail to any existing skill's behavior — daily-dev or user/project. This includes lessons about skipping steps, wrong defaults, missing edge cases, or any "don't do X when running /skill-name" correction. If yes, route to that skill. Do not route skill corrections to auto memory or CLAUDE.md — they belong in the skill they correct. This rule is not a preference; it is a hard constraint that takes precedence over the table rows below.

| Destination | Criteria |
|---|---|
| **Project improvements** | Actionable improvement to existing **code**: refactoring, performance, reliability, readability, testing, or DX. Not for documentation fixes — factual errors in CLAUDE.md belong in the **Project CLAUDE.md / AGENTS.md** row. Route to `<artifacts>/improvements.md` via the `/dd-note-improvement` skill. |
| **Auto memory** | Discovered knowledge with no skill home: API quirks, debugging workarounds, compiler gotchas, tool pitfalls, user preferences. Must not overlap with any existing skill's domain — if it does, route to the skill instead (see skill-first rule above). |
| **Project CLAUDE.md / AGENTS.md** | Intentional project decisions: conventions, architecture, stack choices, build setup, module boundaries. Also factual corrections to CLAUDE.md content (wrong commands, outdated paths, incorrect conventions) — fix these directly, do not defer to Project improvements. When the lesson applies only to one subtree, route it to the nearest enclosing CLAUDE.md/AGENTS.md; reserve the root file for project-wide decisions. A standing rule that has the agent run a skill on its own fires when it finishes a coherent unit of work, before it reviews, commits, or hands the work off, never after every edit or "at the end of the session", which an agent cannot detect, and it keys on the kind of change, not a list of file names. |
| **Coding standards** | A rule an author must follow while writing that a reviewer can see in a diff and no check holds: form 4 below. Route it to the `CODING_STANDARDS.md` nearest the affected code. |
| **Playbook rule** | A team rule about how a stage of the work is done (planning, implementing, testing, reviewing, or shipping) that every teammate's agent should follow, when `<artifacts>/playbook/PLAYBOOK.md` exists. Route it through the `/dd-playbook` skill in `add` mode, which holds it to the playbook's bar for a rule. |
| **Project glossary** | A project-specific term the session surfaced whose meaning a new contributor would need defined, or a sharper definition of a term already in `CONCEPTS.md`. Only the definition goes here; a rule about the term goes to the destination that owns the rule. Follow [references/concepts-glossary.md](references/concepts-glossary.md) for what qualifies. When `CONCEPTS.md` does not exist yet, the first qualifying term creates it. |
| **Existing user/project skill** | Lesson would improve a skill's instructions, supporting files, or reference materials, add a missing edge case, correct its workflow, or refine its trigger conditions. Route to any skill whose *domain* covers the lesson — not just the skill worked on in this session. Changes go to the skill file directly. No contribution flow. |
| **New skill** | A cohesive body of knowledge emerged that deserves its own on-demand context. The test: would this knowledge be too large for a CLAUDE.md section, and should it only be loaded when relevant? See the skill categories table below. |
| **Existing daily-dev skill** | Same criteria as **Existing user/project skill** above, but for daily-dev skills. **Before routing here, run `test -d ~/.daily-dev/repo/claude/skills/<name>`; if the directory does not exist, route to the Existing user/project skill destination instead.** Changes go to the installed copy at `<skills>/`. If `repoMode` is `"fork"` or `"source"`, flag for contribution (see Step 6). |
| **No destination** | Does not clearly fit any destination. Drop it. Routing a weak lesson is worse than losing it. |

**Skill categories:**

| Category | What it encodes | Example |
|---|---|---|
| Domain expertise | Best practices, patterns, API preferences | SwiftUI expert, Core Data guide |
| Tool/Service integration | API references, operations, ID formats | Paddle, Stripe, Keycloak |
| Decision framework | Judgment criteria, confidence levels, triage | Evaluate findings, performance audit |
| Content template | Writing conventions, tone, structure | Drafting, blog post, changelog |
| Knowledge/Research | Information discovery, schema definitions | Knowledge base, research process |
| Orchestrated workflow | Stateful multi-step procedures | Process ticket, process income |

**Choose the cheapest form that works.** Before writing new text for a lesson, check the cheaper forms in this order and take the first that holds:

1. **Remove or correct an existing instruction** that caused or allowed the problem. Stale or contradicting guidance is often the cause, and fixing it adds nothing to read.
2. **One owner, one way:** when the mistake was possible because there are two ways to do the same thing, consolidating them is product-code work: route it to Project improvements via `/dd-note-improvement` for the code's owner, and never consolidate here.
3. **Enforce it with a check the project already runs**, such as a test, a lint rule, or a hook. That is a code change, so route it to Project improvements via `/dd-note-improvement`, and add at most a one-line pointer elsewhere. This form is for lessons about the project's code and tooling; a skill correction stays with the skill under the skill-first rule, where form 1 still comes first.
4. **Add a coding standard** when the defect is one an author must avoid while writing, a reviewer can see in a diff, and no check can hold: add one condition to the `CODING_STANDARDS.md` nearest the affected code, in that file's style, when it meets the bar for a rule in the `dd-draft-standards` skill's `references/review-docs.md` (cite that bar, do not restate it). The problem this session solved counts as evidence even before its fix is committed. When no such file exists, do not create one: keep the lesson at its normal destination and say in one line that it could become a coding standard.
5. **Add text** at the destination from the table above.

After choosing form 2, 3, or 4, check the lesson again, and write text only for what that form cannot hold, such as measured facts or rejected alternatives, citing the form. When a lesson recurred despite an existing note, do not add a second note next to it. Rewrite the note so it states the condition it missed, or move to form 3 or 4.

**Splitting heuristic:** When a session creates scripts or multi-step procedures, split the lesson: a brief pointer goes to CLAUDE.md (script names, purpose), and the full workflow goes to a skill. Don't collapse them into a single CLAUDE.md entry.

**Tiebreakers (in priority order):**
1. **Skill correction → skill (hard rule).** Any lesson that corrects, constrains, or refines a skill's behavior MUST route to that skill. Never to auto memory, never to CLAUDE.md. This is the highest-priority routing rule.
2. **Daily-Dev skill vs. CLAUDE.md → always the daily-dev skill.** Broader impact (benefits all daily-dev users), better scoped, loaded only when relevant.
3. **Skill vs. CLAUDE.md → always the skill.** Skills are more discoverable, better scoped, and loaded only when relevant.
4. **Skill vs. auto memory → always the skill.** If a lesson falls within the domain of an existing skill, it goes to the skill. Auto memory is for knowledge that has no skill home.
5. **CLAUDE.md vs. auto memory** — intentional decisions go to CLAUDE.md. Discovered knowledge (gotchas, workarounds, quirks) goes to auto memory.
6. **Lesson vs. improvement** — if the item is *knowledge to remember*, it's a lesson. If it's *work to do later*, it's an improvement. They don't compete — the same session can produce both.
7. **Term vs. rule** — what a project word means goes to the project glossary; what to do about it goes to the destination the table names for that rule. When one finding holds both a definition and a rule, split it into two lessons, the term and the rule, and route each on its own.
8. **CLAUDE.md or coding standard vs. playbook rule** — when the playbook exists, a rule about how one stage's work is done goes to the playbook, and CLAUDE.md keeps the project facts and decisions that hold in every stage. A defect an author must avoid and a reviewer can see in a diff goes to `CODING_STANDARDS.md` when one exists, otherwise to the playbook's `implement` or `review` rules, and with neither, form 4's fallback applies.

**Ground each lesson before it enters the plan.** A later session reads it as fact, so check it against the current tree, the one the lesson will merge with, not against memory of this session:

- Before stating how code behaves (a default, a limit, a status, an allowed value), read the line that defines it, and cite the file and the function, class, or settings key that defines it. Leave out line numbers: they go stale whenever code above them moves.
- Cite a pull request number, not a local commit hash, which changes when its branch is rebased or squash-merged. Check a claim that a change landed ("fixed in #<number>", "merged") against the remote, because the checkout may predate the merge: run `git fetch --quiet` (best effort), then `gh pr view <number> --json state,mergedAt,baseRefName`, and fall back to whether the local tree contains the fix only when that fails. A fix not merged yet is pending ("fix opened in #<number>, not merged yet"), never "fixed". When the remote cannot be checked, keep the claim with an as-of qualifier ("not merged as of <date>") and say in your closing message that the check was degraded.
- Soften or attribute a claim the tree cannot confirm ("this session found that ..."), or drop it.
- When the lesson states a count, count the items it lists.
- When the lesson holds only while something outside the repository holds, such as an open upstream bug, a tool version, or a dependency's behavior, end it with its retire condition and a check that changes nothing: `Retire when: <condition>. Check: <command or source to read>.` A check that needs a repository change, such as removing a workaround and rerunning the tests, is not one; state it in the lesson as the step before removing the workaround.

## Step 5: Present Routing Plan

Output a table as text before making any changes:

```
| # | Lesson | Destination | Action |
|---|--------|-------------|--------|
| 1 | Always use X for... | Project AGENTS.md | Append to ## Conventions |
| 2 | The /dd-create-pr skill should... | <skills>/dd-create-pr | Update Step 2 |
| 3 | Multi-step deploy workflow | New project skill | Create new skill |
| 4 | User prefers short commit msgs | Auto memory | Append to MEMORY.md |
```

For each lesson, show: concise summary, target file/skill, and whether it's an append, update-in-place, removal, or new creation. For a playbook rule, also show the rule's exact text, its stage or section, and its level, below the table.

Then use `AskUserQuestion` with these options: **Approve** or **Reject**. On Reject, make no changes, mark the remaining tasks as deleted via `TaskUpdate`, then use the TaskList tool and proceed to any remaining task.

## Step 6: Execute

Use `TaskCreate` to add one task per approved change before executing any of them (for example, "Run `/dd-note-improvement` for lesson 1" or "Run `/dd-create-skill` for <skill-name>"), so every skill invocation is tracked separately; name the claim check in each item that writes a file (for example, "Update MEMORY.md and check its claims"). Check each file right after you write it in items 2 to 8, before moving on, so a fix lands before item 7 offers the edit upstream: run `python3 <skill-dir>/scripts/validate-claims.py <file>`. Add `--repo <repository root>` for a memory file, which lives outside the repository. For an installed daily-dev skill outside the repository (item 7 under a User install's `<skills>`), add `--repo ~/.daily-dev/repo` when that clone exists; without it, set aside the path and line-number flags for that file, since they would be checked against this project, and say so in your closing message. The validator flags cited paths that do not exist, line numbers past the end of their file, commit hashes that do not resolve or exist only locally, broken relative links, and leftover placeholders. Judge only the flags in text this run added: fix the text, mark the claim as historical, or confirm it is intentional and say why in your closing message.

Then apply the approved changes in this order:

1. **Improvements** — For items routed to project improvements, run `/dd-note-improvement` with the summary, location, and rationale for each.
2. **Updates to auto memory** — Read the target, find the right section, append or update in place, following the memory system conventions from the system prompt.
3. **Updates to CLAUDE.md / AGENTS.md and coding standards** — Read the target file selected in Step 4 (the root file, a nested subtree file, or the nearest `CODING_STANDARDS.md`), find the right section, append or update in place. Match the tone and format already present. Keep the edit outside any block another tool manages (marked by lines such as `<!-- NAME_START -->` and `<!-- NAME_END -->`), since that tool rewrites the block on its next sync: put an addition after the block, and instead of making a change that belongs inside one, tell the user in your closing message that it was not applied and why.
4. **Updates to the project glossary** — Read [references/concepts-glossary.md](references/concepts-glossary.md), then `CONCEPTS.md` when it exists, and add or change only the entries the approved lessons name, creating the file when it does not exist. When this run creates it, offer a pointer so agents find it: use `AskUserQuestion` with **Add a pointer** (Recommended) and **Skip**, and on approval add one line, such as "`CONCEPTS.md` defines this project's terms.", to the root `CLAUDE.md` or `AGENTS.md` found in Step 1, outside any managed block as in item 3. When `AskUserQuestion` is unavailable, skip the pointer and mention it in your closing message.
5. **Updates to user/project skills** — Run `/dd-create-skill` to apply changes to any file inside the skill directory (SKILL.md, references, scripts, assets).
6. **New skills** — Run `/dd-create-skill` for each new skill. Provide the trigger conditions and relevant context from the session.
7. **Updates to daily-dev skills** — For each lesson routed to a daily-dev skill:
   1. Read `~/.daily-dev/repo/claude/SKILL-CONVENTIONS.md` so daily-dev-specific conventions are in context before any editing.
   2. Run `/dd-create-skill` to update the installed copy at `<skills>/<name>/`.
   3. Read the upstream setting first: run `.daily-dev/bin/dd-config get selfImprove.contributeUpstream` from the repository root, using `selfImprove.contributeUpstream` (default `ask`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When it is `never`, skip the upstream offer in this item and say in one line that settings turned it off. After the edit is in place, reviewed, and its claims checked, if `repoMode` is `"fork"` or `"source"` and settings did not turn the offer off, use `AskUserQuestion` to ask "These daily-dev skill improvements could benefit other users. Submit them upstream?" When the user confirms, run `/dd-contribute-daily-dev`.
8. **Playbook rules** — For each lesson routed to the playbook, run the `/dd-playbook` skill in `add` mode with the rule, the stage or section it governs, the paths it concerns, the session's evidence for it, and that the user approved that text, stage or section, and level in the Step 5 routing plan. Then run the claim check on each rule file it reports as changed.

In your closing message, recommend `/dd-refresh-knowledge` with the narrowest useful scope (one file, a topic, or a layer) only when an existing note recommends what a new lesson contradicts, a new lesson supersedes an older note, the session did a refactor, rename, migration, or dependency upgrade that likely broke references in notes, or an existing note on the same problem now looks too broad. Do not recommend it when no related note was found, when related notes still agree, or when it would need a broad review on weak evidence, and never recommend an unscoped run. This run edits no note beyond what its routing chose.

Then use the TaskList tool and proceed to any remaining task.

## Writing Guidelines

- Match the tone and format of the target file
- Use imperative mood and short declarative sentences
- Group related insights under a descriptive heading
- Omit rationale unless the rule would seem arbitrary without it
- Never include temporary state, in-progress work, or task-specific details
- Keep lessons generic—avoid overly concrete examples; state the rule, not the instance
- For AGENTS.md: write as agent documentation — project rules any AI agent on this repo should follow
- For auto memory: write as personal Claude notes — concise, operational, organized by topic
- For skills: follow the conventions in the existing skill collection
