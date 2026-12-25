# Daily-Dev

Daily-Dev is a modular collection of agentic coding skills with sibling editions for Claude Code and Codex. Skills connect into larger pipelines like `/dd-finalize` and `/dd-review-pr`. See [README.md](README.md) for the full overview; each edition's `SKILL-INDEX.md` lists which skills every skill uses.

## Project Structure

```
claude/                   # Claude Code edition (canonical Claude tree)
├── skills/<skill-name>/
│   ├── SKILL.md          # Skill definition (YAML frontmatter + markdown body)
│   ├── scripts/          # Optional supporting scripts
│   ├── references/       # Optional reference documentation
│   └── assets/           # Optional templates or boilerplate
├── hooks/                # Optional hook scripts that setup installs (dd-*.sh)
├── presets/              # Permission rule presets that setup applies (Claude only)
├── docs/                 # Claude-edition docs (incl. reasoning behind the additions)
├── mcp.json              # Optional MCP servers that setup installs for both editions
├── SKILL-INDEX.md        # Skill listing by category, with each skill's dependencies
├── SKILL-CONVENTIONS.md  # Edition skill rules and harness reference
├── ADDITIONS.md          # Rules installed into the user's global instructions
├── SETUP.md, UPDATE.md, MIGRATION.md
└── CLAUDE.md, AGENTS.md  # Edition-specific agent instructions
codex/                    # Codex edition (parallel tree)
assets/                   # Pipeline diagrams used by the README
cli/                      # The daily-dev command-line tool (Python, uv), shared by both editions
config/                   # Settings resolver (dd-config) and schema, shared by both editions
scripts/                  # Repo-maintenance scripts: test-dd-hooks.sh, test-dd-setup-blocks.py, test-dd-config.py, test-dd-pr-watch.py, test-dd-retro.py, check-dd-repo.py
.github/workflows/        # CI running the scripts on pull requests
README.md, CONTRIBUTING.md, SETUP.md, UPDATE.md, MIGRATION.md, SKILL-CONVENTIONS.md  # Root docs; the last four route to the editions
```

Each skill is self-contained. Skills compose other skills to any depth via `/skill-name` invocations. The key distinction is between analysis skills (return structured findings without acting) and workflow skills (compose analysis skills and act on results).

@claude/SKILL-CONVENTIONS.md

## Key Files

- `cli/` — The `daily-dev` command-line tool, the source of truth for install, update, doctor, repair, and uninstall; skills call `daily-dev … --json` when it is installed. `SETUP.md` and `UPDATE.md` keep the manual path. See [`cli/README.md`](cli/README.md).
- `~/.daily-dev/config.json` — User-level configuration. Top-level `repoMode`, `oracle`, `cli.buildTree` (the `cli/` tree the installed tool was built from), and `cli.buildRef` (the commit it was built from) are shared. Per-edition state of a User install lives under `claude.{excludeSkills, autoMode, linkSkills, ref, installed, configVersion, settingsAdded, skillRules, secretProtection, taskContinuation, pythonShims, permissionPresets, mcpServers, pendingMerges, configHome}` (`configHome`: the absolute config folder a `CLAUDE_CONFIG_DIR` or `CODEX_HOME` install used; absent means the default) (`skillRules`: the `Skill(...)` allow rules install added, the only ones it removes); the parallel `codex.*` object is present when the Codex edition is also installed. `daily-dev update` leaves its run state in `~/.daily-dev/update-state.json` and prepares skill merges in `~/.daily-dev/merges/<run>/`.
- `config/` — The settings resolver `dd-config` and its schema `config.schema.json`, shared by both editions. Setup installs them, with `SHA256SUMS`, to `~/.daily-dev/bin/` (the user copy); `dd-config bin sync` there restores the project copy `.daily-dev/bin/` that skills run, and `dd-config bin status` checks both against their checksums. `scripts/test-dd-config.py` tests the resolver.
- Settings layers — `.daily-dev/config.local.json` (local), `.daily-dev.json` at a repository root (team), and the `settings` object of `~/.daily-dev/config.json` (user). Skills read them only through the project copy `.daily-dev/bin/dd-config`; `/dd-config` shows and changes them.
- `~/.daily-dev/repo/` — Local clone or fork of the daily-dev repo (skill source for install/update, and the source `uv tool install` builds the CLI from)
- `~/.claude/skills/` — Installed Claude Code skills
- `~/.daily-dev/hooks/claude/` — Installed hook scripts, registered in `~/.claude/settings.json` when the user enables secret protection, task continuation, or the Python shims
- `~/.daily-dev/projects/<id>.json` — One record per Repository-scope install (setup's "Install Scope"), with the same `claude`/`codex` objects as `~/.daily-dev/config.json` plus `root`, `skillsTracked` (whether the install is committed), and `instructions` (the instructions file it writes). Such an install keeps its skills, hooks, and settings inside the repository (`.claude/` or `.agents/` and `.codex/`), and each edition has one scope per repository

When working inside `claude/`, also see [`claude/CLAUDE.md`](claude/CLAUDE.md) for edition-specific rules.

## Releases

Never merge the release PR, the pull request whose head branch starts with `release-please--` or that carries the `autorelease: pending` label. Releasing is the maintainer's decision and never the last step of shipping a change: a task ends when its own pull request is merged. See the Releases section of [`CONTRIBUTING.md`](CONTRIBUTING.md#releases).
