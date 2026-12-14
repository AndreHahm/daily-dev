## Skill Conventions

This file holds Daily-Dev conventions for the Claude Code edition. Codex-specific conventions live at `codex/SKILL-CONVENTIONS.md`. General Claude Code skill-authoring principles (applicable to any skill, in any project) live in `claude/skills/dd-create-skill/references/best-practices.md`. When adding guidance, place daily-dev-specific rules here and general principles there; when a rule fits both, prefer the narrower home.

- SKILL.md frontmatter has `name` and `description` — description includes trigger phrases
- Daily-Dev names carry the `dd-` prefix: every skill folder and its frontmatter `name` (`dd-finalize`, invoked as `/dd-finalize`), and any agent, hook, or standalone script Daily-Dev ships (for example an agent named `dd-reviewer` or the hook script `dd-secret-guard.sh`). The prefix keeps Daily-Dev's names apart from built-in commands and other skill collections installed in the same folders. Scripts bundled in a skill's `scripts/` folder need no prefix, because the skill folder already scopes them.
- Hook scripts live in `claude/hooks/` and permission presets in `claude/presets/`. Setup installs hooks to `~/.daily-dev/hooks/claude/` and registers them and the preset rules in user-level settings. Daily-Dev records what it added under a `claude.<feature>` key in `~/.daily-dev/config.json`, and updates add or remove only those entries, never the user's own. Hooks fail open: when a dependency is missing or the input is unexpected, they exit 0 without output. Rules that need a test go in `scripts/test-dd-hooks.sh`; run it after changing a hook or preset.
- Skills should not reference which pipelines call them (stay self-contained)
- Daily-Dev skills must stay domain-generic. When encoding a lesson extracted from a specific task, drop all examples tied to that context (file formats, project names, domain concepts) and state the principle alone. Concrete originating examples belong in auto memory or project docs, not in a skill that ships to every Daily-Dev user.
- Workflow skills should not embed implementation details of delegated skills — including downstream CLI commands, tool-specific flags, model coupling in reference materials, or enumerations of the delegate's internal step sequence ("X loads A, executes B, runs C"). The skill interface is the abstraction boundary. Step-sequence leaks let the agent treat the enumeration as instructions and skip the Skill tool call. When extracting inline logic into a new child skill, delete the explanatory prose from the parent rather than migrating it. In place of those details, state what the delegating step needs: the condition that must hold, the facts about the delegate that the agent cannot work out on its own (for example, that a shipping skill pushes the whole branch), and the safe direction when the condition cannot be established. Only the skill that owns a mechanism spells out its commands.
- Workflow skills use `TaskCreate` for phase tracking. Skills that chain multiple skill invocations sequentially must have a `## Task Tracking` section covering the full workflow. Each loaded skill displaces the parent's continuation context; without a persistent task list, the agent loses track of remaining steps.
- Child skills that return findings should frame the body — intros, scope descriptions, and the final step — as the same agent continuing through more prompting. Second-person, agent-facing voice crowds out the end-of-turn pull; the last step names a concrete next action (e.g., "Then use the TaskList tool and proceed to any remaining task."). Third-party framing like "caller", "main agent", "return to", or "hand off" reads as an end-of-turn signal and strands the parent workflow's remaining steps. This is the "stop" problem, distinct from the "skip" problem that task tracking and anti-skip rules address. Stalls also appear to cascade within a session: once the agent has stopped at one skill boundary, it tends to stop at the next one too, so continuation framing at the earliest leaf skill in a chain tends to prevent stalls downstream. See `claude/skills/dd-create-skill/references/best-practices.md` "Avoid 'caller' phrasing".
- Skills invoked as children by workflow skills with task tracking must end their last step with: "Then use the TaskList tool and proceed to any remaining task." Place this line at the end of the last numbered step's content, before any Rules or reference sections. Reference/principle skills without numbered steps (e.g., style guides like `/dd-github-voice`, `/dd-code-style`, `/dd-frontend-design`) do not need this line — they have no "last step" to terminate. This is a mitigation for the stop problem (see anthropics/claude-code#17351): the agent treats child skill completion as a turn boundary and stops instead of continuing the parent workflow. The TaskList tool call is a required concrete action that breaks the end-of-turn pull more reliably than prose. When no parent workflow is active, the empty list naturally yields nothing to proceed to. The optional `dd-task-continuation.sh` Stop hook (setup Step 7) backs this up mechanically: it blocks one stop while the session still has open tasks, and `dd-compact-reminder.sh` lists them again after a compaction. They are a safety net, not a replacement, so keep the line. The line is a workaround, so it carries an exit condition: remove it only after a control run without it, counted in tool calls rather than narration, continues the parent workflow on the current Claude Code, and then remove it from every skill in one change, never one skill at a time.
- Body steps should match task tracking entries one-to-one. If task tracking lists three skill invocations as separate entries, the body must have three numbered steps, not one bundled step with sub-bullets. Bundling skill invocations under a single step contradicts the rationale for task tracking (each skill load displaces continuation context) and causes the agent to lose progress between loads.
- User choice gates use `AskUserQuestion`, with the recommended option first and labeled "(Recommended)". Output any content the user needs to decide (a plan, a diff summary, drafts) as text before asking.
- When a step ends the workflow early (nothing to do, the user declines, a precondition fails), mark the remaining tasks deleted via `TaskUpdate`, then still end with the TaskList continuation line so a parent workflow continues.
- When a skill step delegates to another skill inside a subagent, say "Agent tool call" (not "agent") and "instructs it to invoke `/skill-name` via the Skill tool." Vague phrasing like "spawn a subagent to run the `/skill-name` skill" lets the global "always use the Skill tool" rule override the subagent wrapping, causing the skill to load in the main conversation instead.
- A skill step that delegates to a subagent states the goal, the inputs (files, scope, findings), the constraints (read-only, which files it may touch), and the expected output format. The subagent starts with no conversation context. Also pass the user's constraints that bound the subagent's work, a stop condition scoped to that work (what to hold, what may continue, and that finished work stays), and a request to report anything that did not go as briefed: refused actions, scope overruns, and skipped or unverified steps.
- When a skill delegates specialized work to a subagent (not another skill), launch a generic subagent (`model: "opus"`, no `subagent_type`) and instruct it to read a reference file at `references/<role>.md` for its specialty. This keeps Daily-Dev independent of Claude Code's built-in subagent types (`Explore`, `Plan`, etc.). Examples: `/dd-create-skill` uses `references/skill-reviewer.md`, `/dd-survey-patterns` uses `references/pattern-surveyor.md`.
- Skills call their bundled scripts as `<skill-dir>/scripts/<name>`, never by a path relative to the current working directory, which is the user's project rather than the skill directory.
- Skills communicate through standard interfaces: git staging area, PR state, file conventions at `.daily-dev/`
- Skills should be context-agnostic: accept context that was passed in but determine their own when called standalone (from conversation context or git state). See `/dd-simplify-code` as the model.
- Analysis review skills accept a standardized scope interface: a diff command OR a file/directory list. In diff mode, only flag issues introduced by the changeset. In file scope mode, all issues in the reviewed files are in scope.
- Skills should avoid side effects outside their domain. Leave cross-cutting concerns (e.g., staging files) to a dedicated skill.
- Steps that primarily run a skill use "Run `/skill-name` Skill" for headings and "Run `/skill-name` skill" for task tracking items. Steps with their own logic use human-readable names (e.g., "Deterministic Cleanup", "Ship It").
- Run `/dd-create-skill` when creating or editing skills
- When adding a new skill, update `claude/SKILL-INDEX.md` (add it to the appropriate category table) and update any relevant prose sections in README.md

