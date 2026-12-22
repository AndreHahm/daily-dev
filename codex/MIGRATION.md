# Codex Migrations

Versioned breaking change migrations for the Codex edition of Daily-Dev.

Migrations run in ascending order during an update (`daily-dev update`, or the Codex `$dd-update-daily-dev` flow), for each install target whose `codex.configVersion` is below the migration's version number. After all applicable migrations complete, that target's `codex.configVersion` is set to the highest migration version.

Each install target (see [SETUP.md](SETUP.md) Step 1, "Install Scope") keeps its own `codex.configVersion`: the User install in `~/.daily-dev/config.json`, a Repository install in its file in `~/.daily-dev/projects/`. A migration applies to User scope only unless it says otherwise, since Versions 1 to 5 edit user-level files and predate Repository scope; a Repository install starts at the current version. A new migration names the scopes it applies to and, for Repository scope, uses the files from SETUP.md's "Install Target" table.

The daily-dev CLI runs every migration as code. Versions 1 to 6 keep runnable **Steps** for installs that update without it, where `<pin>` is the release that UPDATE.md's Phase 1 Step 1 picks; from Version 7 on, an entry states its condition and effect, links the module that implements it, and only the CLI runs it, as part of `daily-dev update` (see [`cli/README.md`](../cli/README.md)).

## Version 1: Initial Codex Edition

**Condition:** `~/.daily-dev/config.json` has no `codex` object, or has a `codex` object missing `configVersion`.

**Skip if:** `codex.configVersion` already exists.

### Steps

1. Initialize the `codex` object in `~/.daily-dev/config.json` if it does not exist.
2. Set `codex.configVersion` to `1`.
3. Set `codex.excludeSkills` to `[]` if it does not already exist.
4. Preserve all top-level keys (`repoMode`, `oracle`) and any `claude` object untouched.
5. If `codex.ref` or `codex.lastUpdateHead` already exists, keep it and continue with the next migration.
6. Otherwise, do not set `codex.ref`. The commit the installed Codex skills came from is unknown, and the local repo HEAD is not a safe stand-in: the Claude edition updates the same clone, so HEAD may be newer than the Codex install. Report that the Codex edition needs a fresh setup, point the user to `~/.daily-dev/repo/codex/SETUP.md` (it reinstalls the skills and records the correct `codex.ref`; customized Codex skills are overwritten), and report migration complete.

## Version 2: Prefix Daily-Dev Skills with `dd-`

Every Daily-Dev skill now carries the `dd-` prefix (for example `$finalize` is now `$dd-finalize`). The update flow detects the folder renames and moves installed skills to the new names. This migration renames the config entries that still use the old names.

**Condition:** `codex.excludeSkills` in `~/.daily-dev/config.json` contains an old skill name `<name>` for which `dd-<name>` exists in the fetched remote's `codex/skills/`.

**Skip if:** No such entry exists.

### Steps

1. List the new skill names from the fetched remote: `git -C ~/.daily-dev/repo ls-tree --name-only <pin> codex/skills/`. Each `dd-<name>` maps the old name `<name>` to the new one.
2. In `~/.daily-dev/config.json`, replace each mapped old name in `codex.excludeSkills` with its `dd-` name. Keep every other key unchanged, then write the file back.
3. Tell the user that their own instructions, memory, or custom workflows that invoke Daily-Dev skills by their old names (such as `$finalize`) need updating to the `dd-` names.

## Version 3: Offer Secret Protection

Daily-Dev now ships optional hooks that keep the agent from printing credentials.

**Condition:** `~/.daily-dev/config.json` has no `codex.secretProtection` object.

**Skip if:** `codex.secretProtection` already exists (the user enabled or declined it before).

### Steps

1. Read the Secret Protection step from the fetched remote (`git -C ~/.daily-dev/repo show <pin>:codex/SETUP.md`, Step 7). Explain the feature and its limits to the user, and ask whether to enable the hooks.
2. Record the answer in `~/.daily-dev/config.json` as `codex.secretProtection`, without running the step's commands: `{"enabled": true}` or `{"enabled": false}`.
3. Phase 3 Step 5 (Refresh Hooks) of the update then installs and registers the hooks. Tell the user to trust both hooks in `/hooks` in the next Codex session; Codex skips them until then.

## Version 4: Enable the Plan Tool

Daily-Dev workflow skills track their steps with `update_plan`. Since Codex 0.152.0 the tool is off by default, so the skills lose the task tracking that keeps nested pipelines on course.

**Condition:** `~/.codex/config.toml` does not set `tools.update_plan.enabled` to `true`.

**Skip if:** the plan tool is already enabled.

### Steps

1. In `~/.codex/config.toml`, set the plan tool's `enabled` to `true` where it is already defined (a `[tools.update_plan]` table, or `update_plan` under `[tools]`); if it is not defined, append a `[tools.update_plan]` table with `enabled = true` at the end of the file. Keep every other setting unchanged.
2. Tell the user the setting takes effect in new sessions.

## Version 5: Offer Task Continuation

Daily-Dev now ships an optional hook that reminds Codex to restore its plan after the conversation is compacted.

**Condition:** `~/.daily-dev/config.json` has no `codex.taskContinuation` object.

**Skip if:** `codex.taskContinuation` already exists (the user enabled or declined it before).

### Steps

