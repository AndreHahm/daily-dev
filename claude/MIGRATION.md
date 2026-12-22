# Migrations

Versioned breaking change migrations for the Claude Code edition of Daily-Dev. Each migration runs once during an update (`daily-dev update`, or `/dd-update-daily-dev`) when an install target's `claude.configVersion` is below the migration's version number.

Migrations are executed in ascending order. After all applicable migrations complete, `claude.configVersion` is set to the highest migration version.

Each install target (see [SETUP.md](SETUP.md) Step 1, "Install Scope") keeps its own `claude.configVersion`: the User install in `~/.daily-dev/config.json`, a Repository install in its file in `~/.daily-dev/projects/`. A migration applies to User scope only unless it says otherwise, since Versions 1 to 9 edit user-level files and predate Repository scope; a Repository install starts at the current version. A new migration names the scopes it applies to and, for Repository scope, uses the files from SETUP.md's "Install Target" table.

The daily-dev CLI runs every migration as code. Versions 1 to 10 keep runnable **Steps** for installs that update without it, where `<pin>` is the release that UPDATE.md's Phase 1 Step 1 picks; from Version 11 on, an entry states its condition and effect, links the module that implements it, and only the CLI runs it, as part of `daily-dev update` (see [`cli/README.md`](../cli/README.md)).

## Version 1: Migrate from `npx skills`

**Condition:** `~/.claude/skills/finalize` is a symlink pointing into `~/.agents/skills/`.

**Skip if:** The condition is not met (user never used `npx skills`).

### Steps

1. Ask the user: consume only (clone), contribute (fork), or maintain (source)?
2. Clone the repo to `~/.daily-dev/repo/` (see SETUP.md Step 1 for the exact commands per mode)
3. For each Daily-Dev skill (where `~/.claude/skills/<name>` is a symlink into `~/.agents/skills/` and has a matching directory `dd-<name>` in `~/.daily-dev/repo/claude/skills/`):
   - Read the installed file at `~/.claude/skills/<name>/SKILL.md` (resolve symlink first)
   - Read the upstream version at `~/.daily-dev/repo/claude/skills/dd-<name>/SKILL.md`
   - Note whether the user has customized this skill (contents differ)
4. Remove old installations: `npx skills remove -g -y <name>` for each Daily-Dev skill
5. Copy skills from the repo under their `dd-` names. For customized skills, copy the user's version to `~/.claude/skills/dd-<name>` instead
6. Initialize `~/.daily-dev/config.json` with `repoMode` and a `claude` object holding `excludeSkills: []` and `ref` set to `git -C ~/.daily-dev/repo rev-parse HEAD`
7. Report migration complete

## Version 2: Remove Skill Permissions

**Condition:** `~/.claude/settings.json` contains any `Skill(...)` entries in `permissions.allow`.

**Skip if:** No `Skill(...)` entries exist in `permissions.allow`.

### Steps

1. Use `AskUserQuestion` to ask whether the user runs Claude Code in auto mode, with **Yes, auto mode** and **No** as options.
2. If yes, read `~/.claude/settings.json`, remove all entries matching `Skill(...)` from the `permissions.allow` array, and write the file back. If no, leave the entries in place.

Claude Code 2.1.19 changed skills without additional permissions or hooks to be allowed without requiring approval. In auto mode this makes the entries unnecessary. Outside auto mode, Claude Code still asks for permission the first time each skill is invoked, so the entries remain useful.

## Version 3: Nest Edition Config Keys

**Condition:** `~/.daily-dev/config.json` has any of `lastUpdateHead`, `excludeSkills`, or `configVersion` at the top level.

**Skip if:** None of those keys exist at the top level (already nested under `claude.*`, or the file does not yet exist).

### Steps

The Claude edition's config keys move from the top level into a `claude` object so the Codex edition can use a parallel `codex` object without colliding. `repoMode` and `oracle` stay at the top level (they are shared or skill-scoped).

1. Read `~/.daily-dev/config.json`.
2. Move the existing top-level `lastUpdateHead`, `excludeSkills`, and `configVersion` values into a `claude` object. Defaults if missing: `excludeSkills: []`, `configVersion: 0`. `lastUpdateHead` is required and must already be present for any user reaching this migration.
3. Remove the original top-level `lastUpdateHead`, `excludeSkills`, and `configVersion` keys.
4. Preserve `repoMode`, `oracle`, and any `codex` object untouched.
5. Write the file back.