## Harness Reference

Quick reference for the Claude Code harness. The prescriptive rules above derive from these facts; cross-edition porters should read this section before translating a Codex skill into Claude Code idioms.

**Tools (canonical names):**

- `TaskCreate` / `TaskUpdate` / `TaskList` / `TaskGet` — task tracking. Statuses: `pending`, `in_progress`, `completed`; `TaskUpdate` with `status: "deleted"` removes a task. Enabled by default only on Opus 4.7, Sonnet 4.6, Haiku 4.5, and earlier models; newer models need `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` (set by `SETUP.md`). A subagent has these tools only when its session has them.
- `AskUserQuestion` — structured user prompts. 1-4 questions per call, 2-4 options per question, "Other" free-form option appended automatically, optional `multiSelect`. Removed from every subagent's tool set, even when its `tools` field lists it (forks keep the parent's tools), so skills that can run as a subagent need a deterministic fallback.
- `Edit` / `Write` / `Read` / `NotebookEdit` — file operations. `Edit` requires the file to be read first.
- `Bash` — shell execution; supports `run_in_background` for long-running commands.
- `Skill tool` — invoke an installed skill by name.
- `Agent tool` — spawn a sub-agent (named `Task` before v2.1.63; `Task(...)` still works as an alias). The `subagent_type` field selects a specialized agent (built-ins include `Explore`, `Plan`, `general-purpose`, plus user-defined types). Sub-agents accept a `model` override (`sonnet`, `opus`, `haiku`, `fable`, a full model ID, or `inherit`).

