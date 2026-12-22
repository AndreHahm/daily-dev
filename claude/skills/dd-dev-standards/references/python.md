# Python

The toolchain for Python 3.13 and later. uv manages interpreters, environments, dependencies, builds, and scripts; Ruff lints and formats; ty checks types; pytest with pytest-cov runs the tests; pip-audit checks dependencies for known vulnerabilities. Checked with uv 0.13.15, Ruff 0.17.8, ty 1.5.0, pytest 9.2.0, pytest-cov 7.1.0, and pip-audit 2.10.1 on 2026-12-21. On 2026-12-22, Ruff's `S` rules and its notebook support were checked with Ruff 0.17.8, ty's notebook support with ty 1.5.0, the pytest strictness and warning settings with pytest 9.2.0, branch coverage with pytest-cov 7.1.0, and the nbstripout hook with nbstripout 0.9.2. The hypothesis guidance has no checked version yet.

## Project Setup

- Create an application with `uv init --app <name>` and a library or distributable package with `uv init --package <name>`. Keep packages in the `src/` layout that `--package` creates.
- Declare `requires-python = ">=3.13"`, and pin the interpreter that development and CI use with `uv python pin <version>`, which writes `.python-version`.
- Add the development tools, with Ruff pinned exactly because a Ruff release can change formatting and add rules: `uv add --group dev ruff==<version> ty pytest pytest-cov`.
- Build pure-Python packages with the `uv_build` backend that `uv init --package` writes. A package with compiled extensions uses the backend of its extension toolchain: maturin for Rust, scikit-build-core for C and C++.
- Commit `uv.lock`. CI installs with `uv sync --locked`, which fails when the lockfile is out of date instead of rewriting it.

## Dependencies

- Add and remove dependencies with `uv add <package>` and `uv remove <package>`, and development tools with `uv add --group dev <package>`, so the manifest and the lockfile change together. Keep development tools in `[dependency-groups]` and reserve `[project.optional-dependencies]` for extras that users of the package install.
- Run every tool in the project environment with `uv run <command>`, and a one-off command that needs an extra package with `uv run --with <package> <command>`. Leave the environment unactivated, and manage packages only through uv's project commands: `pip`, `pipx`, and `uv pip` bypass the lockfile.
- Pin direct dependencies of an application exactly (`==`), and give a library's dependencies compatible lower bounds (`>=`).
- Audit after each change to `uv.lock` (an added, removed, or upgraded dependency) and before committing it, and in CI. Export the lockfile with hashes to a temporary path outside the work tree, then run pip-audit on the export:

  ```bash
  uv export --locked --format requirements-txt --no-emit-project -o <temporary-file>
  uvx pip-audit==<version> -r <temporary-file> --require-hashes --disable-pip
  ```

  Allow a reviewed advisory with `--ignore-vuln <id>`, and write why it is allowed next to the flag, wherever the audit command lives (the task-runner target or the CI step). uv's own `uv audit --locked` does the same in one step, but uv 0.13.15 still marks it experimental. Switch the audit to it once uv drops that warning.

## Scripts

Give a script that runs outside a project environment, with dependencies of its own, inline metadata (PEP 723) instead of a requirements file:

```bash
uv init --script <file>.py --python 3.13
uv add --script <file>.py <package>
uv lock --script <file>.py
uv run --script <file>.py
```

`uv lock --script` writes `<file>.py.lock`; commit it next to the script. A script that should run directly starts with `#!/usr/bin/env -S uv run --script`. A script inside a project that imports the project's own package runs with `uv run` and needs no metadata.

## Configuration

Start a new project's `pyproject.toml` from these tables, with `<package>` the import name:

```toml
[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["A", "B", "C4", "C90", "D", "E", "F", "I", "N", "PL", "PT", "RUF", "S", "SIM", "TID", "UP"]

[tool.ruff.lint.mccabe]
max-complexity = 8

[tool.ruff.lint.pylint]
max-args = 5
max-positional-args = 3
max-statements = 50

[tool.ruff.lint.pydocstyle]
convention = "google"

[tool.ruff.lint.flake8-tidy-imports]
ban-relative-imports = "all"

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["D", "S101"]
"**/*.ipynb" = ["D"]

[tool.ty.environment]
python-version = "3.13"

[tool.ty.terminal]
error-on-warning = true

[tool.ty.rules]
blanket-ignore-comment = "error"
missing-direct-dependency = "error"
missing-type-argument = "error"
non-exhaustive-match = "error"
possibly-missing-attribute = "error"
possibly-missing-import = "error"
possibly-unresolved-reference = "error"

[tool.pytest]
addopts = ["--cov=<package>", "--cov-branch", "--cov-report=term-missing"]
filterwarnings = ["error"]
strict = true
testpaths = ["tests"]
```

