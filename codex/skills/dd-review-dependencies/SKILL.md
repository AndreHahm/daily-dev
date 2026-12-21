---
name: dd-review-dependencies
description: "Detect package managers and discover outdated or vulnerable dependencies. Returns structured findings without upgrading. Use when the user asks to \"review dependencies\", \"check for outdated packages\", \"check dependencies\", \"scan dependencies\", or \"dependency review\"."
---

# Review Dependencies

Detect package managers and discover outdated or vulnerable dependencies. Analysis only. Does not upgrade.

## Step 1: Detect Package Managers

Identify which package managers are in use by searching for config files:

| Config file | Package manager | Lockfile | Ecosystem |
|---|---|---|---|
| `package.json` | npm / yarn / pnpm | `package-lock.json` / `yarn.lock` / `pnpm-lock.yaml` | Node.js |
| `Package.swift`, `*.xcodeproj` | Swift Package Manager | `Package.resolved` | Swift |
| `pyproject.toml`, `requirements.txt`, `setup.py` | pip / poetry / uv | `poetry.lock`, `uv.lock` | Python |
| `Cargo.toml` | cargo | `Cargo.lock` | Rust |
| `go.mod` | Go modules | `go.sum` | Go |
| `Gemfile` | Bundler | `Gemfile.lock` | Ruby |
| `pom.xml` | Maven | — | Java |
| `build.gradle`, `build.gradle.kts` | Gradle | `gradle.lockfile` | Java/Kotlin |

Swift dependencies can live in `Package.swift` or be configured directly in the Xcode project file (`.xcodeproj`/`.xcworkspace`). For Xcode-managed dependencies, inspect the project's package references.

Detection steps:

1. Search for config files in the project root and subdirectories (exclude vendored directories)
2. If a lockfile exists, use the corresponding package manager variant (e.g., `yarn.lock` → yarn, `pnpm-lock.yaml` → pnpm)
3. If **multiple instances of the same package manager** found (e.g., monorepo with several `package.json` files): use `request_user_input` to let the user pick one (Codex `request_user_input` choices are mutually exclusive). For an "all of them" workflow, ask follow-up free-form input or run the review per instance.
4. If **multiple package managers** found: use `request_user_input` to let the user pick one
5. If **none** found: inform user and stop

## Step 2: Discovery

Run the appropriate discovery command to find available updates:

| Package manager | Discovery command | Notes |
|---|---|---|
| npm | `ncu --format group` | Requires `npm-check-updates`. Suggest `npm install -g npm-check-updates` if missing. |
| yarn | `ncu --format group` or `yarn upgrade-interactive` | |
| pnpm | `ncu --format group` or `pnpm outdated` | |
| Swift PM | Check resolved versions in `Package.resolved` against latest releases via web search | No built-in outdated command. Read `Package.swift` or inspect the Xcode project to identify dependencies and their current version constraints. |
| pip | `pip list --outdated` | |
| poetry | `poetry show --outdated` | |
| uv | `uv pip list --outdated` | |
| cargo | `cargo outdated` | Requires `cargo-outdated`. Fall back to comparing `Cargo.toml` versions via web search. |
| Go modules | `go list -m -u all` | |
| Bundler | `bundle outdated` | |
| Maven | `mvn versions:display-dependency-updates` | |
| Gradle | `gradle dependencyUpdates` | Requires `com.github.ben-manes.versions` plugin. |

Categorize updates:
- **Major** (breaking changes) — requires migration research
- **Minor** (new features, backward compatible)
- **Patch** (bug fixes)

Count a minor bump of a direct dependency still on 0.x (for example 0.3 -> 0.4) as **Major**: semantic versioning makes no compatibility promise before 1.0, so these releases break as often as major ones.

Some discovery commands list only the dependencies the manifest names, not transitive ones; `npm outdated` does unless given `--all` (npm 11.21.3, checked 2026-12-19). When the report rests on such a command, say that it does not cover transitive dependencies, which can hold vulnerabilities too.

Then audit each ecosystem for known vulnerabilities, using the first source that applies:

1. The project's own audit: a task-runner target, a package script, or a CI step.
2. Otherwise the audit command the development standard names for that ecosystem. Run the `$dd-dev-standards` skill once, only to measure against it: while it is loaded, change no file, ask no question, and write no report of its own, and take only the audit command from the ecosystem's reference; for JavaScript and TypeScript, use the lockfile manager's audit without settling a profile.
3. Otherwise say that no audit ran for that ecosystem.

Report each vulnerability as a P0 finding; count only the audit's vulnerability results, since a license, source, or ban result is not a vulnerability. When the audit tool is not installed, say so and suggest its installation command; never install it. An audit sends the dependency list to an outside service, so the privacy rule in Step 3 applies to it: when the list holds a private or internal package name, run only the project's own audit, which the project already chose, and otherwise say that no audit ran and why.

## Step 3: Report Findings

If the discovery tool is not installed, suggest the installation command (see Step 2 notes column). If no tool exists for the ecosystem, fall back to manual version checking via web search. A query to an outside service carries only public, subject-level terms: never put source fragments, private identifiers, internal hostnames, customer names, file paths, credentials, or secrets from the project into it, because the query leaves the machine and the provider logs it. A private or internal package name counts as a private identifier, so look up only publicly published packages. When the lookup is unavailable, continue from the local evidence, say the check did not run, and never invent a source.

If no updates are available and no audit found a vulnerability, report that dependencies are up to date. Otherwise present the findings in the output format below.

Then update or check the active plan and proceed to any remaining task.

## Output Format

Return findings as a numbered list. For each finding:

```
### [P<N>] <title (imperative, <=80 chars)>

**Package:** `<name>` <current> -> <latest>
**Manager:** <npm/pip/cargo/etc.>

<one paragraph: why this matters, known vulnerabilities if any, major version gap>
```

After all findings, add:

```
## Overall Verdict

**Dependencies:** <up to date | updates available | vulnerabilities found>

<summary with counts: N vulnerabilities, N major, N minor, N patch, and each ecosystem no audit ran for>
```

Use `vulnerabilities found` whenever an audit found one, even when updates are also available.

## Priority Levels

- **P0** — Known security vulnerability (CVE) in the current version
- **P1** — Multiple major versions behind (e.g., React 17 → 19)
- **P2** — One major version behind or significantly outdated minor versions
- **P3** — Minor or patch updates available
