# Contributing

Daily-Dev skills improve through daily use. When Claude learns something that would make a skill better, `/self-improve` detects it and offers to submit the change upstream via `/contribute-daily-dev`.

## Setup

During [Daily-Dev setup](SETUP.md), choose **Contribute (fork)** when asked your relationship to Daily-Dev. This sets `repoMode: "fork"` in `~/.daily-dev/config.json` and configures the remotes so PRs target the upstream repo.

If you already set up with clone mode, `/contribute-daily-dev` will offer to help convert your clone to a fork.

## How It Works

1. **Use Daily-Dev normally.** Work on your project, run `/finalize`, let `/self-improve` extract lessons.
2. **`/self-improve` detects skill improvements.** When a lesson would improve a daily-dev skill's instructions, it applies the change to your installed copy and, in fork or source mode, asks if you want to contribute it upstream.
3. **`/contribute-daily-dev` handles the rest.** It stages the changes in `~/.daily-dev/repo/`, drafts a commit message and PR description with project-specific details scrubbed (no repo names, file paths, or business logic), and, after your approval, creates a PR (fork mode) or pushes directly to the upstream main branch (source mode, for maintainers).

You can also run `/contribute-daily-dev` (Claude) or `$contribute-daily-dev` (Codex) directly if you've manually edited a skill in `~/.daily-dev/repo/claude/skills/` or `~/.daily-dev/repo/codex/skills/`.

## Privacy

Contribution messages go through a privacy filter before submission. They describe *what* changed and *why* in general terms, without revealing anything about your project.

## Guidelines

- One concern per PR. If you improved multiple unrelated skills, `/contribute-daily-dev` creates separate branches.
- The "why" matters. Contributions include context about what was missing or wrong so the maintainer can evaluate the change.
- Skill conventions apply. See [CLAUDE.md](CLAUDE.md) (Claude Code) or [AGENTS.md](AGENTS.md) (Codex) for project-wide context, and the per-edition [`claude/SKILL-CONVENTIONS.md`](claude/SKILL-CONVENTIONS.md) or [`codex/SKILL-CONVENTIONS.md`](codex/SKILL-CONVENTIONS.md) for the edition you're contributing to.
- Keep the editions in sync. A change to a skill, convention, addition, or setup/update/migration file in one edition needs the matching change in the other, in that edition's vocabulary. `/contribute-daily-dev` checks the sibling file before staging.
