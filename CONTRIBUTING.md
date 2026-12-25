# Contributing

Daily-Dev skills improve through daily use. When Claude learns something that would make a skill better, `/dd-self-improve` detects it and offers to submit the change upstream via `/dd-contribute-daily-dev`.

## Setup

During [Daily-Dev setup](SETUP.md) (`daily-dev install` or the manual path), choose **Contribute (fork)** when asked your relationship to Daily-Dev. This sets `repoMode: "fork"` in `~/.daily-dev/config.json` and configures the remotes so PRs target the upstream repo.

If you already set up with clone mode, `daily-dev repo mode fork` converts your clone to a fork, and `/dd-contribute-daily-dev` and `daily-dev contribute submit` offer to do it for you.

## How It Works

1. **Use Daily-Dev normally.** Work on your project, run `/dd-finalize`, let `/dd-self-improve` extract lessons.
2. **`/dd-self-improve` detects skill improvements.** When a lesson would improve a daily-dev skill's instructions, it applies the change to your installed copy and, in fork or source mode, asks if you want to contribute it upstream.
3. **`/dd-contribute-daily-dev` handles the rest.** It stages the changes in `~/.daily-dev/repo/`, drafts a commit message and PR description with project-specific details scrubbed (no repo names, file paths, or business logic), and, after your approval, creates a PR (fork mode) or pushes directly to the upstream main branch (source mode, for maintainers). Your installs stay at their release: the change reaches them with the next release, or now through `daily-dev update --to <sha>`.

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
- Run the pre-commit hooks. `.pre-commit-config.yaml` holds file checks, gitleaks, actionlint, zizmor, Ruff for `cli/`, ShellCheck, and shfmt (`-i 2 -ci -bn`). Run `prek install` once so they check each commit, or `prek run --all-files` to check the whole tree as CI does.
- Check the CLI. After changing a file in `cli/`, run `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run ty check`, and `uv run pytest -n auto --cov` from `cli/`. The uv version is pinned in `cli/pyproject.toml`, and coverage must stay at 85% or above. A change to a module in `cli/src/daily_dev/ops/` also updates the `SETUP.md` step that links it, in both editions, so the manual path keeps doing what the CLI does.
- Run the consistency check. `scripts/check-dd-repo.py` checks frontmatter, index coverage, edition parity (including identical copies of a script bundled in several skills), continuation lines, cross-edition vocabulary, links, that no skill turns off model invocation, and that every Codex skill file too long for one Codex tool output is listed with how it is read. GitHub Actions runs it, the hook tests, the setup and update block tests, the pre-commit hooks, and a dependency audit of `cli/uv.lock` on every pull request; when a skill or hook is deliberately one edition only, add it to the script's edition-only list with a reason.

## Releases

One version covers the `daily-dev` CLI and both editions' skills. Each release is a `vX.Y.Z` tag with a GitHub release, and [release-please](https://github.com/googleapis/release-please) manages them (`.github/workflows/release-please.yml`, `release-please-config.json`, `.release-please-manifest.json`):

- After each push to `main`, release-please opens or updates one release PR. That PR bumps the version in `cli/pyproject.toml` and `cli/uv.lock` and adds a `CHANGELOG.md` section built from the commit subjects since the last release.
- Merging the release PR creates the `vX.Y.Z` tag and the GitHub release, with that changelog section as the notes. Nothing is released until someone merges it.
- Releasing is its own decision, never the last step of shipping a change. A change is done when its own pull request is merged; the release PR stays open and collects every merge that follows, so one release summarizes a batch of changes. The maintainer merges it, at most once a week unless a fix cannot wait. An agent never merges it.
- Commit subjects are the changelog, so the squash title of every PR is a [conventional commit](https://www.conventionalcommits.org/) written for readers: `feat:`, `fix:`, `perf:`, `revert:` and breaking changes appear in the changelog and start a release PR, while types such as `test:`, `docs:` and `chore:` do not.
- Below 1.0, a breaking change bumps the minor version and every other release bumps the patch. To pick a version explicitly, set `release-as` in `release-please-config.json`, merge the release PR it produces, then remove `release-as` again before the next `feat:` or `fix:` lands.
- The first release is `0.1.0` (`initial-version`). After it, `.release-please-manifest.json` records the latest released version.

The workflow runs only in AndreHahm/daily-dev and authenticates as a GitHub App, because a release PR opened with the default `GITHUB_TOKEN` would start no CI. Setting it up is a one-time job for the maintainer:

1. Create a GitHub App that has the Contents, Issues, and Pull requests permissions (read and write) and no webhook, and install it on this repository only.
2. Add its client ID and a private key as the repository secrets `RELEASE_APP_CLIENT_ID` and `RELEASE_APP_PRIVATE_KEY`.
3. When the repository's plan allows rulesets (GitHub Pro, or a public repository), add a tag ruleset for `v*` that blocks creating, updating, and deleting matching tags, with the app as the only bypass actor, so a release tag can come only from a merged release PR. Without it, anyone who can push can also push a `v*` tag, so do not create release tags by hand.

Until the app and its secrets exist, the workflow fails on every push to `main`, so set them up before the workflow is merged.
