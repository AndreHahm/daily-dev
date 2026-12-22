# Node.js with pnpm

Node.js runs the code, pnpm manages the dependencies, and Vitest runs the tests. Checked with Node.js 24.23 and 26.15.1, pnpm 12.25.1, and Vitest 5.1.2 on 2026-12-21.

## Runtime

Develop and run CI on the current Active LTS release of Node.js, looked up before writing it. Write it to `.node-version` so every tool reads the same version. `engines.node` keeps the floor of `>=24`.

## pnpm

- Use pnpm 11 or later, and record it as `"packageManager": "pnpm@<version>"`.
- pnpm 11 and later already delay new releases by a day (`minimumReleaseAge: 1440`), refuse unreviewed build scripts (`strictDepBuilds: true`), and block dependencies from unusual sources (`blockExoticSubdeps: true`). Keep these defaults; set a stricter value in `pnpm-workspace.yaml` when the organization asks for one, and never a weaker one.
- When an install fails because a dependency has a build script, review the script and allow only that package with `allowBuilds: { <package>: true }` in `pnpm-workspace.yaml`, or with `pnpm approve-builds`. Leave `ignore-scripts` unset, because it also blocks the project's own lifecycle scripts, such as `prepare`.
- In an application, set exact pins in `pnpm-workspace.yaml`, so `pnpm add` saves each version without a range (checked with pnpm 11.29.1 and 12.30.1 on 2026-12-22):

  ```yaml
  saveExact: true
  ```

- Add dependencies with `pnpm add <package>` and development tools with `pnpm add -D <package>`, by bare name, so pnpm picks the newest release past the delay instead of a version looked up in the registry. A version in the add changes two things (checked with pnpm 12.30.1 on 2026-12-22): a range such as `<package>@24` is saved as a range even with `saveExact` or `-E`, and an exact version released within the delay is written to `minimumReleaseAgeExclude`, which lifts the delay for that package. When the project needs a version other than the newest, name an exact one released before the delay. When an add wrote a `minimumReleaseAgeExclude` entry the user did not approve, remove the entry and add the package again by name, so the lockfile holds no release within the delay.
- A library leaves `saveExact` unset and adds `-E` only for oxfmt.
- Install in CI with `pnpm install --frozen-lockfile`.
- `pnpm-lock.yaml` holds two YAML documents, the first pinning pnpm itself, so give the builtin `check-yaml` hook `args: [--allow-multiple-documents]`; without it, `prek run --all-files` fails on the lockfile (checked with pnpm 12.30.1 and prek 0.6.2 on 2026-12-22).

## Tests

Run Vitest with its coverage provider, `@vitest/coverage-v8` at the same version as Vitest. Make the `test` script `vitest run --coverage --coverage.thresholds.lines=<percent>`, so the gate applies to the full run, and run a single file without the gate with `pnpm exec vitest run <file>`. Import the test API from `vitest`.

## Audit

`pnpm audit --audit-level=moderate`.

## CI

Set up pnpm with `pnpm/action-setup` and Node.js with `actions/setup-node`, both pinned by SHA. Give `setup-node` the `node-version-file: .node-version` input and `cache: pnpm`.
