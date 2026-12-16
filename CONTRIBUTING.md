# Contributing

Daily-Dev skills improve through daily use. When Claude learns something that would make a skill better, `/dd-self-improve` detects it and offers to submit the change upstream via `/dd-contribute-daily-dev`.

## Setup

During [Daily-Dev setup](SETUP.md) (`daily-dev install` or the manual path), choose **Contribute (fork)** when asked your relationship to Daily-Dev. This sets `repoMode: "fork"` in `~/.daily-dev/config.json` and configures the remotes so PRs target the upstream repo.

If you already set up with clone mode, `daily-dev upstream mode fork` converts your clone to a fork, and `/dd-contribute-daily-dev` offers to do it for you.

## How It Works

1. **Use Daily-Dev normally.** Work on your project, run `/dd-finalize`, let `/dd-self-improve` extract lessons.
2. **`/dd-self-improve` detects skill improvements.** When a lesson would improve a daily-dev skill's instructions, it applies the change to your installed copy and, in fork or source mode, asks if you want to contribute it upstream.
3. **`/dd-contribute-daily-dev` handles the rest.** It stages the changes in `~/.daily-dev/repo/`, drafts a commit message and PR description with project-specific details scrubbed (no repo names, file paths, or business logic), and, after your approval, creates a PR (fork mode) or pushes directly to the upstream main branch (source mode, for maintainers).

You can also run `/dd-contribute-daily-dev` (Claude) or `$dd-contribute-daily-dev` (Codex) directly if you've manually edited a skill in `~/.daily-dev/repo/claude/skills/` or `~/.daily-dev/repo/codex/skills/`.

## Privacy

Contribution messages go through a privacy filter before submission. They describe *what* changed and *why* in general terms, without revealing anything about your project.

## Guidelines

- One concern per PR. If you improved multiple unrelated skills, `/dd-contribute-daily-dev` creates separate branches.
- The "why" matters. Contributions include context about what was missing or wrong so the maintainer can evaluate the change.
- Skill conventions apply. See [CLAUDE.md](CLAUDE.md) (Claude Code) or [AGENTS.md](AGENTS.md) (Codex) for project-wide context, and the per-edition [`claude/SKILL-CONVENTIONS.md`](claude/SKILL-CONVENTIONS.md) or [`codex/SKILL-CONVENTIONS.md`](codex/SKILL-CONVENTIONS.md) for the edition you're contributing to.
- Keep the editions in sync. A change to a skill, convention, addition, or setup/update/migration file in one edition needs the matching change in the other, in that edition's vocabulary. `/dd-contribute-daily-dev` checks the sibling file before staging.
- Test hooks and presets. After changing a file in `claude/hooks/`, `codex/hooks/`, or `claude/presets/`, run `scripts/test-dd-hooks.sh` and extend it to cover the change.
- Test the settings blocks. The `daily-dev` CLI implements setup and update, but `SETUP.md` and `UPDATE.md` (either edition) still ship manual shell blocks. After changing one that edits `settings.json`, `hooks.json`, or `config.json`, run `scripts/test-dd-setup-blocks.py`. It runs the blocks as shipped under a scratch `HOME` and checks that the user's own hooks and rules survive; extend it when you add such a block.
- Check the CLI. After changing a file in `cli/`, run `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run ty check`, and `uv run pytest --cov` from `cli/`. The uv version is pinned in `cli/pyproject.toml`, and coverage must stay at 85% or above. A change to a module in `cli/src/daily_dev/ops/` also updates the `SETUP.md` step that links it, in both editions, so the manual path keeps doing what the CLI does.
- Run the consistency check. `scripts/check-dd-repo.py` checks frontmatter, index coverage, edition parity (including identical copies of a script bundled in several skills), continuation lines, cross-edition vocabulary, links, that no skill turns off model invocation, and that every Codex skill file too long for one Codex tool output is listed with how it is read. GitHub Actions runs it, the hook tests, the setup and update block tests, and shellcheck (hooks, repo scripts, and the shell scripts bundled in skills) on every pull request; when a skill or hook is deliberately one edition only, add it to the script's edition-only list with a reason.