1. Read the Task Continuation step from the fetched remote (`git -C ~/.daily-dev/repo show <pin>:codex/SETUP.md`, Step 8). Explain the hook to the user and ask whether to enable it.
2. Record the answer in `~/.daily-dev/config.json` as `codex.taskContinuation`, without running the step's commands: `{"enabled": true}` or `{"enabled": false}`.
3. Phase 3 Step 5 (Refresh Hooks) of the update then installs and registers the hook. Tell the user to trust it in `/hooks` in the next Codex session; Codex skips it until then.

## Version 6: Move to the daily-dev CLI

Daily-Dev now ships a command-line tool, `daily-dev`, that updates every install from one pinned commit and runs the migrations as code. It needs [uv](https://docs.astral.sh/uv/). This is the last migration with runnable steps: the ones after it need the CLI.

**Scope:** User and Repository.

**Condition:** `command -v daily-dev` finds nothing.

**Skip if:** `daily-dev` is installed.

### Steps

1. Explain the CLI to the user, then use `request_user_input` to ask whether to install it, with **Install the CLI** (Recommended) and **Keep the manual update** as options.
2. If the user declines, continue this manual update. Tell the user that the migrations after this one wait until the CLI is installed, so this update runs no migration above Version 6.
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

4. If the block failed, report its error, leave `codex.configVersion` as it is, and continue this manual update as if the user had declined. Otherwise set `codex.configVersion` to `6`, stop this manual update, and tell the user to run `daily-dev update`, which runs the remaining migrations and the update itself. If `daily-dev` is not found, `uv tool update-shell` puts uv's tool folder on `PATH` for new shells.

## Version 7: Record the Shared Settings Daily-Dev Added

Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `backfill(7, codex_settings.matching)` in [`codex.py`](../cli/src/daily_dev/update/migrations/codex.py), with `backfill` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py) and the settings it looks for in [`codex_settings.py`](../cli/src/daily_dev/ops/codex_settings.py).

**Condition:** `codex.settingsAdded` is missing.

**Effect:** records, in `codex.settingsAdded`, each setting in `~/.codex/config.toml` that holds the value Daily-Dev writes: the plan tool (`tools.update_plan`), `features.default_mode_request_user_input`, and `agents.max_threads` at `16`. Uninstall then removes only these, and later updates claim the settings they add the same way.

## Version 8: Record the Install's Ref and What It Installed

Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `record_ref(8)` in [`codex.py`](../cli/src/daily_dev/update/migrations/codex.py), with `record_ref` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py), the source tree in [`source_tree.py`](../cli/src/daily_dev/core/source_tree.py), and what counts as installed in [`record.py`](../cli/src/daily_dev/ops/record.py). It applies to User and Repository scope.

**Condition:** the install's `codex` object has `lastUpdateHead`.

**Effect:** renames `codex.lastUpdateHead` to `codex.ref`, the commit the install is at; its release version is derived from that commit and the release tags, never stored. When the clone has that commit, it also records `codex.installed` from the source tree of the commit: the skills (`skills`, without the excluded ones) that the install's skills folder still holds, and the instruction sections (`sections`, each a `file` and a `title`) that the install's instruction files still hold. When the clone lacks the commit, `codex.ref` keeps the recorded value, `codex.installed` stays unset, and the update goes on, treating each installed skill as a collision.

## Version 9: Offer the Python Guard

Daily-Dev now ships an optional Python guard: in a uv project, it refuses `pip`, `pipx`, `uv pip`, and running a project script with a bare `python`, and names the uv command to use instead. Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `offer(9, "pythonShims", ...)` in [`codex.py`](../cli/src/daily_dev/update/migrations/codex.py), with `offer` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py). It applies to User and Repository scope.

**Condition:** the install's `codex` object has no `pythonShims` object.

**Skip if:** `codex.pythonShims` already exists (the user enabled or declined it before).

**Effect:** asks whether to enable the guard, recommending **Skip**, and records the answer as `codex.pythonShims`: `{"enabled": true}` or `{"enabled": false}`. The update's refresh then installs and registers the `PreToolUse` hook from Step 11 of [`SETUP.md`](SETUP.md). Tell the user to trust it in `/hooks` in the next Codex session; Codex skips it until then.

## Version 10: Keep `.daily-dev/` out of Git With Its Own `.gitignore`

Setup no longer adds `.daily-dev/` to the global gitignore, or `/.daily-dev/` to a repository's `.gitignore` or exclude file. Instead each repository's `.daily-dev/.gitignore` lists the paths from [`config/daily-dev.gitignore`](../config/daily-dev.gitignore) that must stay out of git, so durable files such as plans and specs can be shared. Needs the daily-dev CLI, which runs it as part of `daily-dev update`. Implemented by `folder_ignore(10)` in [`codex.py`](../cli/src/daily_dev/update/migrations/codex.py), with `folder_ignore` in [`base.py`](../cli/src/daily_dev/update/migrations/base.py) and the ignore rules in [`gitignore.py`](../cli/src/daily_dev/ops/gitignore.py). It applies to User and Repository scope.

**Condition:** the global gitignore (`core.excludesfile`, or Git's XDG file) holds a `.daily-dev/` line, or, for a Repository install, the repository's `.gitignore` or exclude file holds a `/.daily-dev/` line.

**Effect:** none on its own. The update's refresh writes or completes a Repository install's `.daily-dev/.gitignore`, and the resolver's `bin sync` does so in every other repository the first time a skill runs there. An old line stays in place: the update tells the user about it, and `daily-dev doctor` reports it and removes exactly that line after the user agrees, since the durable files in `.daily-dev/` then show up in git. That covers the global line and a `/.daily-dev/` line that an earlier Repository install put in the repository's `.gitignore` or exclude file, which hides `.daily-dev/.gitignore` itself.

