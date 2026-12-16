# Codex Edition (Cross-Edition Lookup)

You are working in the Codex edition tree. The default Codex instructions in this directory live in [`AGENTS.md`](AGENTS.md). Claude Code does not load it here, because it reads `AGENTS.md` only when no `CLAUDE.md` exists, and this file does. Read it before editing.

## Read Before Editing

- [`AGENTS.md`](AGENTS.md) — Codex edition rules and overlay
- [`SKILL-CONVENTIONS.md`](SKILL-CONVENTIONS.md) — Codex skill conventions, plus a "Harness Reference" section with tool names, sandbox/approval modes, sub-agent limits, and skill/AGENTS.md hierarchies, and a "Harness Vocabulary" table that translates Claude Code terms into Codex equivalents
- [`ADDITIONS.md`](ADDITIONS.md) — Codex-specific user instructions

## Vocabulary

Use Codex vocabulary in `codex/skills/`: `update_plan` instead of `TaskCreate`, `apply_patch` instead of Edit, `~/.agents/skills` instead of `~/.claude/skills`, `AGENTS.md` instead of `CLAUDE.md`, `$skill-name` invocation form. The full mapping is in [`SKILL-CONVENTIONS.md`](SKILL-CONVENTIONS.md) under "Harness Vocabulary". Do not introduce Claude Code primitives here.

## Cross-Edition Sync

When changing a skill, the skill index, a convention, an addition, or a setup/update/migration file here, check whether the parallel file in [`../claude/`](../claude/) needs the same change. The two editions track each other behaviorally; vocabulary differs but principles stay aligned. Drift between editions is the most common failure mode. Setup and update behavior lives in the `daily-dev` CLI in [`../cli/`](../cli/), shared by both editions: change it there, then bring the setup/update/migration files of both editions in line, starting with the `SETUP.md` step that links the changed `ops/` module.

This edition has no `docs/` folder. When changing [`ADDITIONS.md`](ADDITIONS.md), also update [`../claude/docs/skill-loading-reasoning.md`](../claude/docs/skill-loading-reasoning.md), which documents the reasoning behind both editions' additions.
