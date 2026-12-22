# Shell Scripts

Bash, Zsh, and PowerShell scripts. Checked with Bash 5.2.21, shfmt 3.8.0, Bats 1.10.0, Zsh 5.9, PowerShell 7.7.1, PSScriptAnalyzer 1.25.0, and Pester 6.3.0 on 2026-12-21, and ShellCheck 0.12.0, from shellcheck-py 0.12.0.1, on 2026-12-22.

Keep a script in the shell it is written for. Rewrite POSIX `sh` as Bash, or the reverse, only when a requirement asks for it.

## Bash

- Start with `#!/usr/bin/env bash` and `set -euo pipefail`.
- Quote every expansion (`"$var"`, `"$@"`), pass argument lists as arrays, and test with `[[ ]]`.
- Require a variable before it builds a path, with `"${dir:?}"` or an explicit check, especially before `rm`, `mv`, or a write. An empty variable in `rm -rf "$dir/$sub"` deletes the wrong tree.
- Parse JSON with `jq`, not with shell splitting.
- Exit with a clear status and write errors to stderr. When a command may fail legitimately, capture its status and handle the expected cases instead of appending `|| true`.
- Make a script testable by guarding its entry point, so a test can source its functions:

  ```bash
  if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
  fi
  ```

- Check with `shellcheck -x --source-path=SCRIPTDIR <file>` and `shfmt -d -i 2 <file>`; `shfmt -w -i 2 <file>` applies the formatting. `-x` with `--source-path=SCRIPTDIR` lets ShellCheck follow a file the script sources, relative to the script's own folder, which Bats tests need.
- Test with Bats: `.bats` files in `test/`, sourcing the script in `setup` and asserting on `run`'s `status` and `output`. Run them with `bats test`.

## Zsh

- Start with `#!/usr/bin/env zsh` and `setopt err_exit no_unset pipe_fail`, Zsh's equivalent of `set -euo pipefail`.
- Quote and guard variables as in Bash. Use `print -r --` to write a value unchanged.
- ShellCheck and shfmt do not support Zsh, so leave Zsh files out of both, check syntax with `zsh -n <file>`, and test the script's behavior by running it. A script that does not need Zsh features is easier to keep correct as Bash.

## PowerShell

- Target PowerShell 7 (`pwsh`), which runs on Linux, macOS, and Windows.
- Start each script with `Set-StrictMode -Version Latest`, `$ErrorActionPreference = 'Stop'`, and `$PSNativeCommandUseErrorActionPreference = $true`. Together they stop the script on an undefined variable, a failing cmdlet, and a native program such as `git` that exits with a non-zero status, which `Stop` alone lets pass.
- Name functions with approved verbs (`Get-Verb` lists them), give them `[CmdletBinding()]`, and declare typed parameters with validation attributes such as `[Parameter(Mandatory)]` and `[ValidateNotNullOrEmpty()]`.
- Write output to the pipeline, not with `Write-Host`.
- Check with PSScriptAnalyzer: `Invoke-ScriptAnalyzer -Path <path> -Severity Warning,Error -EnableExit`. Without `-Severity`, an information-level hint fails the exit status too. `Invoke-Formatter` returns the formatted text of a script.
- Test with Pester: `<Name>.Tests.ps1` files that dot-source the script in `BeforeAll` and assert with `Should`. Run them with `Run.Exit` set, as the `test` target below does, so a failing test fails the run.

## Task-Runner Targets

| Target | Commands, for the shells the repository uses |
|---|---|
| `lint` | `shfmt -d -i 2` and `uvx --from shellcheck-py==<version> shellcheck -x --source-path=SCRIPTDIR` on the Bash files, `zsh -n` on each Zsh file, and `pwsh -NoProfile -Command "Invoke-ScriptAnalyzer -Path . -Recurse -Severity Warning,Error -EnableExit"` |
| `format` | `shfmt -w -i 2` on the Bash files |
| `test` | `bats test` and `pwsh -NoProfile -Command '$c = New-PesterConfiguration; $c.Run.Exit = $true; Invoke-Pester -Configuration $c'` |

List the files with `git ls-files`, filtered by extension or shebang, rather than a glob that misses nested folders, and skip a command whose list is empty: `shfmt` with no files reads standard input and waits. A shell-only project has no `setup`, `audit`, or `build` step, so its `check` runs `lint` and `test`. Plain `Invoke-Pester` exits 0 even when a test fails, and `-CI` also writes a `testResults.xml`, so the `test` target sets `Run.Exit` instead; in a `Makefile`, write its `$` signs as `$$`.

## Pre-Commit Hooks

```yaml
  - repo: https://github.com/shellcheck-py/shellcheck-py
    rev: <version>
    hooks:
      - id: shellcheck
        args: [-x, --source-path=SCRIPTDIR]
  - repo: local
    hooks:
      - id: shfmt
        name: shfmt
        entry: shfmt -w -i 2
        language: system
        types: [shell]
        exclude_types: [zsh]
      - id: zsh-syntax
        name: zsh -n
        entry: zsh -n
        language: system
        types: [zsh]
      - id: psscriptanalyzer
        name: PSScriptAnalyzer
        entry: pwsh -NoProfile -Command "Invoke-ScriptAnalyzer -Path . -Recurse -Severity Warning,Error -EnableExit"
        language: system
        files: \.ps(m|d)?1$
        pass_filenames: false
```

shellcheck-py ships ShellCheck as a Python wheel, so the hook pins ShellCheck by `rev`, Dependabot's `pre-commit` entry updates it, and prek installs it without a system ShellCheck. Its hook already leaves Zsh files out. The `lint` target runs the same ShellCheck version through `uvx`, with `<version>` the hook's `rev` without the leading `v`; uv fetches it, so nothing else needs to be installed. Keep only the hooks for the shells the repository uses.

## CI

Run the same checks and the tests: ShellCheck and shfmt in check mode (`shfmt -d`) on the Bash files, `zsh -n` on the Zsh files, PSScriptAnalyzer, Bats, and Pester. GitHub's Ubuntu image includes Bash, PowerShell, and the distribution's ShellCheck, which lags behind its releases, and no Zsh. Install uv for the ShellCheck route above, and Zsh, shfmt, Bats, and the PowerShell modules at pinned versions, then run the `check` target, or without a task runner the commands of its `lint` and `test` rows.
