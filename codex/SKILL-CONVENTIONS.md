# Codex Skill Conventions

This file holds Daily-Dev conventions for the Codex edition. The Claude Code edition has its own conventions in `claude/SKILL-CONVENTIONS.md`. General skill-authoring principles (applicable to any skill, in any project) live in `codex/skills/dd-create-skill/references/best-practices.md`. When adding guidance, place daily-dev-specific rules here and general principles there; when a rule fits both, prefer the narrower home.

- Codex `SKILL.md` frontmatter has `name` and `description`; descriptions include trigger phrases.
- Daily-Dev names carry the `dd-` prefix: every skill folder and its frontmatter `name` (`dd-finalize`, invoked as `$dd-finalize`), and any agent, hook, or standalone script Daily-Dev ships (for example an agent named `dd-reviewer` or the hook script `dd-secret-guard.sh`). The prefix keeps Daily-Dev's names apart from built-in commands and other skill collections installed in the same folders. Scripts bundled in a skill's `scripts/` folder need no prefix, because the skill folder already scopes them.
- Hook scripts live in `codex/hooks/`. Setup installs them to `~/.daily-dev/hooks/codex/` and registers them in the user-level `~/.codex/hooks.json`, and the user must trust them in `/hooks` before Codex runs them. Daily-Dev records what it enabled under a `codex.<feature>` key in `~/.daily-dev/config.json`, and updates change only its own entries. Hooks fail open: when a dependency is missing or the input is unexpected, they exit 0 without output. Rules that need a test go in `scripts/test-dd-hooks.sh`; run it after changing a hook. `scripts/test-dd-setup-blocks.py` runs the setup and update blocks that edit hooks or config as shipped; run it after changing one.
- Skills should not reference which pipelines call them (stay self-contained).
- Skills stay domain-generic. Session-specific examples belong in project instructions or memory, not in a shared Daily-Dev skill.
- Workflow skills compose child skills by name, but do not inline the child skill's implementation details — including downstream CLI commands, tool-specific flags, or enumerations of the child's internal step sequence ("X loads A, executes B, runs C"). The child skill's documented interface is the abstraction boundary. Step-sequence leaks let the agent treat the enumeration as instructions and skip invoking the child. When extracting inline logic into a new child skill, delete the explanatory prose from the parent rather than migrating it. In place of those details, state what the delegating step needs: the condition that must hold, the facts about the child skill that the agent cannot work out on its own (for example, that a shipping skill pushes the whole branch), and the safe direction when the condition cannot be established. Only the skill that owns a mechanism spells out its commands.
- Workflow skills use Codex plan tracking (`update_plan` when available) for multi-step execution. Skills that chain multiple skill invocations sequentially must have a `## Task Tracking` section covering the full workflow; each loaded skill displaces the parent's continuation context, and without a persistent plan the agent loses track of remaining steps.
- Body steps should match plan entries one-to-one. If the plan lists three skill invocations as separate entries, the body must have three numbered steps, not one bundled step with sub-bullets.
- Child skills that return findings should frame their final step as the same Codex agent continuing the active workflow. Avoid "caller", "main agent", "return to", or "hand off" phrasing that encourages an end-of-turn response.
- Child skills invoked by workflow skills should end the final numbered step by telling Codex to update or check the active plan and proceed to any remaining task. Reference skills without numbered steps do not need this line. The Claude edition backs its equivalent line with an optional Stop hook that reads Claude Code's task files; the Codex edition has no such hook, because Codex does not store plan state in files a hook could check. Its optional `dd-compact-reminder.sh` hook only reminds the agent to restore the plan after a compaction, so this line remains the main safeguard here. The line is a workaround, so it carries an exit condition: remove it only after a control run without it, counted in tool calls rather than narration, continues the parent workflow on the current Codex, and then remove it from every skill in one change, never one skill at a time.
- User choice gates should ask the user directly. If a structured user-input tool is available in the current mode, use it for concise option sets, with the recommended option first and labeled "(Recommended)". Output any content the user needs to decide (a plan, a diff summary, drafts) as text before asking.
- When a step ends the workflow early (nothing to do, the user declines, a precondition fails), call `update_plan` with a shortened step list that omits the remaining steps, then still end with the continuation line so a parent workflow continues.
- Parallel or delegated work uses `spawn_agent` / `wait_agent`, passing the model and effort from the `subagents.codex.*` settings; unset, the sub-agent inherits the parent's.
- Codex caps sub-agent fan-out at `agents.max_threads` (Codex default 6, Daily-Dev's `codex/SETUP.md` recommends 16) and nesting at `agents.max_depth` (default 1). A sub-agent cannot itself spawn sub-agents under the default config — when a child skill is invoked via `spawn_agent`, that child must complete its work without further `spawn_agent` calls of its own.
- Do not hardcode Claude model names such as `opus` in Codex skills. If a sub-agent is used, inherit the current model unless the `subagents.codex.*` settings or the user name one.
- Skills must not request elevated sandbox or approval modes for routine work. Do not instruct the user to pass `--dangerously-bypass-approvals-and-sandbox` / `--yolo` or set `sandbox_mode = "danger-full-access"`. Read-only and `workspace-write` are sufficient for every Daily-Dev skill at runtime; peer-review and consultation skills explicitly run read-only. Setup, update, and `$dd-contribute-daily-dev` are exempt because they intentionally write to user-scope paths (`~/.agents/skills`, `~/.daily-dev/`, `~/.codex/`); their instructions cover the wider scope explicitly.
- When a skill step delegates to another skill inside a Codex sub-agent, say "spawn a Codex sub-agent" and "instruct it to read and follow `$skill-name` from the installed skill directory." Vague phrasing like "spawn a sub-agent to run the `$skill-name` skill" lets the global rule about reading SKILL.md before acting override the sub-agent wrapping, causing the skill to load in the parent agent instead.
- A skill step that delegates to a sub-agent states the goal, the inputs (files, scope, findings), the constraints (read-only, which files it may touch), and the expected output format. The sub-agent starts with no conversation context. Also pass the user's constraints that bound the sub-agent's work, a stop condition scoped to that work (what to hold, what may continue, and that finished work stays), and a request to report anything that did not go as briefed: refused actions, scope overruns, and skipped or unverified steps.
- When a skill delegates specialized work to a sub-agent (not another skill), instruct it to read a reference file at `references/<role>.md` for its specialty. This keeps Daily-Dev skills harness-agnostic. Examples: `$dd-create-skill` uses `references/skill-reviewer.md`, `$dd-survey-patterns` uses `references/pattern-surveyor.md`.
- Skills call their bundled scripts as `<skill-dir>/scripts/<name>`, never by a path relative to the current working directory, which is the user's project rather than the skill directory.
- Temporary files and directories in a skill's commands get a full template: `mktemp -d "${TMPDIR:-/tmp}/daily-dev-<name>.XXXXXX"`, never a bare `mktemp`, `mktemp -d`, or `mktemp -t <prefix>`. On macOS those three put the file in the per-user `/var/folders/.../T` directory and read `$TMPDIR` only when that lookup fails, so they ignore a `$TMPDIR` that a sandbox points elsewhere; a full template is used as given (Apple shell_cmds `mktemp/mktemp.c` and `mktemp.1`, unchanged since shell_cmds-187 of 2015, checked 2026-12-15). A temporary copy that replaces a file is written beside that file, so the `mv` is a rename on one filesystem.
- A skill reads each setting at or before the step that uses it, close enough that the read is still in view at that step: it runs `~/.daily-dev/bin/dd-config get <key>...` and lists each key with the value it uses when the resolver is not installed, written as `` `key` (default `value`) `` or `` `key` (default unset) ``. That fallback equals the key's default in `config/config.schema.json`, the key's `x-usedBy` lists the skill, and both editions of the skill read the same keys apart from `subagents.<edition>`; `scripts/check-dd-repo.py` checks all three. On exit 0, use the values and report the output's `warnings` to the user in one line. On exit 1, a key the installed resolver does not know yet, use the stated defaults and say that Daily-Dev needs updating. On exit 2, stop with the error. `artifactRoot` fails closed: on any non-zero exit, or when the resolver is missing while the repository has a `.daily-dev.json`, stop instead of using its default. Only the resolver and `$dd-config` know the layer files, so a skill never reads them itself. A request in the prompt for one run overrides a setting. When a setting answers a question the skill would otherwise ask, say so in one line.
- Daily-Dev skills stay model-invocable, because skills invoke each other: never set `disable-model-invocation: true` in a skill's frontmatter or `policy.allow_implicit_invocation: false` in a Codex skill's `agents/openai.yaml`. Each flag hides the skill from the model on its harness, so a calling skill's step cannot load it. Keep a skill from triggering too often through the condition in its description instead. `scripts/check-dd-repo.py` enforces this.
- A skill that tells the agent to read a file larger than about 36 KB of prose says to read it in line ranges, because Codex drops the middle of a long tool output (see Harness Reference). A read counts only when its output carries no truncation warning. `scripts/check-dd-repo.py` fails when a Codex skill Markdown file over that size is missing from its list of large files, where each entry says how the file is read.
- Skills communicate through standard interfaces: git staging area, PR state, and file conventions under `.daily-dev/`.
- Skills should be context-agnostic: accept context that was passed in but determine their own when called standalone.
- Analysis review skills accept a standardized scope interface: a diff command or a file/directory list. In diff mode, only flag issues introduced by the changeset. In file scope mode, all issues in the reviewed files are in scope.
- Skills should avoid side effects outside their domain. Leave cross-cutting concerns such as staging files to dedicated skills.
- Steps that primarily run a skill use "Run `$skill-name` Skill" for headings and "Run the `$skill-name` skill" in plan entries.
- Run `$dd-create-skill` when creating or editing Codex skills.
- When adding a new Codex skill, update `codex/SKILL-INDEX.md` (add it to the appropriate category table) and update any relevant prose sections in the root README.

## Harness Reference

Quick reference for the Codex CLI harness. The prescriptive rules above derive from these facts; cross-edition porters should read this section before translating a Claude skill into Codex idioms. Check a claim about the Codex CLI, Claude Code, or another outside tool, here or in any other Daily-Dev file, against the tool itself (a run, its source, or its own documentation), not against what others say about it. When adding or changing a claim, record the tool version and date it was verified on, as the `$ARGUMENTS` row below does. Give a claim that something does not exist the same record, because it goes stale without breaking anything, and recheck it when editing the text around it.

**Tools (canonical names):**

- `update_plan` — task tracking. Each entry is `{step, status}` where status is `pending`, `in_progress`, or `completed`. At most one step in_progress at a time. Off by default since Codex 0.152.0; `tools.update_plan.enabled = true` in `config.toml` turns it on (set by `codex/SETUP.md` Step 1). In code mode the model calls it as `tools.update_plan` inside the `exec` tool.
- `apply_patch` — file edits in the V4A diff envelope (`*** Begin Patch` / `*** Add File:` / `*** Update File:` / `*** Delete File:` / `@@` hunks).
- `request_user_input` — structured user prompts. 1-3 questions per call, 2-3 options per question, "Other" free-form option appended automatically. Available in Plan mode by default; Default mode requires the `default_mode_request_user_input` feature flag (currently `Stage::UnderDevelopment`, off by default — see `codex/SETUP.md` Step 4).
- `spawn_agent` / `wait_agent` / `close_agent` / `resume_agent` / `send_input` — sub-agent control (Codex multi-agents v1). Spawned agents inherit the parent model and effort unless `model` or `reasoning_effort` is set explicitly; multi-agents v1 always exposes both parameters, and v2 only behind `multi_agent_v2.expose_spawn_agent_model_overrides` (openai/codex `codex-rs/core/src/tools/spec_plan.rs` and `multi_agents_spec.rs` at ad43b59f, checked 2026-12-15). Daily-Dev targets v1 only; Codex's v2 surface (`features.multi_agent_v2`, with `send_message` / `followup_task` / `list_agents` for inter-agent messaging) is feature-flagged off and mutually exclusive with `agents.max_threads`, which Daily-Dev's `codex/SETUP.md` Step 5 sets.

**Sub-agent limits:** `agents.max_threads` Codex default is 6 (parallel cap); Daily-Dev's `codex/SETUP.md` recommends raising to 16. `agents.max_depth` defaults to 1 (a sub-agent cannot itself call `spawn_agent` under defaults).

**Sandbox modes:** `read-only`, `workspace-write`, `danger-full-access`. Bypass flag is `--dangerously-bypass-approvals-and-sandbox` (alias `--yolo`).

**Approval policies:** `on-request` (default) and `never`, both also available as `--ask-for-approval`; `on-failure` is accepted as an alias of `on-request`. `granular` is configured in `config.toml` with per-category settings, not as a plain string. `untrusted` is no longer supported: Codex rejects it with an error.

**Skill discovery:**

- User-scope: `~/.agents/skills/` (canonical per Codex `core-skills` loader).
- Project-scope: `.agents/skills/` walked from project root down to cwd; closer directories take precedence.
- Admin-scope: `/etc/codex/skills/`.
- `policy.allow_implicit_invocation: false` in a skill's `agents/openai.yaml` keeps the skill out of the list the model sees; the documented way to load it is a user's `$skill-name` mention (Codex `codex-rs/skills` source and skill-creator reference, checked 2026-12-14).
- Skills invoked as `$skill-name` (slash form also works); `SKILL.md` frontmatter requires `name` and `description`.

**Tool output:** one tool output keeps a fixed number of tokens and drops the middle; for prose that came to about 40 KB. A single `cat` of a 56,571-byte file returned 40,860 bytes, opening with `Warning: truncated output (original token count: 14143)`, with the start and end of the file and the middle missing (codex-cli 0.173.0, checked 2026-12-14).

**AGENTS.md hierarchy:**

- Global: `~/.codex/AGENTS.md` (with optional `AGENTS.override.md` to replace).
- Project: walked from project root down to cwd. `AGENTS.override.md` at any level *replaces* the `AGENTS.md` at that level (not additive).
- Combined cap: `project_doc_max_bytes` = 32 KiB by default.

**Config:** `~/.codex/config.toml` (user) and `.codex/config.toml` (project).

**Hook system:**

- Lifecycle command hooks, on by default. Events: `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `PreModelRequest`, `PostModelRequest`, `PreToolUse`, `PermissionRequest`, `PostToolUse`, `PreCompact`, `PostCompact`, `SubagentStart`, `SubagentStop`, `Stop`, and `Interrupt`.
- Configured in a `hooks.json` file in each config folder (user `$CODEX_HOME/hooks.json`, by default `~/.codex/hooks.json`; project `.codex/hooks.json`, loaded only for trusted projects; system `/etc/codex/hooks.json`) or inline under `[hooks]` in `config.toml`. Plugins can ship their own `hooks/hooks.json`. `/hooks` lists and manages them.
- Each event holds matcher groups: an optional `matcher` regex, whose meaning depends on the event (the tool name for tool events, for example `^Bash$` or `^apply_patch$`; some events ignore it), and `type: "command"` handlers with a `command` and an optional `timeout`.
- Command hooks receive the event as JSON on stdin. With exit code 2 and a reason on stderr, `PreToolUse` blocks the pending tool call, `PostToolUse` feeds the reason back after the call has already run, and `Stop` continues the turn with the reason as a prompt. Other exit codes and output handling vary by event.
- Trust: built-in hooks always run, and managed hooks are trusted by policy. Non-managed hooks, such as user, project, and plugin hooks, run only after the user trusts them in `/hooks`, which records a `trusted_hash` under `hooks.state` in the user `config.toml`; a changed hook needs review again. Unlike Claude Code, a newly added or changed non-managed hook is skipped until the user trusts it.

## Harness Vocabulary

Use Codex vocabulary in `codex/skills/`:

| Claude Code term | Codex term |
|---|---|
| `TaskCreate`, `TaskUpdate`, `TaskList` | `update_plan` (steps with `pending` / `in_progress` / `completed`; one step in_progress at a time) |
| `AskUserQuestion` | `request_user_input` (Plan mode by default; Default mode requires the `default_mode_request_user_input` feature flag) |
| `Agent tool` | Codex sub-agent tools (`spawn_agent` / `wait_agent`) when permitted |
| `Skill tool` | read/invoke the installed skill instructions |
| `Edit` / `Write` | `apply_patch` (V4A diff envelope) |
| `~/.claude/skills` | `~/.agents/skills` |
| `CLAUDE.md` | `AGENTS.md` for Codex-facing project instructions |
| `/skill-name` invocation | `$skill-name` invocation |
| `$ARGUMENTS` in a skill body | "the invocation input (the text after the skill name, from the user or a calling skill)". Codex injects SKILL.md bodies verbatim and leaves `$ARGUMENTS` unsubstituted (verified with codex-cli 0.173.0 on 2026-12-14: the session log showed the literal token). |
