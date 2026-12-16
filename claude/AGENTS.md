# Claude Edition (Cross-Edition Lookup)

You are working in the Claude Code edition tree. The default Claude Code instructions in this directory live in [`CLAUDE.md`](CLAUDE.md), which Codex does not auto-load. Read it before editing.

## Read Before Editing

- [`CLAUDE.md`](CLAUDE.md) — Claude edition rules and overlay
- [`SKILL-CONVENTIONS.md`](SKILL-CONVENTIONS.md) — Claude skill conventions, plus a "Harness Reference" section with tool names, sub-agent limits, permission modes, skill discovery, the CLAUDE.md hierarchy, hooks, and settings layers, and a "Harness Vocabulary" table that translates Codex terms into Claude Code equivalents
- [`ADDITIONS.md`](ADDITIONS.md) — Claude-specific user instructions

## Vocabulary

Use Claude Code vocabulary in `claude/skills/`: `TaskCreate` / `TaskList` for plan tracking, `AskUserQuestion` for user gates, the Skill tool for invoking skills, `~/.claude/skills` for the install path, `CLAUDE.md` for project instructions. The full Codex→Claude mapping is in [`SKILL-CONVENTIONS.md`](SKILL-CONVENTIONS.md) under "Harness Vocabulary". Do not introduce Codex primitives here.

## Cross-Edition Sync

When changing a skill, the skill index, a convention, an addition, or a setup/update/migration file here, check whether the parallel file in [`../codex/`](../codex/) needs the same change. The two editions track each other behaviorally; vocabulary differs but principles stay aligned. Drift between editions is the most common failure mode. Setup and update behavior lives in the `daily-dev` CLI in [`../cli/`](../cli/), shared by both editions: change it there, then bring the setup/update/migration files of both editions in line, starting with the `SETUP.md` step that links the changed `ops/` module.

[`docs/`](docs/) is Claude-edition material with no Codex counterpart; do not mirror it. [`mcp.json`](mcp.json) is the one list of optional MCP servers that both editions' setup installs (Codex translates it to `[mcp_servers]` tables), so keep its entries free of secrets and its server names in step with the `mcpServers` keys in [`../config/config.schema.json`](../config/config.schema.json). When changing [`ADDITIONS.md`](ADDITIONS.md) in either edition, also update [`docs/skill-loading-reasoning.md`](docs/skill-loading-reasoning.md), which documents the reasoning behind both editions' additions.