- `S` runs Bandit's security checks, such as shell injection, unsafe deserialization, and hard-coded passwords. Tests may use `assert`, so they ignore `S101`; silence any other `S` finding on its line with `# noqa: S<code>` and a reason.
- Each Ruff limit needs its rule family in `select` to run: `C90` for `max-complexity`, `PL` for the argument and statement limits, `D` for the docstring convention (Google style on every public module, class, and function, which is why tests are exempt), and `TID` for the relative-import ban. A function may take five parameters, at most three of them positional, so further ones become keyword-only (`*, name`). Ruff has no rule for function length; `max-statements` comes closest, so treat a long function as a review concern.
- ty already fails on its default errors. `error-on-warning` also fails on its default warnings, and the `[tool.ty.rules]` entries turn on rules that are off by default. Fix each diagnostic; when one cannot be fixed, silence that line only with `# ty: ignore[<rule>]` and a reason.
- `[tool.pytest]` needs pytest 9 or later; an older pytest ignores it silently and reads only `[tool.pytest.ini_options]`. `strict = true` turns on pytest's strictness options, so an unregistered marker, an unknown configuration key, or an unexpected pass of an `xfail` test fails the run; register each marker under `markers`. `filterwarnings = ["error"]` makes every warning fail its test. When a dependency warns and cannot be fixed yet, ignore only that warning, with an entry placed after `"error"` (the last matching entry wins) and a comment saying why. Match the warning by its message, as in `"ignore:<message start>:DeprecationWarning"`: the module field names the module the warning is reported from, which is often the caller rather than the dependency. `--cov-branch` counts branches as well as statements, so the gate also covers the `else` a test never takes. Turning it on in an existing project lowers the measured figure, so in the same change set the threshold to the coverage now measured, rounded down.
- The coverage gate is `--cov-fail-under=<percent>` on the `test` target and the CI test step, not in `addopts`, so a focused run of one test file does not fail it.
- Put tests in `tests/`, mirroring the package structure.
- Use hypothesis for parsers, serialization, and algorithms with clear invariants: `uv add --group dev hypothesis`, then state the invariant with `@given`. hypothesis keeps its example database in `.hypothesis/`; add that folder to `.gitignore`.

## Commands

| Step | Command | Target |
|---|---|---|
| Install the environment | `uv sync --locked` | `setup` |
| Format | `uv run ruff format` | `format` |
| Check formatting | `uv run ruff format --check` | `lint` |
| Lint | `uv run ruff check` (`--fix` applies safe fixes) | `lint` |
| Check types | `uv run ty check` | `lint` |
| Test | `uv run pytest -q --cov-fail-under=<percent>` | `test` |
| Audit | The export and pip-audit commands under Dependencies | `audit` |
| Build (packages only) | `uv build` | `build` |

The audit needs its temporary file across two commands, so a `Makefile` keeps it on one line and removes the folder on exit:

```makefile
audit: ## Audit the dependencies
	tmp="$$(mktemp -d "$${TMPDIR:-/tmp}/pip-audit.XXXXXX")" && trap 'rm -rf "$$tmp"' EXIT && uv export --locked --format requirements-txt --no-emit-project -o "$$tmp/requirements.txt" && uvx pip-audit==<version> -r "$$tmp/requirements.txt" --require-hashes --disable-pip
```

A `justfile` recipe takes the same line with single `$` signs.

## Notebooks

Ruff lints and formats Jupyter notebooks (`*.ipynb`) by default, and ty checks them, so the `lint` target covers them. Notebooks are exempt from the `D` rules in the per-file ignores, because cells hold exploratory code rather than a public API. The Ruff and ty hooks below list `jupyter` in `types_or`, so a commit that changes only a notebook runs them. Strip notebook outputs before they are committed, so the history holds code rather than results and a committed output cannot leak data, with the nbstripout hook:

```yaml
  - repo: https://github.com/kynan/nbstripout
    rev: <version>
    hooks:
      - id: nbstripout
```

Keep code that tests should cover in modules the notebook imports, because pytest does not collect notebooks.

## Pre-Commit Hooks

Run Ruff and ty as local hooks in the project environment, so the version in `uv.lock` is the only Ruff pin and an update to it cannot leave a hook behind:

```yaml
  - repo: local
    hooks:
      - id: ruff-check
        name: ruff check
        entry: uv run ruff check --fix
        language: system
        types_or: [python, pyi, jupyter]
        require_serial: true
      - id: ruff-format
        name: ruff format
        entry: uv run ruff format
        language: system
        types_or: [python, pyi, jupyter]
        require_serial: true
      - id: ty
        name: ty check
        entry: uv run ty check
        language: system
        types_or: [python, pyi, jupyter]
        pass_filenames: false
```

prek and pre-commit both accept `language: system`; pre-commit 4 also calls it `unsupported`. Leave pytest out of the hooks; it runs in CI and in the `test` target.

## CI

Set uv up with `astral-sh/setup-uv`, pinned by SHA, and pin the uv version it installs with the action's `version` input. Then run the `setup` and `check` targets, and `build` for a package. Without a task runner, run `uv sync --locked`, the format check, the lint, the type check, the tests with the coverage gate, the audit, and, for a package, the build, in that order.

## Migrating Existing Projects

- From `requirements.txt`: run `uv init --bare`, then add the dependencies. When the file lists only what the code uses, add it with `uv add -r requirements.txt` (and `uv add --group dev -r requirements-dev.txt`). When it pins the whole environment, as `pip freeze` output does, add only the packages the code imports directly and let `uv.lock` hold the rest. Then delete the requirements files and the old virtual environment, and commit `uv.lock`.
- From Poetry, PDM, Pipenv, or `setup.py`/`setup.cfg`: move the metadata into `[project]`, add the dependencies with `uv add`, and delete the old lockfile and configuration.
- From black, isort, flake8, or pylint: remove them with `uv remove`, delete their configuration, add Ruff, and run `uv run ruff check --fix` and `uv run ruff format` in a commit of their own.
- From mypy or pyright: remove the checker and its configuration, add ty, and fix the diagnostics. When a large codebase cannot reach zero at once, relax rules for the paths not yet clean with `[[tool.ty.overrides]]` (an `include` list plus a `rules` table), and set `error-on-warning` once the whole codebase passes.
