---
name: dd-update-dependencies
description: "Upgrade project dependencies with breaking change research for major version updates. Use when the user asks to \"update dependencies\", \"upgrade packages\", \"upgrade dependencies\", \"update deps\", \"upgrade deps\", \"update npm deps\", \"update Swift packages\", \"cargo update\", \"go get updates\", \"bundle update\", or \"pip upgrade\"."
---

# Update Dependencies

Upgrade project dependencies, researching breaking changes for major version updates.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

Optional filter: the invocation input (the text after the skill name, from the user or a calling skill), for example `react`, `Alamofire`, `serde tokio`

## Task Tracking

At the start, use `update_plan` to track each phase:

1. Review Dependencies
2. User Strategy Selection
3. Research Breaking Changes
4. User Confirmation
5. Execute Upgrades
6. Apply Migrations
7. Verification

When a phase ends the workflow early (for example, no updates available, or the user declines), call `update_plan` with a shortened step list that omits the remaining phases. When a phase does not apply to the chosen strategy (for example, breaking-change research when Skip major leaves no major upgrades), mark it completed without doing it.

## Phase 1: Review Dependencies

Run the `$dd-review-dependencies` skill to detect package managers and discover available updates. If the review reports dependencies up to date, stop.

## Phase 2: User Strategy Selection

Settle each target version before the summary. Prefer the newest release published at least 7 days ago, which gives the ecosystem time to catch and pull a broken or compromised release. Take a newer release only when it fixes an advisory this project is exposed to, and say so.

Present a summary showing:
- Count and list of major updates (with current → target versions)
- Count of minor updates
- Count of patch updates
- Each target held back by the 7-day rule, and each newer release taken for an advisory
- The review's note that it did not cover transitive dependencies, when it gives one
- Each vulnerability the audit found, with the target that fixes it, or that no fixed release exists

Use `request_user_input` for upgrade strategy (Codex `request_user_input` allows up to 3 options per question, so the four strategies are split across two questions):

**Question 1 — Header**: "Approach"
**Options**:
- **Cautious** — Upgrade minor/patch first, then major one-by-one with research
- **All at once** — Research all major changes, then upgrade everything together
- **Major handling** — Defer the major decision (Skip-major or Interactive)

If the user picks **Major handling**, ask a follow-up:

**Question 2 — Header**: "Major handling"
**Options**:
- **Skip major** — Only upgrade minor and patch versions
- **Interactive** — Ask for each major update individually
- **Cancel** — Cancel and return to the previous step

Once the user has picked a strategy, read the changelog or release notes between the current and target versions for every update it keeps, not only major ones, and note any behavior change for Phase 4 and Phase 7.

## Phase 3: Research Breaking Changes

For **each package with a major version update**:

### Step 1: Calculate Version Gap

Identify all major versions between current and target. For example:
- `react: 17.0.2 → 19.0.0` → research v18 AND v19 breaking changes
- `Alamofire: 4.9.1 → 6.0.0` → research v5 AND v6 breaking changes
- `some-lib: 0.3.2 → 0.5.0` → research 0.4 AND 0.5, since before 1.0 each minor version is a major one

### Step 2: Research Each Major Version

Search for migration documentation:

```
Web search: "[package-name] v[X] migration guide"
Web search: "[package-name] v[X] breaking changes"
```

Common sources: GitHub releases page, official docs, changelog files.

A query to an outside service carries only public, subject-level terms: never put source fragments, private identifiers, internal hostnames, customer names, file paths, credentials, or secrets from the project into it, because the query leaves the machine and the provider logs it. A private or internal package name counts as a private identifier, so look up only publicly published packages.

### Step 3: Extract Key Breaking Changes

Identify: API changes (renamed/removed functions), configuration changes, peer/transitive dependency requirements, behavioral changes, deprecated features now removed.

### Step 4: Search Codebase for Affected Code

Use `rg` to find usage of deprecated or changed APIs. Document which files are affected and what changes are needed.

## Phase 4: User Confirmation

For each major update, present:
- Package name and version transition
- Breaking changes found (summarized)
- Files potentially affected (count and list)

Use `request_user_input` to confirm (Codex `request_user_input` allows up to 3 options per question, so the four actions are split across two questions):

**Question 1 — Header**: "Decision"
**Options**:
- **Proceed** — Continue with upgrades and migrations
- **Show details** — Display detailed breaking changes for review
- **Other action** — Defer the choice (Skip-package or Abort)

If the user picks **Other action**, ask a follow-up:

**Question 2 — Header**: "Other action"
**Options**:
- **Skip package** — Exclude a specific package from upgrade
- **Abort** — Cancel the upgrade process
- **Cancel** — Cancel and return to the previous step

