# JavaScript and TypeScript

Rules every JavaScript and TypeScript profile shares: the language settings, oxlint and oxfmt, package scripts, dependencies, hooks, CI, and migration. Checked with TypeScript 7.1.2, oxlint 1.98.0, oxfmt 0.83.0, Vitest 5.1.2, Node.js 24.23 and 26.15.1, pnpm 12.25.1, and Bun 1.4.4 on 2026-12-21.

## Language

- Write ECMAScript modules only: set `"type": "module"` in `package.json`.
- Use TypeScript 7 or later, and type-check with `tsc --noEmit`. Node.js and Bun strip types without checking them, so a program that runs can still have type errors.
- Start every `tsconfig.json` from these options, then add the runtime's settings:

  ```jsonc
  {
    "compilerOptions": {
      "target": "esnext",
      "noEmit": true,
      "allowImportingTsExtensions": true,
      "strict": true,
      "noUncheckedIndexedAccess": true,
      "exactOptionalPropertyTypes": true,
      "noImplicitOverride": true,
      "noPropertyAccessFromIndexSignature": true,
      "verbatimModuleSyntax": true,
      "isolatedModules": true
    },
    "include": ["src"]
  }
  ```

- Write relative imports with their `.ts` extension (`./greeting.ts`). Node.js needs it to run the sources directly, and Bun accepts it, so one style serves every profile.

## Code That Runs on Node.js

When Node.js runs the code, it runs the TypeScript sources directly. Add `"module": "nodenext"`, `"types": ["node"]`, and `"erasableSyntaxOnly": true` to `tsconfig.json`, and add `@types/node` as a development dependency. `erasableSyntaxOnly` rejects syntax Node.js cannot strip, such as `enum`, namespaces with values, and parameter properties; use union types and plain objects instead. Declare the floor with `"engines": { "node": ">=24" }`, and run an entry point with `node src/<entry>.ts`.

## Library Builds

A library that other projects install publishes JavaScript and declaration files, compiled with `tsc`. Add a `tsconfig.build.json`:

```json
{
  "extends": "./tsconfig.json",
  "compilerOptions": {
    "noEmit": false,
    "allowImportingTsExtensions": false,
    "rewriteRelativeImportExtensions": true,
    "declaration": true,
    "outDir": "out",
    "rootDir": "src"
  },
  "exclude": ["src/**/*.test.ts"]
}
```

Build with `tsc -p tsconfig.build.json`. Point the `exports` field of `package.json` at the output folder, list it in `"files": ["out"]`, and keep it in `.gitignore`. Without `files`, packing leaves out everything `.gitignore` lists, so the published package would hold only `package.json`; check with `pnpm pack --dry-run` or `bun pm pack --dry-run`. `rewriteRelativeImportExtensions` turns `./greeting.ts` into `./greeting.js` in the output. An application needs no build step.

## Lint and Format

- Lint with oxlint. In `.oxlintrc.json`, set `"plugins": ["typescript", "import", "unicorn", "oxc"]`. Setting `plugins` replaces the default set, so the list keeps `oxc` as well.
- Format with oxfmt, configured in `.oxfmtrc.json` with `"$schema": "./node_modules/oxfmt/configuration_schema.json"`. oxfmt is still before 1.0, so pin it exactly even in a library. Its default line width is 100. It also formats JSON, YAML, and Markdown, and it orders the keys of `package.json` differently from the package managers, so run the formatter after every change to a configuration file, by hand or through the package manager. Use Prettier instead only when the project needs a Prettier plugin that oxfmt lacks.
- Both tools skip what `.gitignore` lists. Keep `node_modules/` and build output there, or oxlint lints the installed packages.

## Tests

Put tests next to the code they cover, as `<name>.test.ts`. The profile names the test runner and its coverage gate. Coverage counts only the files the tests import, so a module no test imports does not lower it.

## Package Scripts

Give `package.json` these scripts, and run them instead of calling the tools directly. `<manager>` is the project's package manager:

| Script | Command |
|---|---|
| `setup` | The profile's frozen-lockfile install |
| `lint` | `<manager> run format:check && oxlint && <manager> run typecheck` |
| `lint:fix` | `oxlint --fix` |
| `format` | `oxfmt` |
| `format:check` | `oxfmt --check` |
| `typecheck` | `tsc --noEmit` |
| `test` | The profile's test runner with its coverage gate |
| `audit` | The profile's audit command |
| `check` | `<manager> run lint && <manager> run test && <manager> run audit` |
| `hooks` | `prek run --all-files` |
| `hooks:install` | `prek install` |
| `build` | `tsc -p tsconfig.build.json` (libraries only) |

In a repository whose only language is JavaScript or TypeScript, these scripts are the task runner, and no task-runner file is added. They carry the shared gates' targets (`hooks-install` is `hooks:install`), and `lint` covers the format check, the linter, and the type checker, as the `lint` target does. Run the install as `<manager> run setup`: `pnpm setup` is pnpm's own command, which installs pnpm itself. In a repository with other languages as well, the task-runner targets call `<manager> run <script>`.

## Dependencies

- Pin an application's dependencies and development tools exactly. With a profile, set its save-exact option (`saveExact` for pnpm, `exact` in `bunfig.toml` for Bun) and add packages as the profile says; with npm or Yarn, pass `-E` on each add. Give a library's dependencies and development tools ranges, apart from oxfmt, which is exact everywhere.
- Set the manager's version in the `packageManager` field of `package.json`, so contributors and CI use the same one.
- Commit the lockfile, and install it unchanged in CI with the manager's frozen-lockfile install.
- Audit after each change to the lockfile and before committing it, and in CI, at the `moderate` level. The profile names the command.

## Pre-Commit Hooks

Run the package scripts as local hooks, so the versions in the lockfile are the only pins:

```yaml
  - repo: local
    hooks:
      - id: oxlint
        name: oxlint
        entry: <manager> run lint:fix
        language: system
        types_or: [javascript, jsx, ts, tsx]
        pass_filenames: false
      - id: oxfmt
        name: oxfmt
        entry: <manager> run format
        language: system
        pass_filenames: false
      - id: tsc
        name: tsc
        entry: <manager> run typecheck
        language: system
        types_or: [ts, tsx]
        pass_filenames: false
```

Replace `<manager>` with the project's package manager. Leave the tests out of the hooks; they run in CI and in the `test` script.

## CI

Set up the runtime and the manager with their official actions, pinned by SHA, at the versions the project declares. Then run the `setup` and `check` scripts, and `build` for a library, as `<manager> run <script>`, followed by the hooks as the shared CI skeleton says.

## Migrating Existing Projects

- From npm or Yarn to pnpm: run `pnpm import`, which writes `pnpm-lock.yaml` from the existing lockfile, then delete the old lockfile and `node_modules/`, and reinstall.
- From a binary `bun.lockb`: run `bun install --save-text-lockfile` and delete `bun.lockb`, because Dependabot reads only the text `bun.lock`.
- From ESLint or Prettier: remove them and their configuration, add oxlint and oxfmt, and apply `lint:fix` and `format` in a commit of their own.
- From ts-node, tsx, or a build step for an application: run the sources directly as the runtime section says, and replace the syntax `erasableSyntaxOnly` rejects.
