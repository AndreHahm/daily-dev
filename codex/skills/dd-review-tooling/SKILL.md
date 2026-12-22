---
name: dd-review-tooling
description: "Detect what dev tooling infrastructure a project has and flag gaps across linters, formatters, pre-commit hooks, test runners, task runners, and CI/CD pipelines, plus deviations from Daily-Dev's development standard when the standards.mode setting asks for them. Returns structured findings without applying changes. Use when the user asks to \"review tooling\", \"check project tooling\", \"what tooling is missing\", \"review dev infrastructure\", or \"tooling audit\"."
---

# Review Tooling

Detect dev tooling infrastructure and flag gaps, measured against Daily-Dev's development standard. Analysis only. Does not install or configure tools.

## Scope

Tooling review always operates at the project level since config files live at the project root. Scope parameters (diff commands, file lists) are accepted but ignored.

When called standalone, use the git repository root as the project root (fall back to the current working directory if not in a git repo).

## Step 1: Detect Tooling

Search for config files in the project root and subdirectories (exclude vendored directories like `node_modules/`, `vendor/`, `.build/`). Classify findings into six categories:

### Linters

| Config file pattern | Tool |
|---|---|
| `.eslintrc*`, `eslint.config.*` | ESLint |
| `.oxlintrc.json`, `oxlint` in `package.json` scripts | oxlint |
| `biome.json`, `biome.jsonc` | Biome (linter + formatter) |
| `deno.json`, `deno.jsonc` with `lint` config | Deno lint |
| `.swiftlint.yml` | SwiftLint |
| `ruff.toml`, `[tool.ruff]` in `pyproject.toml` | Ruff |
| `.pylintrc`, `pylintrc` | Pylint |
| `.flake8`, `[flake8]` in `setup.cfg` | Flake8 |
| `.rubocop.yml` | RuboCop |
| `.golangci.yml`, `.golangci.yaml` | golangci-lint |
| `clippy.toml`, `.clippy.toml` | Clippy |
| `ktlint*`, `.editorconfig` with `ktlint` | ktlint |

### Formatters

| Config file pattern | Tool |
|---|---|
| `.prettierrc*`, `prettier.config.*` | Prettier |
| `.oxfmtrc.json`, `oxfmt` in `package.json` scripts | oxfmt |
| `biome.json`, `biome.jsonc` | Biome (linter + formatter) |
| `deno.json`, `deno.jsonc` with `fmt` config | Deno fmt |
| `.swift-format`, `.swiftformat` | swift-format / SwiftFormat |
| `[tool.black]` in `pyproject.toml`, `pyproject.toml` with `[tool.ruff.format]` | Black / Ruff formatter |
| `rustfmt.toml`, `.rustfmt.toml` | rustfmt |
| `gofmt` / `goimports` (check CI config or `Makefile` for usage) | gofmt |
| `.clang-format` | ClangFormat |

### Pre-commit Hooks

| Config file pattern | Tool |
|---|---|
| `.husky/` directory | Husky |
| `.lintstagedrc*`, `lint-staged` key in `package.json` | lint-staged |
| `.pre-commit-config.yaml` | pre-commit framework or prek (both read this file) |
| `.git/hooks/pre-commit` (non-sample) | Custom git hook |
| `.lefthook.yml`, `lefthook.yml` | Lefthook |

### Test Runners

| Config file pattern | Tool |
|---|---|
| `jest.config.*`, `jest` key in `package.json` | Jest |
| `vitest.config.*` | Vitest |
| `bunfig.toml` with a `[test]` table, `bun test` in `package.json` scripts | Bun test |
| `pytest.ini`, `[tool.pytest]` in `pyproject.toml`, `conftest.py` | pytest |
| `Package.swift` with test targets, `*Tests/` directories | Swift Testing / XCTest |
| `_test.go` files | Go testing |
| `Cargo.toml` with `[dev-dependencies]`, `tests/` directory | Rust tests |
| `.rspec`, `spec/` directory | RSpec |
| `phpunit.xml*` | PHPUnit |

### Task Runners

| Config file pattern | Tool |
|---|---|
| `Makefile`, `GNUmakefile`, `makefile` | Make |
| `justfile`, `Justfile`, `.justfile` | just |
| `scripts` in `package.json` | Package scripts |
| `Taskfile.yml`, `Taskfile.yaml` | Task |

### CI/CD Pipelines

| Config file pattern | Tool |
|---|---|
| `.github/workflows/*.yml` | GitHub Actions |
| `.gitlab-ci.yml` | GitLab CI |
| `Jenkinsfile` | Jenkins |
| `.circleci/config.yml` | CircleCI |
| `bitbucket-pipelines.yml` | Bitbucket Pipelines |
| `.travis.yml` | Travis CI |
| `azure-pipelines.yml` | Azure Pipelines |

These tables are not exhaustive. If the project uses a tool not listed here, detect it by recognizing its config files.

## Step 2: Identify the Project Ecosystem

Determine the primary language(s) and ecosystem from config files and source code. This informs which tooling gaps are relevant. A Go project without Prettier is not a gap. A Node.js project without a linter is.

