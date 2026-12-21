# Shared Gates

Gates the standard adds when a project gets them, whatever its language: pre-commit hooks run by prek, secret scanning with gitleaks, workflow checks with actionlint and zizmor, Dependabot, and a task runner. A language adds its own hooks, CI steps, and task-runner commands to these. Replace each `<version>` and `<sha>` with the current release, looked up as the skill's Versions rules say.

## Pre-Commit Hooks with prek

Keep the hooks in `.pre-commit-config.yaml` at the repository root and run them with prek, which reads the pre-commit format. `prek install` installs the git hook. `prek run --all-files` checks the whole tree, which is how CI runs it. A project that already runs pre-commit keeps it, because prek reads the same format.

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

A project that already has a `Makefile`, a `justfile`, or package scripts keeps them, and new targets go into the file it already uses. A repository whose only language is JavaScript or TypeScript uses its package scripts as the task runner and gets no task-runner file. Give the file whichever of these targets the project has a step for, filled with each language's commands: `setup` (install the environment), `lint` (format check, lint, and type check), `format` (apply formatting), `test`, `audit` (dependency audit), and `build`.

```makefile
.PHONY: setup lint format test audit build

setup:
	<install command>

lint:
	<format check> && <lint command> && <type check>

format:
	<format command>

test:
	<test command>

audit:
	<audit command>

build:
	<build command>
```

Recipe lines in a `Makefile` start with a tab, not spaces. In a `justfile`, give each recipe the same name and body, and set `set shell := ["bash", "-euo", "pipefail", "-c"]` so a failing command stops the recipe.
