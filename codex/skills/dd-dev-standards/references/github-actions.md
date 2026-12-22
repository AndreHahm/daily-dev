# GitHub Actions

Workflows and actions on GitHub Actions. Checked with actionlint 1.7.12 and zizmor 1.32.0 on 2026-12-21, and the inputs of `j178/prek-action` v3.1.3, `extractions/setup-just` v4, and `golangci/golangci-lint-action` v10.0.0 on 2026-12-22. The organization's policy and the repository's supported runners decide where they are stricter.

## Hardening

- Pin every action to a full commit SHA, with its version in a trailing comment: `uses: actions/checkout@<sha> # v<version>`. Look up the current release and its SHA before writing them.
- Set `permissions: {}` at the top of the workflow and grant each job only what it needs, usually `contents: read`.
- Give `actions/checkout` `persist-credentials: false`, unless a later step of that job pushes with the checkout's token.
- Pass untrusted data, such as pull request titles and bodies, issue text, comments, branch names (`github.head_ref` among them), and inputs or step outputs derived from them, through `env:`, and quote the variable in the script. Never expand an untrusted value with `${{ }}` inside `run:` or an action's script input.
- Trigger checks of pull requests with `pull_request`. Use `pull_request_target` or `workflow_run` only when the job needs the base repository's secrets or write access, and then never check out or run the pull request's code in that job.
- Keep secrets out of jobs that run pull request code, and pass a reusable workflow only the secrets it names, never `secrets: inherit`.
- Give every job `timeout-minutes`, and cancel superseded runs of the same branch with `concurrency`.
- Keep the versions a workflow installs in step with the project's manifests, lockfiles, and toolchain files, by reading them (`go-version-file`, `node-version-file`, `rust-toolchain.toml`) instead of repeating the version.

## Workflow Skeleton

Start a CI workflow from this shape, with `<default-branch>` the repository's default branch, then add the language's setup and check steps. Superseded runs are cancelled only for pull requests, so a run on the default branch always finishes:

```yaml
name: CI

on:
  push:
    branches: [<default-branch>]
  pull_request:

permissions: {}

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  check:
    runs-on: ubuntu-latest
    permissions:
      contents: read
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@<sha> # v<version>
        with:
          persist-credentials: false
      # Each language's setup steps: its runtime and its pinned tools
      - uses: j178/prek-action@<sha> # v<version>
        with:
          prek-version: <version>
          install-only: true
      - run: make setup
      - run: make check
      - run: make hooks
```

## Task-Runner Targets

CI calls the task-runner targets instead of repeating their commands, so CI and a contributor's `make check` cannot drift apart. The language's CI section names the setup steps that come first: the runtime and every tool the targets call, at pinned versions. Then the job runs `setup`, `check`, and `build`, each only when the task runner has it (a shell-only project has no `setup`, and only a project that is built has `build`). A language's CI section states any exception, such as Go's lint action. `hooks` runs last, because the local hooks run in the environment `setup` installs; `j178/prek-action`, from prek's author, installs prek at the pinned version and, with `install-only`, leaves running it to the target.

- With `standards.taskRunner` set to `just`, install just with `extractions/setup-just`, pinned by SHA, with its `just-version` input set to a pinned version, and run `just setup`, `just check`, and `just hooks`.
- In a repository whose only language is JavaScript or TypeScript, run `<manager> run setup`, `<manager> run check`, and `<manager> run hooks`.
- With `none`, the job runs the commands themselves, in the order the language's CI section lists them, then the build command when the project is built, and `prek run --all-files`.
- A project that already had a task runner before the standard was applied keeps its CI as it is; when its CI repeats commands a target already runs, suggest calling the target in `advise` and `enforce` mode. CI the standard writes calls the targets.

A workflow that publishes a release or deploys runs in its own job or workflow, with the extra permissions only there, and without restoring caches that pull request runs can write.

## zizmor Findings

The rules above correspond to zizmor's audits `unpinned-uses`, `excessive-permissions`, `artipacked` (credentials persisted by the checkout), `template-injection`, and `dangerous-triggers`, so a finding names the rule it breaks.