**Sub-agents:** A sub-agent can spawn its own sub-agents up to three layers below the main conversation by default (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`; `1` disables nesting). At least 20 can run at once by default (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`), and there is no cap on the total spawned per session. Sub-agents use the conversation's model unless `model` is specified. Specialized agents have restricted tool subsets defined per agent type.

**Permission modes:** `default`, `acceptEdits`, `plan`, `auto`, `dontAsk`, `bypassPermissions`. Set via `--permission-mode`, Shift+Tab, or `permissions.defaultMode`. `auto` runs actions with a classifier reviewing them and is the default for interactive sessions in recent versions. `plan` mode blocks writes until plan approval. Per-tool allow and deny rules are separate from the mode.

**Skill discovery:**

- User-scope: `~/.claude/skills/`.
- Project-scope: `.claude/skills/` in the start directory and each parent up to the repository root; nested `<subdir>/.claude/skills/` load the first time Claude reads or edits a file there.
- Also: managed (enterprise) skills, `--add-dir` directories, and plugin skills (`<plugin>/skills/<name>/SKILL.md`).
- Skills invoked as `/skill-name`. In Claude Code, frontmatter `name` is optional (it defaults to the directory name) and `description` is recommended; Daily-Dev requires both (see the first rule above).

**CLAUDE.md hierarchy:** `CLAUDE.md` and `CLAUDE.local.md` load from the working directory and each directory above it; subdirectory files load on demand when Claude reads or edits a file there. `.claude/rules/` files are discovered recursively, and `@path` imports pull in other files. Project-root `CLAUDE.md` is the canonical project instruction file; `~/.claude/CLAUDE.md` is the user-global file. Claude Code reads `AGENTS.md` only when no `CLAUDE.md` or `CLAUDE.local.md` exists in the working directory or above, so in this repo `codex/AGENTS.md` is not loaded (`codex/CLAUDE.md` exists) and the root `CLAUDE.md` deliberately does not import the root `AGENTS.md`, which repeats its content in Codex vocabulary.

**Hook system:** `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`, `SubagentStop`, `SessionStart`, and many others. Configured under `hooks` in the settings files. Command hooks receive the event as JSON on stdin; exit code 2 blocks the action for blocking events such as `PreToolUse`, `UserPromptSubmit`, and `Stop`.

**Config:** `~/.claude/settings.json` (user), `.claude/settings.json` (project), and `.claude/settings.local.json` (gitignored overrides). Managed settings and the `--settings` flag sit above them; precedence, highest first: managed, command line, project local, project, user. MCP servers and per-project state live in `~/.claude.json`.

## Harness Vocabulary

When porting a Codex skill into this edition, translate Codex terms to Claude Code equivalents:

| Codex term | Claude Code term |
|---|---|
| `update_plan` (steps with `pending` / `in_progress` / `completed`) | `TaskCreate`, `TaskUpdate`, `TaskList` |
| `request_user_input` (Plan mode by default; Default mode requires the `default_mode_request_user_input` feature flag) | `AskUserQuestion` |
| `spawn_agent` / `wait_agent` | Agent tool (with optional `subagent_type`) |
| read/invoke installed skill instructions | Skill tool |
| `apply_patch` (V4A diff envelope) | `Edit` / `Write` |
| `~/.agents/skills` | `~/.claude/skills` |
| `AGENTS.md` (Codex project instructions) | `CLAUDE.md` |
| `$skill-name` invocation | `/skill-name` invocation |
| "the invocation input" | `$ARGUMENTS` (Claude Code substitutes it in skill bodies; Codex does not) |