Example: `jq '. + {claude: {lastUpdateHead, excludeSkills: (.excludeSkills // []), configVersion: (.configVersion // 0)}} | del(.lastUpdateHead, .excludeSkills, .configVersion)' ~/.daily-dev/config.json` (then move the result into place).

## Version 4: Allow Daily-Dev Skills Outside Auto Mode

Version 2 removed `Skill(...)` allow entries for every user. Outside auto mode, Claude Code then asks for permission the first time each skill is invoked, which interrupts nested pipelines such as `/dd-finalize`.

**Condition:** At least one installed Daily-Dev skill has no `Skill(<name>)` entry in `permissions.allow` of `~/.claude/settings.json`.

**Skip if:** Every installed Daily-Dev skill already has its entries.

### Steps

1. Use `AskUserQuestion` to ask whether the user runs Claude Code in auto mode, with **No, add skill permissions** (Recommended) and **Yes, auto mode** as options. If Version 2 already asked this in the same update run, reuse that answer instead of asking again. If the user runs auto mode, skip the remaining steps.
2. List the installed Daily-Dev skills: directories in `~/.claude/skills/` that also exist in `~/.daily-dev/repo/claude/skills/`, minus `claude.excludeSkills`.
3. Read `~/.claude/settings.json`. For each listed skill, add `Skill(<name>)` and `Skill(<name> *)` to `permissions.allow` if missing. The first matches an invocation without arguments, the second one with arguments. Keep every other entry and key unchanged, then write the file back.

## Version 5: Enable Task Tools

Daily-Dev workflow skills track their steps with `TaskCreate` and `TaskList`. Claude Code enables these tools by default only on Opus 4.7, Sonnet 4.6, Haiku 4.5, and earlier models, so newer models skip the task tracking that keeps nested pipelines on course.

**Condition:** `~/.claude/settings.json` does not set `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` to `"1"`.

**Skip if:** `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` is already `"1"`.

### Steps

1. Read `~/.claude/settings.json` (treat a missing file as `{}`).
2. Set `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` to `"1"`, creating the `env` object if missing. Keep every other entry and key unchanged, then write the file back.
3. Tell the user the setting takes effect in new sessions.

## Version 6: Prefix Daily-Dev Skills with `dd-`

Every Daily-Dev skill now carries the `dd-` prefix (for example `/finalize` is now `/dd-finalize`). The update flow detects the folder renames and moves installed skills to the new names. This migration renames the config and permission entries that still use the old names.

**Condition:** `claude.excludeSkills` in `~/.daily-dev/config.json`, or `permissions.allow` in `~/.claude/settings.json`, contains an old skill name `<name>` for which `dd-<name>` exists in the fetched remote's `claude/skills/`.

**Skip if:** No such entry exists.

### Steps

1. List the new skill names from the fetched remote: `git -C ~/.daily-dev/repo ls-tree --name-only <pin> claude/skills/`. Each `dd-<name>` maps the old name `<name>` to the new one.
2. In `~/.daily-dev/config.json`, replace each mapped old name in `claude.excludeSkills` with its `dd-` name. Keep every other key unchanged, then write the file back.
3. In `~/.claude/settings.json`, replace each `Skill(<name>)` and `Skill(<name> *)` entry in `permissions.allow` whose `<name>` is mapped with `Skill(dd-<name>)` and `Skill(dd-<name> *)`. Keep every other entry and key unchanged, then write the file back.
4. Tell the user that their own instructions, memory, or custom workflows that invoke Daily-Dev skills by their old names (such as `/finalize`) need updating to the `dd-` names.

## Version 7: Offer Secret Protection

Daily-Dev now ships optional hooks and deny rules that keep the agent from reading, printing, or changing credentials.

**Condition:** `~/.daily-dev/config.json` has no `claude.secretProtection` object.

**Skip if:** `claude.secretProtection` already exists (the user enabled or declined it before).

### Steps