If "Show details" selected, display full migration research, then ask again.

## Phase 5: Execute Upgrades

Read the project's commands from settings first: run `.daily-dev/bin/dd-config get commands.test commands.build commands.lint` from the repository root, using `commands.test` (default unset), `commands.build` (default unset), and `commands.lint` (default unset). Each one that is set is the command this skill runs for that purpose, as written, here and in Phase 7; work out the unset ones from the project's config files and scripts. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line.

Before installing, run the `$dd-dev-standards` skill once and read its reference for each ecosystem being upgraded. For JavaScript and TypeScript, read `js-ts-common.md`, and the profile's reference only when the repository settles the profile; do not ask for one, and use the lockfile manager's audit. Its dependency rules apply alongside this phase: they settle when to run the audit and which tools stay pinned exactly. The manifest's existing range style is the project's choice, so the standard's pin rules apply only where the manifest shows none.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `implement` stage with the manifests, lockfiles, and code the upgrades and migrations will touch, and again before editing a file outside that set, so the team's rules for this stage bind the upgrade; they are the project's own choices, which no Daily-Dev default overrides.

Install the target versions settled in Phase 2. Install each target exactly, so no update command resolves a newer release, and keep the manifest's range style (a caret range stays a caret range, starting at the target); write the exact version into the manifest only when its range would still resolve past the target, and never where the standard's reference makes the lockfile the pin: there, keep the range and let the lockfile hold the exact version.

### Cautious Strategy

First upgrade minor and patch only using the package manager's semver-respecting update command, then run tests. If tests fail, stop before proceeding with major upgrades.

### Major Version Upgrades

Update the manifest file (version constraint) and run the install/resolve command. For package managers with a dedicated upgrade command, use it. For others (Swift PM, Maven, Gradle), edit the manifest directly.

## Phase 6: Apply Migrations

### Step 1: Run Codemods (if Available)

Some ecosystems provide automated migration tools:

| Ecosystem | Migration tools |
|---|---|
| React | `npx react-codemod [transform]` |
| Next.js | `npx @next/codemod [transform]` |
| Jest | `npx jest-codemods` |
| Angular | `npx ng update` |
| Rust | `cargo fix` for edition migrations |
| Python | `pyupgrade`, `python-modernize` |

### Step 2: Manual Code Changes

For changes requiring manual intervention:
1. Read the affected file
2. Apply the necessary transformation with `apply_patch`
3. Show the user what changed

### Step 3: Update Configuration Files

If configuration format changed, read current config, transform to new format, write updated config.

## Phase 7: Verification

Run the project's test, build, and lint commands, using the ones the settings in Phase 5 set. Detect which commands are available from the project's config files and scripts. Use project-level task runners when present (`Makefile`, `Taskfile`, `justfile`, npm scripts, etc.). Then run the vulnerability audit for each upgraded ecosystem: the project's own audit when it has one, otherwise the one the standard's reference names. An audit sends the dependency list to an outside service, so when the list holds a private or internal package name, run only the project's own audit, and otherwise say that no audit ran and why. When the audit tool is not installed, say so and suggest its installation command; never install it. Count only the audit's vulnerability results; a license, source, or ban result is not a vulnerability.

When an upgraded package changes how stored content is read or written (a serialization format, a database driver, a migration tool), also run a check that opens existing content written before the upgrade, such as a committed fixture, a copy of a real store, or the migrations run against a copy of the current database. Treat the upgrade as failed until that check passes: tests that write fresh data and read it back pass even when the new version can no longer read what users already have. When no such content or check exists, say so and list the upgrade under remaining manual tasks.

### Report Results

Summarize: packages upgraded (count), breaking changes addressed (count), files modified (count), test results, the audit result for each ecosystem (or that no audit ran), remaining manual tasks.

### Recommend Next Steps

If any migrations could not be automated:
- List specific changes the user needs to review
- Highlight deprecated patterns that need attention
- Note any runtime behavior changes to watch for

Then update or check the active plan and proceed to any remaining task.

## Error Handling

### Discovery Tool Not Available

If the discovery tool is not installed, `$dd-review-dependencies` will note it. Fall back to manual version checking via web search.

### Network Errors During Research

If web search/fetch fails: retry with alternative search terms, provide manual research links, proceed with caution warning that migration research may be incomplete.

### Test Failures After Upgrade

- Stop the upgrade process
- Suggest rollback: restore manifest and lockfile from git, then reinstall
- Identify which package likely caused the failure

### Migration Research Incomplete

If official migration docs are not found: check the package's repository for issues and discussions, note as "migration research incomplete — proceed with caution."
