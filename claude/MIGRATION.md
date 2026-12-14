# Migrations

Versioned breaking change migrations for the Claude Code edition of Daily-Dev. Each migration runs once during `/update-daily-dev` when the user's `claude.configVersion` in `~/.daily-dev/config.json` is below the migration's version number.

Migrations are executed in ascending order. After all applicable migrations complete, `claude.configVersion` is set to the highest migration version.

## Version 1: Migrate from `npx skills`

**Condition:** `~/.claude/skills/finalize` is a symlink pointing into `~/.agents/skills/`.

**Skip if:** The condition is not met (user never used `npx skills`).

### Steps

1. Ask the user: consume only (clone), contribute (fork), or maintain (source)?
2. Clone the repo to `~/.daily-dev/repo/` (see SETUP.md Step 1 for the exact commands per mode)
3. For each Daily-Dev skill (where `~/.claude/skills/<name>` is a symlink into `~/.agents/skills/` and has a matching directory in `~/.daily-dev/repo/claude/skills/`):
   - Read the installed file at `~/.claude/skills/<name>/SKILL.md` (resolve symlink first)
   - Read the upstream version at `~/.daily-dev/repo/claude/skills/<name>/SKILL.md`
   - Note whether the user has customized this skill (contents differ)
4. Remove old installations: `npx skills remove -g -y <name>` for each Daily-Dev skill
5. Copy skills from the repo. For customized skills, copy the user's version instead
6. Initialize `~/.daily-dev/config.json` with `repoMode`, `excludeSkills: []`, and `lastUpdateHead` set to `git -C ~/.daily-dev/repo rev-parse HEAD`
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

Version 2 removed `Skill(...)` allow entries for every user. Outside auto mode, Claude Code then asks for permission the first time each skill is invoked, which interrupts nested pipelines such as `/finalize`.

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
