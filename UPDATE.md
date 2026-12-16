# Update Daily-Dev (Edition Migration)

The Daily-Dev repo has been split into per-edition trees. Skills now live under `claude/skills/` and `codex/skills/`. The legacy root `skills/` directory has been removed.

If you reached this file via an installed Claude Code `update-daily-dev` skill (named without the `dd-` prefix) that points at `~/.daily-dev/repo/UPDATE.md`, your installed skill is the legacy pre-split version. Migrate it before resuming the normal update flow. (The Codex edition was added after the split, so Codex installs go straight to [`codex/UPDATE.md`](codex/UPDATE.md) and never reach this file.)

The `daily-dev` command-line tool ([`cli/README.md`](cli/README.md)) is the automated path: `daily-dev update` updates every install, and the edition guides, [`claude/UPDATE.md`](claude/UPDATE.md) and [`codex/UPDATE.md`](codex/UPDATE.md), hold the manual path.

## Migration Steps (Claude Code Only)

1. Bring the local repo up to date, so the `claude/` tree exists. Read `repoMode` from `~/.daily-dev/config.json`:

   - Clone or source: `git -C ~/.daily-dev/repo pull origin main`
   - Fork: `git -C ~/.daily-dev/repo pull upstream main`, then `git -C ~/.daily-dev/repo push origin main`

2. Reinstall the path-aware skills from the canonical Claude edition tree. Daily-Dev skills now carry the `dd-` prefix, so each legacy skill is replaced by its prefixed counterpart. The loop keeps a backup of each installed copy, so local customizations are not lost, and skips excluded skills (pre-split configs keep `excludeSkills` at the top level). The loop reads exclusions with `jq`; check `jq --version` first and install it if missing, because without it no skill is treated as excluded:

   ```bash
   exclude=$(jq -r '(.claude.excludeSkills // .excludeSkills // [])[]' ~/.daily-dev/config.json 2>/dev/null)
   backup=~/.daily-dev/backup/$(date +%Y-%m-%d)
   mkdir -p "$backup"
   for skill in update-daily-dev contribute-daily-dev self-improve; do
     echo "$exclude" | grep -qxE "(dd-)?$skill" && continue
     [ -d ~/.claude/skills/$skill ] && cp -R ~/.claude/skills/$skill "$backup/"
     rm -rf ~/.claude/skills/$skill ~/.claude/skills/dd-$skill
     cp -R ~/.daily-dev/repo/claude/skills/dd-$skill ~/.claude/skills/dd-$skill
   done
   ```

   If a backed-up copy contained customizations, tell the user where the backup is, so they can re-apply them.

3. Tell the user the migration is complete and they should re-run `/dd-update-daily-dev` to perform the regular update. The newly-installed skill will read [`claude/UPDATE.md`](claude/UPDATE.md) instead of this file.
