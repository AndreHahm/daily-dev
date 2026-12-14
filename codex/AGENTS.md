# Codex Edition

This directory is the Codex edition of Daily-Dev. The root [`AGENTS.md`](../AGENTS.md) covers project-wide context; this file adds edition-specific rules.

- Read [`SKILL-CONVENTIONS.md`](SKILL-CONVENTIONS.md) before editing any skill or doc in this tree — it has the prescriptive rules and the harness reference.
- Use Codex-native vocabulary and tool contracts. Do not introduce Claude Code control primitives such as `TaskCreate`, `TaskList`, `AskUserQuestion`, or Claude Agent tool instructions except inside explicit mapping docs.
- Install/update paths point at `codex/skills/` (source) and `~/.agents/skills/` (user-scope install location per Codex's `core-skills` loader).
- `$dd-peer-review` is the stable abstraction; in this edition it delegates to Claude through `$dd-claude-print`. `$dd-claude-print` is the raw one-shot helper and `$dd-consult-claude` the consultation helper. The Claude edition's `/dd-codex-review` wraps Codex's built-in `codex review` subcommand and has no counterpart here, because Claude Code has no review subcommand.
- This edition has no `docs/` folder. [`../claude/docs/skill-loading-reasoning.md`](../claude/docs/skill-loading-reasoning.md) documents the reasoning behind both editions' additions; when changing [`ADDITIONS.md`](ADDITIONS.md), update it too.
- Claude-specific changes belong under [`../claude/`](../claude/), not here.
- When changing a skill, the skill index, a convention, an addition, or a setup/update/migration file here, mirror the change to the parallel file in [`../claude/`](../claude/). Translate vocabulary via the Harness Vocabulary table in [`../claude/SKILL-CONVENTIONS.md`](../claude/SKILL-CONVENTIONS.md). The two editions track each other behaviorally; vocabulary differs but principles stay aligned. Drift between editions is the most common failure mode.
- After mirroring, run [`$dd-claude-print`](skills/dd-claude-print/SKILL.md) to have Claude review the Claude sibling against `../claude/SKILL-CONVENTIONS.md` and `../claude/CLAUDE.md`. Independent cross-edition eyes catch vocabulary leaks and behavioral drift the same-edition reviewer cannot see. Treat findings the same as a same-edition review (evaluate, apply).
