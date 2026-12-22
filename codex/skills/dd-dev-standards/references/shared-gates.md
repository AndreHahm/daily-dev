# Shared Gates

Gates the standard adds when a project gets them, whatever its language: pre-commit hooks run by prek, secret scanning with gitleaks, workflow checks with actionlint and zizmor, Dependabot, and a task runner. A language adds its own hooks, CI steps, and task-runner commands to these. Replace each `<version>` and `<sha>` with the current release, looked up as the skill's Versions rules say.

## Pre-Commit Hooks with prek

Keep the hooks in `.pre-commit-config.yaml` at the repository root and run them with prek, which reads the pre-commit format. `prek install` installs the git hook. `prek run --all-files` checks the whole tree; it is the `hooks` target, which CI runs. A project that already runs pre-commit keeps it, because prek reads the same format.

Start from this configuration and add the hooks of each language in the repository:

```yaml
repos:
  - repo: builtin
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-toml
      - id: check-merge-conflict
      - id: check-added-large-files
  - repo: https://github.com/gitleaks/gitleaks
    rev: <version>
    hooks:
      - id: gitleaks
  - repo: https://github.com/rhysd/actionlint
    rev: <version>
    hooks:
      - id: actionlint
  - repo: https://github.com/zizmorcore/zizmor-pre-commit
    rev: <version>
    hooks:
      - id: zizmor
```

Hooks apply fixes where their tool can, so a commit that needed one stops once and the fixed files are staged again; CI runs the same tools in check-only mode.

`repo: builtin` runs prek's own implementations of the common file checks, which need no network or runtime. It works only under prek: in a project that keeps pre-commit, take those hooks from `https://github.com/pre-commit/pre-commit-hooks` at a pinned `rev` instead. Drop the actionlint hook from a repository without `.github/workflows/`. Keep the zizmor hook, which also audits this file and the Dependabot configuration.

The `gitleaks` and `actionlint` hooks build with Go, which prek downloads when no toolchain is installed. Where hooks cannot download a toolchain, as in an offline or locked-down environment, use the `gitleaks-system` and `actionlint-system` hook ids with binaries installed at pinned versions.

## Secret Scanning

gitleaks scans in two places:

- Pre-commit: the `gitleaks` hook above scans the staged diff and redacts what it finds.
- CI: a job scans the full history, so a secret committed before the hooks existed, or with them skipped, still fails the build. Check out with `fetch-depth: 0` and `persist-credentials: false`, install a pinned gitleaks release after verifying its checksum against the release's checksum file, and run `gitleaks git --redact --verbose`.

When a finding is a false positive, allow that one finding: add its fingerprint to `.gitleaksignore`, or mark the line with a `gitleaks:allow` comment. Leave the rule set itself as it is. When a finding is a real secret, rotate it first, because removing it from the history does not revoke it.

## Workflow Checks

Run `actionlint` and `zizmor .` on every changed workflow, both through the hooks above and in CI. Fix each new warning, or suppress the single finding with the tool's documented ignore syntax and a reason. zizmor also audits the Dependabot and pre-commit configuration, so run it after changing either.

## Dependabot

Keep `.github/dependabot.yml` with one entry for each ecosystem the repository uses:

| Repository has | `package-ecosystem` |
|---|---|
| `.github/workflows/` | `github-actions` |
| `.pre-commit-config.yaml` | `pre-commit` |
| `uv.lock` | `uv` |
| `package-lock.json` or `pnpm-lock.yaml` | `npm` |
| `bun.lock` | `bun` |
| `go.mod` | `gomod` |
| `Cargo.toml` | `cargo` |
| `rust-toolchain.toml` | `rust-toolchain` |
| A `Dockerfile` | `docker` |
| A Compose file (`compose.yaml`, `docker-compose.yml`) | `docker-compose` |

Give every entry a weekly schedule, a seven-day cooldown, and one group for minor and patch updates, so major updates arrive as separate pull requests:

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: weekly
    cooldown:
      default-days: 7
    groups:
      github-actions:
        patterns: ["*"]
        update-types: [minor, patch]
