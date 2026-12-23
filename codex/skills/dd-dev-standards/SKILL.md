---
name: dd-dev-standards
description: "Apply Daily-Dev's development standards (toolchains, linting, type checking, tests, dependencies, supply-chain safety, pre-commit hooks, GitHub Actions CI, and task runners) where the project has made no choice of its own; the standards.mode setting decides whether deviations are also suggested or reported. Use when a task writes or changes code, tests, dependency manifests, build configuration, shell scripts, or CI workflows, or when the user asks to \"apply the dev standards\", \"use our standard tooling\", or \"which tools should this project use\". Skip it for diagnosis without code changes, documentation-only work, and chat."
---

# Development Standards

Defaults for toolchains, checks, and dependencies, applied where the project has not made its own choice.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Settings

Read the settings first: run `.daily-dev/bin/dd-config get standards.mode standards.taskRunner` from the repository root, using `standards.mode` (default `greenfield`) and `standards.taskRunner` (default `make`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. A request in the prompt for this run overrides either setting.

## Mode

`standards.mode` decides how the standard meets the project's existing choices:

- `greenfield`: the project's configured tools, versions, and conventions win. Apply the standard only where the project has made no choice: a new project, a language new to the repository, or a missing gate such as a linter or a lockfile. Fill a missing gate when the task creates the project or the language, touches that gate's files, or asks for tooling; otherwise name the missing gate in the final report and leave it.
- `advise`: as `greenfield`, and list each deviation from the standard in the files in scope as a suggestion in the final report, leaving it unchanged.
- `enforce`: as `advise`, and a review counts each deviation in the files in scope as a finding.

In every mode, replace a project's existing tool (its linter, formatter, package manager, test runner, or type checker) only when the user asks for it. A stricter project or organization policy always wins over the standard.

When `<artifacts>/playbook/PLAYBOOK.md` exists and its `implement` rules for the files in scope are not loaded yet, read it and follow its loading section for the `implement` stage with those files; when a review already read it as it stands on the change's base, use that copy. Its rules count as the project's own choices, so the standard fills only what the playbook and the project leave open, and a stricter playbook rule is never a deviation.

## Routing

Read the reference for each kind of file in scope, each with its own read at the point the work needs it, and skip the others:

| When the work touches | Reference |
|---|---|
| Pre-commit configuration, CI workflows, Dependabot configuration, secret scanning, or task-runner files, and any new project or newly added language | [references/shared-gates.md](references/shared-gates.md) |
| Python files (`*.py`, `*.pyi`), Jupyter notebooks (`*.ipynb`), `pyproject.toml`, `uv.lock`, `.python-version`, or an older Python manifest (`requirements*.txt`, `setup.py`, `setup.cfg`, `Pipfile`, `poetry.lock`) | [references/python.md](references/python.md) |
| JavaScript or TypeScript files (`*.js`, `*.jsx`, `*.mjs`, `*.cjs`, `*.ts`, `*.tsx`, `*.mts`, `*.cts`), `package.json`, `tsconfig*.json`, a lockfile (`pnpm-lock.yaml`, `bun.lock`, `bun.lockb`, `package-lock.json`, `yarn.lock`), `pnpm-workspace.yaml`, `bunfig.toml`, `.node-version`, `.oxlintrc.json`, or `.oxfmtrc.json` | [references/js-ts-common.md](references/js-ts-common.md), plus the profile's reference from JavaScript and TypeScript Profiles below |
| Go files (`*.go`), `go.mod`, `go.sum`, `go.work`, or `.golangci.yml` | [references/go.md](references/go.md) |
| Rust files (`*.rs`), `Cargo.toml`, `Cargo.lock`, `rust-toolchain.toml`, `deny.toml`, `clippy.toml`, `rustfmt.toml`, or `.cargo/config.toml` | [references/rust.md](references/rust.md) |
| Shell scripts (`*.sh`, `*.bash`, `*.zsh`, `*.ps1`, `*.psm1`, `*.psd1`, a file with a shell shebang), Bats tests (`*.bats`), or Pester tests (`*.Tests.ps1`) | [references/shell.md](references/shell.md) |
| GitHub Actions workflows (`.github/workflows/*.yml` or `*.yaml`) or action metadata (`action.yml` or `action.yaml`) | [references/github-actions.md](references/github-actions.md) |

For a change that spans several rows, read each matching reference.

## JavaScript and TypeScript Profiles

Pick the profile from the repository, taking the first case that applies:

1. Lockfiles of several managers: the `packageManager` field of `package.json` decides which manager's case below applies; without it, ask.
2. A `bun.lock` or `bun.lockb`: a Bun profile. Choose **bun-full** when the code uses Bun's APIs (`Bun.` globals or `bun:` modules), depends on `@types/bun`, or tests with `bun test`. Choose **bun-pm** when it tests with Vitest or runs with `node` and uses none of Bun's APIs. When neither applies, or both do, ask.
3. A `pnpm-lock.yaml`: **node-pnpm**.
4. Only a `package-lock.json` or `yarn.lock`: keep the project's package manager, its test runner, and its own audit and frozen-install commands, and follow the common reference for the rest. In `advise` and `enforce` mode, suggest moving to pnpm.

For a new project, or when the repository does not decide, ask the user directly with **node-pnpm** (Recommended), **bun-full**, and **bun-pm**, using `request_user_input` when it is available in the current mode. If you are a sub-agent, report the open profile choice instead of guessing, and do only the work that does not depend on it.

| Profile | Reference |
|---|---|
| node-pnpm | [references/js-node-pnpm.md](references/js-node-pnpm.md) |
| bun-full | [references/js-bun-full.md](references/js-bun-full.md) |
| bun-pm | [references/js-bun-pm.md](references/js-bun-pm.md) |

## Versions

- Floors: Python 3.13, Node.js 24, and TypeScript 7. Raise a project below a floor only when the task asks for it. A new Rust project uses the latest stable toolchain, and Go uses the version in `go.mod` (the latest stable Go for a new module).
- Before writing any runtime version, tool version, hook `rev`, or action SHA, look up the current release in the tool's official source (its registry, releases page, or documentation). Never write one from memory, because a remembered version is usually stale. When the lookup fails, keep the project's existing pin or leave the `<version>` or `<sha>` placeholder in place, and name each unverified value in the final report. A JavaScript or TypeScript dependency is the exception: add it through its package manager the way the profile says, by name alone, and let the manager pick the version, so the release delay applies.
- Keep the versions CI installs in step with the manifests, lockfiles, and toolchain files.

## Dependencies

- Prefer the standard library or an existing dependency when it fits.
- Before adding or upgrading a dependency, confirm its supported release and compatibility, and check the lockfile for the version already resolved and for duplicate or conflicting copies. Run the language's audit after the lockfile changes and before committing it, so the audit covers the new version.
- Applications and services pin direct dependencies exactly. Libraries declare compatible ranges. Both commit the lockfile. Where the ecosystem's lockfile is the pin and exact requirements fight its resolver, as in Rust and Go, the lockfile alone pins, and the language's reference says how.
- Pin a tool whose output can change between minor releases, such as a formatter before 1.0, exactly in every project, so that its changes arrive only through a reviewed update.

## Code

- Create a shared utility only after the same pattern occurs in several places.
- Prefer explicit control flow and cohesive modules. Split or simplify long or deeply nested functions, and replace long positional parameter lists with named options; when one must stay, say why in a comment.
- Make each error message name the failed operation, the relevant input or state, and a next step. Handle or propagate every error; swallow none.
- Delete commented-out code. Keep comments for constraints and surprising behavior.
- Fix warnings the change causes. When one cannot be removed safely, use the narrowest valid suppression with a reason.

## Testing

- Test behavior through public interfaces, not implementation details. Cover boundaries, empty and malformed input, failures, and intentional error paths.
- Mock only slow, non-deterministic, or external boundaries.
- For a regression or an important invariant, confirm the test fails against the faulty behavior before the fix.
- Never re-run a flaky test until it passes. Fix the cause now (shared state, test order, timing, or an unmocked external boundary), or quarantine the test with a skip marker that names a tracked issue for that fix.
- Gate coverage on the full test run and in CI, never on a focused run of one file. A new project starts at 80%, counted the way the language reference's gate counts. An existing project keeps its own threshold; when it has none and the standard adds the gate, set it to the coverage measured now, rounded down, so the gate stops regressions without failing on the first run.
