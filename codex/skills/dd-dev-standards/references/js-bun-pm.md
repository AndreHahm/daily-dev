# Node.js with Bun as Package Manager

Bun installs the dependencies and runs the package scripts, Node.js runs the code, and Vitest runs the tests, so the code stays portable to plain Node.js. Checked with Bun 1.4.4, Node.js 24.23, and Vitest 5.1.2 on 2026-12-21.

## Runtime

- Develop and run CI on the current Active LTS release of Node.js, looked up before writing it, and write it to `.node-version`. `engines.node` keeps the floor of `>=24`.
- Leave Bun's own APIs (`Bun.` globals and `bun:` modules) out of the code, since Node.js runs it.
- Record the Bun version as `"packageManager": "bun@<version>"`.
- `bun run <script>` keeps each tool's own runtime, so Vitest and a script that calls `node` run on Node.js. Leave out `bun --bun run` and bunfig's `[run] bun = true`, which force them onto Bun.

## Dependencies

- Set the release delay and, in an application, exact pins in `bunfig.toml`:

  ```toml
  [install]
  minimumReleaseAge = 86400
  exact = true
  ```

  `minimumReleaseAge` is in seconds and is off unless set, so set it in every bun project. A library leaves `exact` out and pins only oxfmt, with `bun add -d -E oxfmt@<version>`.
- Bun runs dependencies' install scripts only for the packages in `trustedDependencies` in `package.json`, plus a built-in list of popular packages. Add a package to `trustedDependencies` only after reviewing its script.
- Add dependencies with `bun add <package>`, and development tools with `bun add -d <package>`. Install in CI with `bun install --frozen-lockfile`.
- Keep the lockfile as the text `bun.lock`.

## Tests

Run Vitest with its coverage provider, `@vitest/coverage-v8` at the same version as Vitest. Make the `test` script `vitest run --coverage --coverage.thresholds.lines=<percent>`, so the gate applies to the full run, and run a single file without the gate with `bunx vitest run <file>`. Import the test API from `vitest`.

## Audit

`bun audit --audit-level=moderate`. Allow a reviewed advisory with `--ignore <GHSA-id>`, and write why next to the flag. Dependabot opens version updates for Bun but no security updates, so this audit in CI is the project's vulnerability check.

## CI

Set up both runtimes, pinned by SHA: `actions/setup-node` with `node-version-file: .node-version`, and `oven-sh/setup-bun` with `bun-version-file: package.json`, which reads the version from `packageManager`.
