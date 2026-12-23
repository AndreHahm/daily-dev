---
name: dd-bump-version
description: "Bump the project version: find the version files, propose a semantic version from the changes since the last release, update the files, and move the changelog's Unreleased entries under the new version. Does not commit or tag. Use when the user asks to \"bump the version\", \"bump version\", \"release a new version\", \"prepare a release\", \"cut a release\", or \"set the version to <x.y.z>\"."
---

# Bump Version

Bump the project's version for a release. The result is a set of uncommitted file changes; committing, tagging, and publishing stay with the user or a shipping workflow.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

Optional: the invocation input (the text after the skill name, from the user or a calling skill) names a bump level (`major`, `minor`, `patch`) or an exact version.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Find the version files
2. Choose the new version
3. Run `$dd-changelog-rules` skill
4. Update the files
5. Report

## Step 1: Find the Version Files

Look in the repository root (`git rev-parse --show-toplevel`) and in any workspace packages the root manifest lists for files that hold the project's version:

- `package.json` (`version`), with its lock file (`package-lock.json`, `pnpm-lock.yaml`, or `yarn.lock`)
- `Cargo.toml` (`[package] version` or `[workspace.package] version`), with `Cargo.lock`
- `pyproject.toml` (`[project] version` or `[tool.poetry] version`), or a `__version__` the build configuration points at
- A plain `VERSION` or `version.txt` file
- Any other version location the project's docs or agent instructions name

If none exists, tell the user there is nothing to bump, call `update_plan` with a shortened step list that omits the remaining steps, and skip to the continuation line at the end of Step 5. If the files disagree on the current version, list them and use `request_user_input` to ask which one is authoritative.

## Step 2: Choose the New Version

If the invocation input gives an exact version, use it. Otherwise find the changes since the last release: the latest tag (`git describe --tags --abbrev=0`) and the commits after it (`git log --oneline <tag>..HEAD`), plus the changelog's Unreleased section if one exists. Without a tag, use the whole history.

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and follow its loading section for the `ship` stage with the version files from Step 1 and the changelog, so the team's rules for this stage bind the proposed version and the file changes in Step 4. They supplement the conventions in this skill and the changelog rules and win where they conflict, because they are the project's own choices, apart from the Rules below, which keep committing, tagging, and publishing with the user.

Propose a level by Semantic Versioning: breaking changes bump the major version (the minor version while the major version is 0), new features bump the minor version, and fixes bump the patch version. Present the current version, the proposed version, and the changes that drove the choice. Then use `request_user_input` to confirm, listing the proposed level first as (Recommended) and the other two levels as alternatives; a pre-release or exact version can come through the free-form option.

## Step 3: Run `$dd-changelog-rules` Skill

Run the `$dd-changelog-rules` skill to load the changelog conventions.

## Step 4: Update the Files

1. Set the new version in every file from Step 1. Prefer the ecosystem's own command when it is available, because it also updates the lock file (for example `npm version <version> --no-git-tag-version`, `poetry version <version>`, or `cargo set-version <version>`); otherwise edit the file and refresh the lock file entry with the package manager.
2. If the changelog exists, move the entries of its Unreleased section under a new heading for the version and today's date (`date +%Y-%m-%d`), leave an empty Unreleased section, and update the comparison links, all as the loaded changelog rules describe. If the Unreleased section is empty, say so in the report instead of adding an empty release. Do not create a changelog that does not exist.
3. Check the edits with `git diff -- <the files from Step 1, their lock files, and the changelog>` and confirm that they change only version entries and the changelog sections.

## Step 5: Report

Summarize the old and new version, each changed file, and the changelog section that moved. Say that nothing is committed or tagged, and suggest the tag name the project's existing tags follow (for example `v1.4.0`).

Then update or check the active plan and proceed to any remaining task.

## Rules

- Never commit, tag, push, or publish.
- Change only version fields, lock file version entries, and the changelog.
- Keep every version file at the same version.
