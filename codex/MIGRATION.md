# Codex Migrations

Versioned breaking change migrations for the Codex edition of Daily-Dev.

Migrations run in ascending order during the Codex `$update-daily-dev` flow. After all applicable migrations complete, `codex.configVersion` in `~/.daily-dev/config.json` is set to the highest migration version.

## Version 1: Initial Codex Edition

**Condition:** `~/.daily-dev/config.json` has no `codex` object, or has a `codex` object missing `configVersion`.

**Skip if:** `codex.configVersion` already exists.

### Steps

1. Initialize the `codex` object in `~/.daily-dev/config.json` if it does not exist.
2. Set `codex.configVersion` to `1`.
3. Set `codex.excludeSkills` to `[]` if it does not already exist.
4. Preserve all top-level keys (`repoMode`, `oracle`) and any `claude` object untouched.
5. If `codex.lastUpdateHead` already exists, keep it and continue with the next migration.
6. Otherwise, do not set `codex.lastUpdateHead`. The commit the installed Codex skills came from is unknown, and the local repo HEAD is not a safe stand-in: the Claude edition updates the same clone, so HEAD may be newer than the Codex install. Report that the Codex edition needs a fresh setup, point the user to `~/.daily-dev/repo/codex/SETUP.md` (it reinstalls the skills and records the correct `codex.lastUpdateHead`; customized Codex skills are overwritten), and report migration complete.
