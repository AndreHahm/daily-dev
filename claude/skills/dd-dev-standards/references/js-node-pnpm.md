# Node.js with pnpm

Node.js runs the code, pnpm manages the dependencies, and Vitest runs the tests. Checked with Node.js 24.23 and 26.15.1, pnpm 12.25.1, and Vitest 5.1.2 on 2026-12-21.

## Runtime

Develop and run CI on the current Active LTS release of Node.js, looked up before writing it. Write it to `.node-version` so every tool reads the same version. `engines.node` keeps the floor of `>=24`.

## pnpm

- Use pnpm 11 or later, and record it as `"packageManager": "pnpm@<version>"`.
- pnpm 11 and later already delay new releases by a day (`minimumReleaseAge: 1440`), refuse unreviewed build scripts (`strictDepBuilds: true`), and block dependencies from unusual sources (`blockExoticSubdeps: true`). Keep these defaults; set a stricter value in `pnpm-workspace.yaml` when the organization asks for one, and never a weaker one.
- When an install fails because a dependency has a build script, review the script and allow only that package with `allowBuilds: { <package>: true }` in `pnpm-workspace.yaml`, or with `pnpm approve-builds`. Leave `ignore-scripts` unset, because it also blocks the project's own lifecycle scripts, such as `prepare`.
- Add dependencies with `pnpm add <package>` and development tools with `pnpm add -D <package>`, adding `-E` wherever the pin rules ask for an exact version.
- Install in CI with `pnpm install --frozen-lockfile`.

## Tests

Run Vitest with its coverage provider, `@vitest/coverage-v8` at the same version as Vitest. Make the `test` script `vitest run --coverage --coverage.thresholds.lines=<percent>`, so the gate applies to the full run, and run a single file without the gate with `pnpm exec vitest run <file>`. Import the test API from `vitest`.

## Audit

`pnpm audit --audit-level=moderate`.

## CI

Set up pnpm with `pnpm/action-setup` and Node.js with `actions/setup-node`, both pinned by SHA. Give `setup-node` the `node-version-file: .node-version` input and `cache: pnpm`.
