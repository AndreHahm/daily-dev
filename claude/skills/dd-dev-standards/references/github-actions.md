# GitHub Actions

Workflows and actions on GitHub Actions. Checked with actionlint 1.7.12 and zizmor 1.32.0 on 2026-12-21. The organization's policy and the repository's supported runners decide where they are stricter.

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
```

A workflow that publishes a release or deploys runs in its own job or workflow, with the extra permissions only there, and without restoring caches that pull request runs can write.

## zizmor Findings

The rules above correspond to zizmor's audits `unpinned-uses`, `excessive-permissions`, `artipacked` (credentials persisted by the checkout), `template-injection`, and `dangerous-triggers`, so a finding names the rule it breaks.
