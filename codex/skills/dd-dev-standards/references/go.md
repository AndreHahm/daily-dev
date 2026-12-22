# Go

The toolchain for Go modules: the Go command builds, tests, and vets; golangci-lint lints and formats; govulncheck checks dependencies for known vulnerabilities. Checked with Go 1.27.5, golangci-lint 2.16.0, and govulncheck 1.11.0 on 2026-12-21.

## Module Setup

- Create a module with `go mod init <module-path>`. For a new module, use the latest stable Go release, looked up before writing it. `go mod init` writes the running Go's version as the `go` line, so install that release first or set it with `go mod edit -go=<version>`. An existing module keeps its `go` and `toolchain` lines.
- Commit `go.mod` and `go.sum`, and keep them tidy with `go mod tidy`. They are the pin: `go.mod` records the minimum version of each dependency, which Go's version selection uses as written, and `go.sum` fixes their content, so applications and libraries declare dependencies the same way.

## Lint and Format

Configure golangci-lint with a checked-in `.golangci.yml` in the version 2 format:

```yaml
version: "2"

linters:
  default: standard
  enable:
    - bodyclose
    - errorlint
    - gocritic
    - gosec
    - misspell
    - nolintlint
    - revive
    - unconvert
    - unparam

formatters:
  enable:
    - gofmt
    - goimports
```

`default: standard` keeps golangci-lint's standard set (errcheck, govet, ineffassign, staticcheck, unused). Validate the file with `golangci-lint config verify` after changing it. Silence a single finding with `//nolint:<linter> // <reason>`; nolintlint rejects a directive without a linter name or a reason.

Pin golangci-lint to one version for contributors and CI, and install it as the project's documentation of record says. The golangci-lint project advises against `go install` and the `tool` directive for it, because those builds depend on the local Go version and on the project's own dependencies.

## Code

- Wrap an error with the failed operation and `%w` (`fmt.Errorf("load config: %w", err)`), and test for one with `errors.Is` and `errors.As`, never with `==`; errorlint enforces this. Handle or return every error.
- Define small interfaces where they are used, with only the methods the consumer calls. Add an interface only when a second implementation or a test needs it.

## Commands

| Step | Command | Target |
|---|---|---|
| Install the dependencies | `go mod download` | `setup` |
| Format | `golangci-lint fmt` | `format` |
| Check formatting | `golangci-lint fmt --diff` | `lint` |
| Lint | `golangci-lint run ./...` (`--fix` applies the fixes linters offer) | `lint` |
| Vet | `go vet ./...` | `lint` |
| Check that the module files are tidy | `go mod tidy -diff` | `lint` |
| Build | `go build ./...` | `build` |
| Test | `go test -race -shuffle=on ./...`, with the coverage gate below | `test` |
| Audit | `govulncheck ./...` | `audit` |

`-race` needs cgo and a C compiler, which the standard CI runners have. `-shuffle=on` runs tests in a random order and prints the seed, so `-shuffle=<seed>` repeats a failing order.

## Coverage

Write a coverage profile on the full test run, then fail when the total is below the threshold:

```bash
rm -f coverage.out && go test -race -shuffle=on -coverprofile=coverage.out ./... &&
  go tool cover -func=coverage.out | awk -v min=<percent> '/^total:/ { found = 1; sub(/%/, "", $3); if ($3 + 0 < min) { printf "coverage %s%% is below %s%%\n", $3, min; exit 1 } } END { if (!found) { print "no coverage total"; exit 1 } }'
```

The `&&` chain stops when a test fails, and removing the old profile first keeps a stale one from passing the gate. The `END` block fails the gate when the coverage report is missing, because a shell without `pipefail`, as `make` and GitHub's default `run:` shell are, ignores the failure of the left side of the pipe. In a `Makefile`, write each `$` of the awk program as `$$`. Keep `coverage.out` in `.gitignore`.

## Audit

Run `govulncheck ./...` after each change to `go.mod` and before committing it, and in CI, with govulncheck installed at a pinned version. govulncheck reports a vulnerability only when the code reaches the affected function, so treat each finding as one to fix: upgrade the dependency, or change the code so it no longer reaches the function. govulncheck has no ignore list. When no fixed version exists yet, tell the user, record the finding and its reason where the audit runs, and keep CI failing on it until a fix is released or the user decides otherwise.

## Pre-Commit Hooks

```yaml
  - repo: local
    hooks:
      - id: golangci-lint-fmt
        name: golangci-lint fmt
        entry: golangci-lint fmt
        language: system
        types: [go]
        pass_filenames: false
      - id: golangci-lint
        name: golangci-lint run
        entry: golangci-lint run --fix ./...
        language: system
        types: [go]
        pass_filenames: false
```

Leave the tests and govulncheck out of the hooks; they run in CI and in the task-runner targets.

## CI

Set Go up with `actions/setup-go`, pinned by SHA, with `go-version-file: go.mod`, and install govulncheck at a pinned version. Run golangci-lint through `golangci/golangci-lint-action`, pinned by SHA, with its `version` input set to the pinned golangci-lint version, because the action caches its results and annotates the pull request with each finding. Go is the one exception to CI running `check`: the action takes the place of the `lint` target's golangci-lint commands, so after the `setup` target the job runs `go mod tidy -diff` and `go vet ./...`, the rest of Go's lint, directly, then the `lint-<language>` target of each other language in the repository, and then the `build`, `test`, and `audit` targets. The action leaves golangci-lint on the `PATH`, so the `hooks` target that follows can run its golangci-lint hooks. Without a task runner, it runs `go mod download`, `go mod tidy -diff`, the vet, the build, the tests with the coverage gate, and govulncheck after the action.
