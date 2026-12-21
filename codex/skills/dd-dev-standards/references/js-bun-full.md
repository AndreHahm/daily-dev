# Bun

Bun runs the code, manages the dependencies, runs the package scripts, and runs the tests. Checked with Bun 1.4.4 and `@types/bun` 1.5.0 on 2026-12-21.

## Runtime

- Run the TypeScript sources directly with `bun src/<entry>.ts`.
- Add `"module": "preserve"`, `"moduleResolution": "bundler"`, and `"types": ["bun"]` to `tsconfig.json`, and add `@types/bun` as a development dependency.
- Record the Bun version as `"packageManager": "bun@<version>"`.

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

Run the tests with `bun test`, and import the test API from `bun:test`. Set the coverage gate in `bunfig.toml` as a fraction:

```toml
[test]
coverageThreshold = 0.8
```

Make the `test` script `bun test --coverage`, which applies the gate. A focused run without `--coverage`, such as `bun test <file>`, skips it.

## Audit

`bun audit --audit-level=moderate`. Allow a reviewed advisory with `--ignore <GHSA-id>`, and write why next to the flag. Dependabot opens version updates for Bun but no security updates, so this audit in CI is the project's vulnerability check.

## CI

Set up Bun with `oven-sh/setup-bun`, pinned by SHA, with `bun-version-file: package.json`, which reads the version from `packageManager`.