| Signal | Ecosystem |
|---|---|
| `package.json` | Node.js / JavaScript / TypeScript |
| `Package.swift`, `*.xcodeproj` | Swift / Apple |
| `pyproject.toml`, `setup.py`, `requirements.txt` | Python |
| `go.mod` | Go |
| `Cargo.toml` | Rust |
| `Gemfile` | Ruby |
| `pom.xml`, `build.gradle*` | Java / Kotlin |
| `deno.json`, `deno.jsonc` | Deno |

## Step 3: Load the Standard

Read the standard's settings first: run `.daily-dev/bin/dd-config get standards.mode standards.taskRunner` from the repository root, using `standards.mode` (default `greenfield`) and `standards.taskRunner` (default `make`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Load the `$dd-dev-standards` skill, and read its shared-gates reference in every case, plus its references for the languages and gate files detected in Steps 1 and 2. They name the tools and settings the standard expects, so the gap analysis below measures against them. Use the standard only as the measure for this review: change no files, and where the standard says to fill a gate or to ask which profile applies, report that as a finding or an open question instead.

## Step 4: Analyze Gaps

For each category, assess whether the project has adequate tooling for its ecosystem:

- **Present and configured** — tool detected with config file
- **Partially configured** — tool detected but config appears minimal or default
- **Missing** — no tool detected for a category where one is standard for the ecosystem

When assessing pre-commit hooks, also check whether detected linters and formatters are wired into the hooks. A project with ESLint and Prettier but no pre-commit hook means formatting issues can slip into commits.

When assessing CI/CD, check whether the pipeline runs tests and linters. A CI config that only builds but never tests is a gap.

When assessing the task runner, measure it against the shared gates' target table, under the names the language's reference gives them (package scripts call `hooks-install` `hooks:install`). In every mode:

- No task runner where the standard expects one: a repository whose only language is JavaScript or TypeScript without the package scripts, or any other repository without a task-runner file while `standards.taskRunner` is `make` or `just`: a gap.
- A task runner without a standard target the project has a step for, such as `check` or `lint`, or a `lint` that leaves out a command the language's reference assigns to it, or, in a repository with several languages, a missing `lint-<language>` target: a gap that names each missing target or command.

Report each task-runner gap at P3, in every mode, unless a priority level below places it higher. An existing task runner is never a deviation, whatever `standards.taskRunner` says: the setting decides only what a project without one gets. In `advise` and `enforce` mode, a CI workflow that repeats the commands of a target instead of calling it is a deviation, because CI and the task runner can drift apart; a step the language's reference keeps outside the targets, such as a dedicated lint action, is not one.

Where the standard expects a gate the project lacks (for example secret scanning, a workflow linter, a dependency update configuration, or a coverage gate), report it as with any other missing tool, in every mode: a gate CI runs goes under CI/CD, a gate run at commit under Pre-commit Hooks, and any other under the nearest category, at P3 unless the priority levels below place it higher.

In `advise` and `enforce` mode, also compare each tool the project already has, and its configuration, with the standard, and report each difference as a finding in the category **Deviation from Daily-Dev standard**: name the project's choice, the standard's choice, and what moving would take. A stricter project or organization policy is not a deviation. In `greenfield` mode, report no deviations: the project's own choices stand.

Present the findings in the output format below.

Then update or check the active plan and proceed to any remaining task.

## Output Format

Return findings as a numbered list. For each finding:

```
### [P<N>] <title (imperative, <=80 chars)>

**Category:** <Linters | Formatters | Pre-commit Hooks | Test Runners | Task Runners | CI/CD | Deviation from Daily-Dev standard>

<one paragraph: what is missing or misconfigured and why it matters for this project>
```

After all findings, add:

```
## Tooling Summary

| Category | Status | Tool(s) |
|---|---|---|
| Linters | <Present/Partial/Missing> | <detected tools or "—"> |
| Formatters | <Present/Partial/Missing> | <detected tools or "—"> |
| Pre-commit Hooks | <Present/Partial/Missing> | <detected tools or "—"> |
| Test Runners | <Present/Partial/Missing> | <detected tools or "—"> |
| Task Runners | <Present/Partial/Missing> | <detected tools or "—"> |
| CI/CD | <Present/Partial/Missing> | <detected tools or "—"> |

## Overall Verdict

**Tooling:** <well-equipped | gaps found>

**Deviations from the standard:** <count, or none> (only in `advise` and `enforce` mode)

<1-3 sentence summary>
```

If all categories are adequately covered, report that and highlight what the project does well.

## Priority Levels

- **P0** — No test runner detected for a project with source code
- **P1** — No linter for the primary language, or CI/CD pipeline exists but skips tests
- **P2** — No formatter, no pre-commit hooks, or linter/formatter not wired into hooks
- **P3** — No CI/CD pipeline, no task runner or missing standard targets, or minor config gaps
- **Deviations from the standard** — P3 in `advise` mode, where each is a suggestion; P2 in `enforce` mode, where each counts as a finding