1. Read the Secret Protection step from the fetched remote (`git -C ~/.daily-dev/repo show <pin>:claude/SETUP.md`, Step 6). Explain the feature and its trade-offs to the user, and ask the same questions it asks.
2. Record the answer in `~/.daily-dev/config.json`, without running the step's commands: `{"enabled": false}` for a decline; otherwise `{"enabled": true, "presets": [...], "managedDeny": []}`, with `presets` holding `dd-security-baseline` and, if chosen, `dd-security-tripwires` (empty for hooks only).
3. Phase 3 Step 5 (Refresh Hooks and Rules) of the update then installs the hooks and adds the preset rules, recording them as managed. Tell the user they take effect in new sessions.

## Version 8: Offer Task Continuation

Daily-Dev now ships an optional `Stop` hook that keeps multi-step workflows going while the session's task list has open tasks.

**Condition:** `~/.daily-dev/config.json` has no `claude.taskContinuation` object.

**Skip if:** `claude.taskContinuation` already exists (the user enabled or declined it before).

### Steps

1. Read the Task Continuation step from the fetched remote (`git -C ~/.daily-dev/repo show <pin>:claude/SETUP.md`, Step 7). Explain the hook and its trade-off to the user, and ask whether to enable it.
2. Record the answer in `~/.daily-dev/config.json` as `claude.taskContinuation`, without running the step's commands: `{"enabled": true}` or `{"enabled": false}`.
3. Phase 3 Step 5 (Refresh Hooks and Rules) of the update then installs and registers the hook. Tell the user it takes effect in new sessions.

## Version 9: Offer Permission Presets

Daily-Dev now ships optional permission presets that cut down on prompts for routine read-only and test commands.

**Condition:** `~/.daily-dev/config.json` has no `claude.permissionPresets` object.

**Skip if:** `claude.permissionPresets` already exists (the user enabled or declined it before).

### Steps

1. Read the Permission Presets step from the fetched remote (`git -C ~/.daily-dev/repo show <pin>:claude/SETUP.md`, Step 8). Explain the presets and their trade-off to the user, and ask the same question it asks.
2. Record the answer in `~/.daily-dev/config.json` as `claude.permissionPresets`, without running the step's commands: `{"presets": [...], "managed": {"allow": [], "ask": [], "deny": []}}`, with `presets` holding `dd-readonly` and, if chosen, `dd-dev-tools`, or empty for a decline.
3. Phase 3 Step 5 (Refresh Hooks and Rules) of the update then adds the preset rules, recording them as managed. Tell the user they take effect in new sessions.

## Version 10: Move to the daily-dev CLI

Daily-Dev now ships a command-line tool, `daily-dev`, that updates every install from one pinned commit and runs the migrations as code. It needs [uv](https://docs.astral.sh/uv/). This is the last migration with runnable steps: the ones after it need the CLI.

**Scope:** User and Repository.

**Condition:** `command -v daily-dev` finds nothing.

**Skip if:** `daily-dev` is installed.

### Steps

1. Explain the CLI to the user, then use `AskUserQuestion` to ask whether to install it, with **Install the CLI** (Recommended) and **Keep the manual update** as options.
2. If the user declines, continue this manual update. Tell the user that the migrations after this one wait until the CLI is installed, so this update runs no migration above Version 10.
3. Otherwise, install uv first if `command -v uv` finds nothing, as [uv's installation guide](https://docs.astral.sh/uv/getting-started/installation/) describes. Then install the CLI from the fetched commit and record the tree it was built from:

   ```bash
   ok=; tmp=$(mktemp -d "${TMPDIR:-/tmp}/daily-dev-cli.XXXXXX") || exit 1
   git -C ~/.daily-dev/repo archive <pin> cli | tar -x -C "$tmp" &&
   uv tool install --reinstall --constraints "$tmp/cli/constraints.txt" "$tmp/cli" &&
   tree=$(git -C ~/.daily-dev/repo rev-parse <pin>:cli) &&
   jq --arg t "$tree" '.cli.buildTree = $t' ~/.daily-dev/config.json > ~/.daily-dev/config.json.dd-tmp &&
   mv ~/.daily-dev/config.json.dd-tmp ~/.daily-dev/config.json && ok=1
   rm -rf "$tmp"
   [ -n "$ok" ]
   ```

4. If the block failed, report its error, leave `claude.configVersion` as it is, and continue this manual update as if the user had declined. Otherwise set `claude.configVersion` to `10`, stop this manual update, and tell the user to run `daily-dev update`, which runs the remaining migrations and the update itself. If `daily-dev` is not found, `uv tool update-shell` puts uv's tool folder on `PATH` for new shells.

## Version 11: Record the Shared Settings Daily-Dev Added

Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `backfill(11, claude_settings.matching)` in [`claude.py`](../cli/src/daily_dev/update/migrations/claude.py), with `backfill` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py) and the settings it looks for in [`claude_settings.py`](../cli/src/daily_dev/ops/claude_settings.py).

**Condition:** `claude.settingsAdded` is missing.

**Effect:** records, in `claude.settingsAdded`, each shared setting that holds the value Daily-Dev writes: `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` set to `"1"`, and the status line Daily-Dev installs. Uninstall then removes only these, and later updates claim the settings they add the same way.

## Version 12: Record the Install's Ref and What It Installed

Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `record_ref(12)` in [`claude.py`](../cli/src/daily_dev/update/migrations/claude.py), with `record_ref` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py), the source tree in [`source_tree.py`](../cli/src/daily_dev/core/source_tree.py), and what counts as installed in [`record.py`](../cli/src/daily_dev/ops/record.py). It applies to User and Repository scope.

