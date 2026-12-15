# daily-dev

The `daily-dev` command-line tool installs, updates, configures, checks, repairs, and uninstalls Daily-Dev for Claude Code and Codex.

It is under construction. For now it has only `help` and `version`; install Daily-Dev with [SETUP.md](../SETUP.md).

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

`uv run pytest --snapshot-update` refreshes the help snapshots in `tests/__snapshots__/` after a deliberate change to the help text.
