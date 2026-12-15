# daily-dev

The `daily-dev` command-line tool installs, updates, configures, checks, repairs, and uninstalls Daily-Dev for Claude Code and Codex.

It is under construction. It has `install`, `init`, `help`, and `version` so far; the other commands are still on the manual path in [SETUP.md](../SETUP.md).

## Install

The tool needs [uv](https://docs.astral.sh/uv/). `uv tool install` ignores `uv.lock`, so pin the dependencies with `constraints.txt`:

```sh
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
uv tool install --constraints ~/.daily-dev/repo/cli/constraints.txt ~/.daily-dev/repo/cli
daily-dev install
```

`daily-dev install` asks the questions SETUP.md asks, then installs one or both editions (`--edition claude|codex|all`) in User or Repository scope (`--scope`, `--root`). It is safe to repeat: a second run reports no changes, and a run that stopped partway resumes. `daily-dev init` prepares one repository's settings, as `/dd-config init` does.

For agents and scripts:

- `--json` prints one JSON object; `--dry-run` lists the changes without writing them.
- `--answers FILE` answers questions from a JSON object of question id to answer, and `--yes` takes each recommended answer (an earlier recorded choice where there is one). Questions of one edition are named `<edition>.<id>`, such as `claude.secretProtection`.
- Without a terminal, a question with no answer ends the run with exit 4 and lists every open question.
- Questions only the user may answer (project trust, team settings, reinstalling the tool itself) never take `--yes`; an answers file carries them only with `--confirm-user-answers`.

## Development

The tool needs [uv](https://docs.astral.sh/uv/) at the version pinned in `pyproject.toml` (`[tool.uv] required-version`). Run these from this folder:

```sh
uv sync --locked
uv run daily-dev --help
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest --cov
```

`uv run pytest --snapshot-update` refreshes the snapshots in `tests/__snapshots__/` and `tests/install/__snapshots__/` after a deliberate change to the help text or to the files install generates.

After a change to `uv.lock`, regenerate `constraints.txt` with `uv export --frozen --no-dev --no-emit-project --format requirements-txt -o constraints.txt`; CI checks that it matches.