**Condition:** the install's `claude` object has `lastUpdateHead`.

**Effect:** renames `claude.lastUpdateHead` to `claude.ref`, the commit the install is at; its release version is derived from that commit and the release tags, never stored. When the clone has that commit, it also records `claude.installed` from the source tree of the commit: the skills (`skills`, without the excluded ones) that the install's skills folder still holds, and the instruction sections (`sections`, each a `file` and a `title`) that the install's instruction files still hold. When the clone lacks the commit, `claude.ref` keeps the recorded value, `claude.installed` stays unset, and the update goes on, treating each installed skill as a collision.

## Version 13: Offer the Python Shims

Daily-Dev now ships optional Python shims: in a uv project, they refuse `pip`, `pipx`, `uv pip`, and running a project script with a bare `python`, and name the uv command to use instead. Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `offer(13, "pythonShims", ...)` in [`claude.py`](../cli/src/daily_dev/update/migrations/claude.py), with `offer` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py). It applies to User and Repository scope.

**Condition:** the install's `claude` object has no `pythonShims` object.

**Skip if:** `claude.pythonShims` already exists (the user enabled or declined it before).

**Effect:** asks whether to enable the shims, recommending **Skip**, and records the answer as `claude.pythonShims`: `{"enabled": true}` or `{"enabled": false}`. The update's refresh then installs and registers the `SessionStart` hook from Step 11 of [`SETUP.md`](SETUP.md), which takes effect in new sessions.

## Version 14: Keep `.daily-dev/` out of Git With Its Own `.gitignore`

Setup no longer adds `.daily-dev/` to the global gitignore, or `/.daily-dev/` to a repository's `.gitignore` or exclude file. Instead each repository's `.daily-dev/.gitignore` lists the paths from [`config/daily-dev.gitignore`](../config/daily-dev.gitignore) that must stay out of git, so durable files such as plans and specs can be shared. Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `folder_ignore(14)` in [`claude.py`](../cli/src/daily_dev/update/migrations/claude.py), with `folder_ignore` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py) and the ignore rules in [`gitignore.py`](../cli/src/daily_dev/ops/gitignore.py). It applies to User and Repository scope.

**Condition:** the global gitignore (`core.excludesfile`, or Git's XDG file) holds a `.daily-dev/` line, or, for a Repository install, the repository's `.gitignore` or exclude file holds a `/.daily-dev/` line.

**Effect:** none on its own. The update's refresh writes or completes a Repository install's `.daily-dev/.gitignore`, and the resolver's `bin sync` does so in every other repository the first time a skill runs there. An old line stays in place: the update tells the user about it, and `daily-dev doctor` reports it and removes exactly that line after the user agrees, since the durable files in `.daily-dev/` then show up in git. That covers the global line and a `/.daily-dev/` line that an earlier Repository install put in the repository's `.gitignore` or exclude file, which hides `.daily-dev/.gitignore` itself.