```

Point `directory` at the folder that holds each manifest. When the repository has several folders for one ecosystem, use `directories` with a list. When Dependabot rejects an ecosystem the GitHub instance does not support yet, remove that entry and say so in the report.

## Task Runner

`standards.taskRunner` decides which task-runner file a project gets when it has none:

- `make`: a `Makefile`.
- `just`: a `justfile`.
- `none`: no task-runner file; the README names the commands instead.

A project that already has a `Makefile`, a `justfile`, or package scripts keeps them, and new targets go into the file it already uses. A repository whose only language is JavaScript or TypeScript uses its package scripts as the task runner and gets no task-runner file.

### Targets

Checked with GNU Make 4.3 and with just 1.21.0 and 1.60.0 on 2026-12-22. Every task runner the standard writes uses these target names, so contributors, CI, and the commands recorded for other skills mean the same thing in every project:

| Target | Runs |
|---|---|
| `help` | Lists the targets; the default goal |
| `setup` | Installs the environment from the lockfile without changing it |
| `lint` | The format check, the linter, and the type checker, all check-only |
| `format` | Applies formatting |
| `test` | The full test run with the coverage gate |
| `audit` | The dependency audit |
| `build` | The build, for a library, a binary, or anything else that is built |
| `check` | `lint`, `test`, and `audit`, in that order |
| `hooks` | `prek run --all-files` |
| `hooks-install` | `prek install` |

Give the file each of these the project has a step for, filled with each language's commands; its reference says which command fills which target. `check` depends only on the targets the file has. `setup` installs from the lockfile without updating it, as CI does, and never installs the git hook, so CI can run it; `hooks-install` does that. When the repository has several languages, each target runs every language's command, one per line, in the same language order in every target. `lint` is the exception: give each language its own `lint-<language>` target (`lint-python`, `lint-go`, `lint-js`, `lint-rust`, `lint-shell`) with that language's lint commands, and make `lint` depend on them (`lint: lint-python lint-go`), so CI can run one language's lint without the others, as Go's CI does.

### Makefile

```makefile
.DEFAULT_GOAL := help
.PHONY: help setup lint format test audit build check hooks hooks-install

help: ## List the targets
	@awk 'BEGIN { FS = ":.*## " } /^[a-zA-Z_-]+:.*## / { printf "  %-14s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)

setup: ## Install the environment from the lockfile
	<install command>

lint: ## Check formatting, lint, and check types
	<format check>
	<lint command>
	<type check>

format: ## Apply formatting
	<format command>

test: ## Run the tests with the coverage gate
	<test command>

audit: ## Audit the dependencies
	<audit command>

build: ## Build
	<build command>

check: lint test audit ## Run lint, test, and audit

hooks: ## Run the pre-commit hooks on all files
	prek run --all-files

hooks-install: ## Install the git hook
	prek install
```

Recipe lines start with a tab, not spaces. Make runs each line in its own shell and stops at the first that fails, so give each command its own line rather than chaining them with `&&`; a command that needs a variable or a temporary file from an earlier one stays on one line. Write each `$` that the shell should see as `$$`. The `## ` comment after a target is its `help` text.

### justfile

```just
set shell := ["bash", "-euo", "pipefail", "-c"]

# List the recipes
help:
    @just --list --unsorted

# Install the environment from the lockfile
setup:
    <install command>

# Check formatting, lint, and check types
lint:
    <format check>
    <lint command>
    <type check>

# Apply formatting
format:
    <format command>

# Run the tests with the coverage gate
test:
    <test command>

# Audit the dependencies
audit:
    <audit command>

# Build
build:
    <build command>

# Run lint, test, and audit
check: lint test audit

# Run the pre-commit hooks on all files
hooks:
    prek run --all-files

# Install the git hook
hooks-install:
    prek install
```

The first recipe is just's default, so `help` runs when `just` is called without a recipe, and the comment above a recipe is its `--list` text. `set shell` makes a failing command stop the recipe. Unlike Make, just passes `$` to the shell unchanged.
