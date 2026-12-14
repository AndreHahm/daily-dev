# Claude Edition

This directory is the Claude Code edition of Daily-Dev. The root [`CLAUDE.md`](../CLAUDE.md) covers project-wide context; this file adds edition-specific rules.

- Keep Claude Code tool vocabulary here: `TaskCreate`, `TaskList`, `AskUserQuestion`, the Skill tool, and Claude Agent tool phrasing are expected in this edition.
- Install/update paths point at `claude/skills/` and `~/.claude/skills/`.
- Claude peer review delegates to Codex. `/dd-peer-review` is the stable abstraction (uses `/dd-codex-exec` with a Daily-Dev-controlled prompt). `/dd-codex-exec` is the raw one-shot helper. `/dd-consult-codex` is the consultation helper. `/dd-codex-review` wraps Codex's built-in `codex review` CLI subcommand and has no Claude analog (Codex CLI exposes a review subcommand; Claude Code does not), so the Codex edition correctly has no `$claude-review` mirror.
- Codex-specific changes belong under [`../codex/`](../codex/), not here.
- [`docs/`](docs/) and [`mcp.json`](mcp.json) are Claude-edition material with no Codex counterpart; do not mirror them. [`docs/skill-loading-reasoning.md`](docs/skill-loading-reasoning.md) documents the reasoning behind the additions of both editions; update it whenever either edition's `ADDITIONS.md` changes.
- When changing a skill, the skill index, a convention, an addition, or a setup/update/migration file here, mirror the change to the parallel file in [`../codex/`](../codex/). Translate vocabulary via the Harness Vocabulary table in [`../codex/SKILL-CONVENTIONS.md`](../codex/SKILL-CONVENTIONS.md). The two editions track each other behaviorally; vocabulary differs but principles stay aligned. Drift between editions is the most common failure mode.
- After mirroring, run [`/dd-codex-exec`](skills/dd-codex-exec/SKILL.md) to have Codex review the Codex sibling against `../codex/SKILL-CONVENTIONS.md` and `../codex/AGENTS.md`. Independent cross-edition eyes catch vocabulary leaks and behavioral drift the same-edition reviewer cannot see. Treat findings the same as a same-edition review (evaluate, apply).
