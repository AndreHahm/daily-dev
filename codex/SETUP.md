# Codex Setup Guide

Walk the user through setting up the Codex edition of Daily-Dev step by step. Ask before changing user-level configuration.

## Automated or Manual

Before tracking any phase, ask the user how to set up. Use `request_user_input` when it is available:

- **Automated** (Recommended): the `daily-dev` command-line tool runs this guide's steps and asks the same questions.
- **Manual**: follow the steps below one by one.

### Automated

Install [uv](https://docs.astral.sh/uv/) first. Then ask how the user relates to Daily-Dev, as [Clone, Fork, or Source](#clone-fork-or-source) describes, with `request_user_input` when it is available: **Consume only (clone)** (Recommended), **Contribute (fork)**, or **Maintain (source)**. Clone the repo to match, so that it has the remotes the mode needs: the clone below for clone or source, or the commands under [Fork](#fork) for a fork. Skip the clone when `~/.daily-dev/repo` already exists. Then install the tool and run it. It takes the mode from the clone's remotes and never asks it: a fork's `origin` and `upstream` record `fork`, and a clone without `upstream` records `clone`; for **Maintain (source)**, run `daily-dev repo mode source` after the install. When `~/.daily-dev/config.json` already records a mode the remotes disagree with, install refuses before it writes anything and names the `daily-dev repo mode` switch that records the mode the remotes have. `uv tool install` ignores `uv.lock`, so `constraints.txt` pins the dependencies:

```bash
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
uv tool install --constraints ~/.daily-dev/repo/cli/constraints.txt ~/.daily-dev/repo/cli
daily-dev install --edition codex
```

If the shell does not find `daily-dev`, run `uv tool update-shell` and open a new shell, or run it as `"$(uv tool dir --bin)/daily-dev"`.

`daily-dev install` asks the questions this guide asks, then installs one or both editions. `--edition codex` installs this guide's edition (`--edition all` installs both, when the user wants Claude Code too); `--scope user|repository` picks the [Install Scope](#install-scope), and `--root` the repository of a Repository install. A new install lands on the latest release and installs every part from that release, whatever the clone has checked out; it refuses when the clone's remote has no release or cannot be reached, and `--to <ref>` installs a commit instead (asking first, a question only the user may answer, when that commit is not on the default branch). A new link-mode install follows the clone and needs no release. It is safe to repeat: a second run asks only the choices the install does not record yet and adds only what is missing, exactly as it was at the install's recorded commit, leaving a part that exists alone, changed or not; when the clone lacks that commit, it refuses and points to `daily-dev update`. A run that stopped partway resumes. `--reconfigure` asks every recorded choice again, with the recorded answers as defaults, and applies or undoes each change, removing only what Daily-Dev recorded as its own; a change it cannot undo that way is refused with what to do instead. It warns about missing prerequisites but does not install them. On the first run it also asks whether to reinstall daily-dev from the clone: **Reinstall it** records which build is installed, so later updates know when the tool changed; **Skip** leaves that unrecorded.

The shell tool has no terminal, so run it as `daily-dev install --edition codex --json`. A question with no answer ends the run with exit 4 and lists every open question under `questions`, each with its `id`, `text`, `options` (one marked `recommended`), `multiple`, `userOnly`, and, for a free-text question, `pattern` and `default`:

- Ask each as a structured question (`request_user_input` when it is available, otherwise in text), labeling the recommended option "(Recommended)".
- A question with `multiple` takes a list. `request_user_input` has no multi-select: list the options as text and take the user's list.
- A question with a `pattern` takes free text that must match it; offer its `default` when it has one.
- Write the answers to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"`, as one JSON object of question `id` to answer, and run `daily-dev install --edition codex --json --answers <file>` again. Follow-up questions appear once the answers they depend on are known, so keep every earlier answer in the file and repeat until the exit code is not 4.
- Questions with `userOnly: true`, such as project trust or the reinstall above, need `--confirm-user-answers`; pass it only when the user gave every such answer in the file.

When install exits 1 or 3, show its `problems` to the user and stop. Otherwise run `daily-dev doctor`: it changes nothing and names the fix for each finding. When it exits 1, offer `daily-dev repair`, which puts back what install writes and asks before anything riskier.

When the user chose **Automated**, run these commands and stop following the manual steps: skip Task Tracking and Steps 1 to 11, except that for each prerequisite `daily-dev install` warns is missing, follow its subsection in [Step 3](#step-3-install-prerequisites). End with [Step 12](#step-12-quick-onboarding), which changes nothing.

### Manual

Follow Task Tracking and the steps below, and run each block as written. [`cli/src/daily_dev/commands/install.py`](../cli/src/daily_dev/commands/install.py) runs the same steps, in a different order (the oracle comes first), and [`cli/src/daily_dev/ops/questions.py`](../cli/src/daily_dev/ops/questions.py) holds each question with its options and recommended answer. Each step links the module that implements it, as the reference for what the step's prose describes without a block. When a block and its module differ, run the block and report the difference instead of improvising.

## Task Tracking

Track these setup phases with `update_plan`:

1. Install Daily-Dev Codex skills
2. Ignore what must stay out of git
3. Install prerequisites
4. Enable structured user input in Default mode
5. Raise concurrent subagent limit
6. Add AGENTS.md additions
7. Secret protection
8. Task continuation
9. Oracle setup
10. MCP servers
11. Python guard
12. Quick onboarding

## Step 1: Install Daily-Dev Codex Skills

### Clone, Fork, or Source

Ask the user their relationship to Daily-Dev:

1. **Consume only** (clone) — read-only, pull updates
2. **Contribute** (fork) — submit improvements back via PRs
3. **Maintain** (source) — push directly to the upstream repo

#### Clone

```bash
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
```

#### Fork

The user forks [AndreHahm/daily-dev](https://github.com/AndreHahm/daily-dev) on GitHub first, then:

```bash
git clone https://github.com/<user>/daily-dev.git ~/.daily-dev/repo
cd ~/.daily-dev/repo && git remote add upstream https://github.com/AndreHahm/daily-dev.git
```

#### Source

```bash
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
```

Same as clone, but the user has push access to origin.

The clone at `~/.daily-dev/repo` is the source every later step copies from, and the remotes decide where updates come from and where fixes go. CLI: [`cli/src/daily_dev/ops/clone.py`](../cli/src/daily_dev/ops/clone.py).

#### The Release to Install

A copy-mode install lands on the latest release, as `daily-dev install` does, never on whatever the clone has checked out, which can be ahead of every release. Run the fetch block of [UPDATE.md](UPDATE.md#step-1-fetch-the-latest-release) Phase 1 Step 1, which lists the releases oldest first; a new install takes the last one, and its commit is `<pin>`. Then run the block of [UPDATE.md](UPDATE.md#step-1-extract-the-release) Phase 3 Step 1, which extracts that commit to `~/.daily-dev/trees/<pin>/`. Every later step reads Daily-Dev's files from there: where a step or block names `~/.daily-dev/repo/codex/` or `~/.daily-dev/repo/config/`, read `~/.daily-dev/trees/<pin>/codex/` or `~/.daily-dev/trees/<pin>/config/`, replacing the path in the block before running it. The clone stays where it is. A link-mode install (see Install Skills) follows the clone instead: it reads from `~/.daily-dev/repo` and needs no release. CLI: [`cli/src/daily_dev/core/source_tree.py`](../cli/src/daily_dev/core/source_tree.py).

### Install Scope

Ask the user where Daily-Dev's skills should load, explaining that the choice holds for this machine and, for Repository, for one repository. Use `request_user_input` when it is available:

- **User** (Recommended): in every repository. Skills go to `~/.agents/skills`, Codex settings to `~/.codex/config.toml`, and hooks to `~/.codex/hooks.json`. With `CODEX_HOME` set, the settings and hooks go to `$CODEX_HOME` instead and the skills stay: `~/.codex` stands for Codex's home throughout this file (see [Install Target](#install-target)).
- **Repository**: in one git repository only. This suits a user who keeps another skill collection at user level and wants Daily-Dev's skills, Codex settings, and hooks to stay inside one repository. Setup runs once per repository.

For **Repository**, ask which repository (default: the one holding the current directory) and set `<root>` to its top level, `git -C <dir> rev-parse --show-toplevel`. If that fails, stop and tell the user that Repository scope needs a git repository, so run `git init` there first: Codex finds project skills from the nearest `.git`, and the settings resolver and the git-based skills need one too.

**One scope per edition.** Codex loads skills of the same name from both scopes and lets neither override the other. A plain `$name` mention that matches two skills is ambiguous, so Codex injects neither, and the skill does not load at all. Before installing, look for an install in the other scope:

- For Repository scope, a user-level install exists when `~/.daily-dev/config.json` has `codex.ref` (or `codex.lastUpdateHead`, which an older Daily-Dev wrote), or when `~/.agents/skills/` holds a folder named like a skill in `~/.daily-dev/repo/codex/skills/`.
- For User scope, a repository install exists for each file in `~/.daily-dev/projects/` that has a `codex` object.

If one exists, say which and why it conflicts, then ask with **Uninstall it first** (Recommended), which follows [Uninstall](#uninstall) for that install and then continues, and **Stop**.

CLI: [`cli/src/daily_dev/ops/scope.py`](../cli/src/daily_dev/ops/scope.py) runs this check, with the recorded installs from [`cli/src/daily_dev/core/target.py`](../cli/src/daily_dev/core/target.py).

### Install Target

The scope decides where every later step writes. Write it once to `~/.daily-dev/target-codex.sh`; every later command loads that file, so the commands run unchanged in either scope. For Repository scope, change the first line to `scope=repository; root="<root>"`, with the repository's absolute path inside the double quotes. Run the block again after Step 6 records `codex.instructions`, and at the start of an update or uninstall for each install it handles:

```bash
scope=user; root=""   # Repository scope: scope=repository; root="/absolute/path/to/repo"
t=~/.daily-dev/target-codex.sh; mkdir -p ~/.daily-dev/projects
c=${CODEX_HOME:-$HOME/.codex}; case "$c" in /*) ;; *) c="$PWD/$c" ;; esac
if [ "$scope" = repository ]; then
  root=$(git -C "$root" rev-parse --show-toplevel) || { echo "not a git repository: $root" >&2; exit 1; }
  cfg=~/.daily-dev/projects/$(printf %s "$root" | tr -c 'A-Za-z0-9' '-').json
  instr=$(jq -r '.codex.instructions // "AGENTS.md"' "$cfg" 2>/dev/null) || instr=AGENTS.md
  case "$instr" in "~/.codex/AGENTS.md") instr="$c/AGENTS.md" ;; "~/"*) instr="$HOME/${instr:2}" ;; /*) ;; *) instr="$root/$instr" ;; esac
  ex=$(git -C "$root" rev-parse --path-format=absolute --git-path info/exclude)
  printf '%s=%q\n' scope repository root "$root" cfg "$cfg" ex "$ex" \
    skills "$root/.agents/skills" toml "$root/.codex/config.toml" h "$root/.codex/hooks.json" \
    hooks "$root/.codex/hooks" hookcmd 'f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks' hooktail '; [ ! -x "$f" ] || exec "$f"' \
    instr "$instr" > "$t"
else
  printf '%s=%q\n' scope user root "" cfg "$HOME/.daily-dev/config.json" ex "" \
    skills "$HOME/.agents/skills" toml "$c/config.toml" h "$c/hooks.json" \
    hooks "$HOME/.daily-dev/hooks/codex" hookcmd "$HOME/.daily-dev/hooks/codex" hooktail "" \
    instr "$c/AGENTS.md" > "$t"
fi
cat "$t"
```

`~/.codex` here and in the later steps stands for Codex's home: the folder `CODEX_HOME` names when it is set and not empty, else `~/.codex`. codex-cli 0.173.0 reads `config.toml`, `hooks.json`, `AGENTS.md`, and the project trust entries from that folder, resolves a relative value from the working directory, and refuses to start when the folder does not exist; it still reads `~/.agents/skills` from the home folder, so the skills stay there (checked with `strace` on 2026-12-20). So run setup, and later start Codex, with the same `CODEX_HOME`. Daily-Dev's own files in `~/.daily-dev/` stay where they are.

The file sets these variables, which the later steps name. A command written inline in prose that uses one starts with `. ~/.daily-dev/target-codex.sh;`:

| Variable | What it holds | User scope | Repository scope |
|---|---|---|---|
| `skills` | Installed skills | `~/.agents/skills` | `<root>/.agents/skills` |
| `toml` | Codex settings: plan tool, structured user input, subagent limit | `~/.codex/config.toml` | `<root>/.codex/config.toml` |
| `h` | Hook registrations | `~/.codex/hooks.json` | `<root>/.codex/hooks.json` |
| `cfg` | Install record | `~/.daily-dev/config.json` | `~/.daily-dev/projects/<id>.json` |
| `hooks` | Hook scripts | `~/.daily-dev/hooks/codex` | `<root>/.codex/hooks` |
| `instr` | Instructions for the additions | `~/.codex/AGENTS.md` (Step 6 may also use the project `AGENTS.md`) | `<root>/AGENTS.md` or `~/.codex/AGENTS.md`, from `codex.instructions` (default `AGENTS.md`) |
| `ex` | The repository's exclude file | none | `.git/info/exclude`, as `git rev-parse --git-path` names it |

A registered hook command is `$hookcmd/<script>$hooktail`. In User scope that is the script's absolute path, `/home/<user>/.daily-dev/hooks/codex/<script>`. In Repository scope it is `f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks/<script>; [ ! -x "$f" ] || exec "$f"`, so the registration in a tracked `hooks.json` works for every teammate, and it exits quietly where the script is missing, as in a teammate's clone or a linked worktree whose scripts are kept out of git. Codex runs a hook command through the user's shell (`$SHELL -lc`, or `/bin/sh` when `SHELL` is unset) in the session's working directory, which may be a subdirectory of the repository, so the command finds the repository root with `git rev-parse --show-toplevel`, as Codex's hook docs recommend. This is checked against the source (openai/codex `codex-rs/hooks/src/engine/command_runner.rs` at `rust-v0.173.0`, checked 2026-12-15), not in a live Codex session. Codex reads a folder's hooks from `hooks.json` or from a `[hooks]` table in that folder's `config.toml`, not both: if `<root>/.codex/config.toml` already has a `[hooks]` table, say so and ask the user to move those hooks into `<root>/.codex/hooks.json` before Steps 7 and 8, or skip those steps. CLI: [`cli/src/daily_dev/ops/scope.py`](../cli/src/daily_dev/ops/scope.py) checks for that table.

`<id>` is the root path with every character other than a letter or digit replaced by `-`. The install record has the same `codex` object as `~/.daily-dev/config.json`, plus `codex.root`, `codex.skillsTracked`, and `codex.instructions`. It shares the file with a `claude` object when the Claude edition is installed in the same repository. The shared values (`repoMode`, `oracle`, `settings`) stay in `~/.daily-dev/config.json`.

CLI: [`cli/src/daily_dev/core/target.py`](../cli/src/daily_dev/core/target.py) resolves the same paths for each edition and scope.

**Repository scope and git.** Daily-Dev is MIT-licensed, so the user may commit it with the repository. Ask whether to commit the installed skills and hook scripts, with **Keep them out of git** (Recommended) and **Commit them with the repository**. Record the answer as `codex.skillsTracked` (`false` or `true`) in `$cfg`. To keep them out, append `/.agents/skills/dd-*/` and `/.codex/hooks/dd-*.sh` to `$ex`, skipping lines already present, with `mkdir -p "$(dirname "$ex")"` first. Excluded files exist only in the checkout that has them: the exclude file is shared by every worktree of the repository, but a linked worktree or a teammate's clone has no copies, so its skills are missing and its hooks do nothing until setup runs there too.

`<root>/.codex/config.toml` and `<root>/.codex/hooks.json` hold the shared settings and are committed like any other project file. A teammate's Codex skips them until that teammate trusts the project and each hook (see "Trust the Project" below). Setup and updates leave every change to a tracked file uncommitted (`.codex/config.toml`, `.codex/hooks.json`, a tracked `AGENTS.md`, the `.gitignore`, and committed skills and scripts), and tell the user to commit them.

CLI: [`cli/src/daily_dev/ops/gitignore.py`](../cli/src/daily_dev/ops/gitignore.py) writes the exclude lines (`exclude_lines`).

### Excluded Skills

Read `$cfg` and check for a `codex.excludeSkills` array. If it exists, those skills should be excluded from installation. On a fresh install there is none yet: show the skill list from [`SKILL-INDEX.md`](SKILL-INDEX.md) and ask which skills to leave out, suggesting `dd-consult-oracle` off macOS. Write the answer to `codex.excludeSkills` in `$cfg` right away (creating the file with `{}` when it is missing), because the install step below reads it from there. Example config:

```json
{
  "codex": {
    "excludeSkills": ["dd-consult-oracle"]
  }
}
```

For clone mode, add `dd-contribute-daily-dev` to `codex.excludeSkills` in `$cfg` since it requires a fork or source access.

CLI: [`cli/src/daily_dev/ops/record.py`](../cli/src/daily_dev/ops/record.py) writes the list first and leaves out `dd-contribute-daily-dev` in clone mode.

### Install Skills

Create `$skills` if it is missing, then copy each folder in `~/.daily-dev/repo/codex/skills/` into `$skills` under its own name: `~/.agents/skills/<name>` in User scope, `<root>/.agents/skills/<name>` in Repository scope. Copying over an earlier copy replaces its files. Skip a name when:

- it is listed in `codex.excludeSkills` in `$cfg` (Excluded Skills above, which adds `dd-contribute-daily-dev` in clone mode), or
- `$skills/<name>` is already a symbolic link. It is the user's own, or an earlier link-mode install, and a copy would write into its target; report it as `kept existing link: <name>`.

For example, with `"excludeSkills": ["dd-consult-oracle"]` in User scope, `~/.agents/skills/` ends up holding a folder for every skill in the clone except `dd-consult-oracle`:

```text
~/.agents/skills/dd-help/SKILL.md
~/.agents/skills/dd-finalize/SKILL.md
...
```

Many skills depend on each other, so installing only a subset can leave gaps in pipelines like `$dd-finalize`.

**Maintainers (fork or source mode):** to work on Daily-Dev itself, link the skills instead of copying them, so edits in `~/.daily-dev/repo` take effect in the next session without an update. Ask the user whether to **Copy** (Recommended) or **Link**. For **Link**, first clear any copies from an earlier install (real folders only; the install step keeps existing links), because `ln` would otherwise create the link inside the existing folder: compare each copied skill with the repo (`diff -rq`), ask about any skill the user customized, and move the copies to the system trash. Then link each skill instead of copying it, with the same skips: `. ~/.daily-dev/target-codex.sh && ln -sfn ~/.daily-dev/repo/codex/skills/<name> "$skills/<name>"`, and set `codex.linkSkills` to `true` in `$cfg` (Initialize Config below). Linked skills cannot carry local customizations apart from the repo's own working tree. In Repository scope, offer **Link** only when the skills stay out of git, since a committed link points into one user's home.

Verify installation by confirming the skill directories exist in `$skills`.

CLI: [`cli/src/daily_dev/ops/skills.py`](../cli/src/daily_dev/ops/skills.py) copies or links the skills, skipping excluded ones and links it did not make.

### Enable the Plan Tool

Daily-Dev workflow skills track their steps with `update_plan`. Since Codex 0.152.0 the tool is off by default, so without this setting the skills lose the task tracking that keeps nested pipelines on course. Enable it in `$toml`, creating the file and its folder if missing. If the setting already exists, either in a `[tools.update_plan]` table or as `update_plan` under `[tools]`, set `enabled = true` there; otherwise append the table at the end of the file. Keep every other setting unchanged:

```toml
[tools.update_plan]
enabled = true
```

The setting takes effect in new sessions. In Repository scope it reaches every teammate, and only once the project is trusted (next section).

CLI: [`cli/src/daily_dev/ops/codex_settings.py`](../cli/src/daily_dev/ops/codex_settings.py) writes the setting and adds it to the install's `settingsAdded` record, which [`cli/src/daily_dev/ops/shared_settings.py`](../cli/src/daily_dev/ops/shared_settings.py) starts, so that uninstall removes only the settings the install added. Only the CLI keeps that record; the manual path does not write it.

### Trust the Project

Repository scope only; skip this in User scope. Codex reads `<root>/.codex/config.toml` and `<root>/.codex/hooks.json` only for a trusted project, and a repository cannot trust itself: the trust lives in the user's `~/.codex/config.toml`. Project skills load without trust. So until the project is trusted, the skills run, but the plan tool, structured user input, the subagent limit, and the hooks do not. Say so plainly. Linked worktrees of the repository share the main checkout's trust.

Ask how to trust it, with **Use Codex's trust prompt** (Recommended), which Codex shows when it starts in an untrusted project, so the user accepts it in the next session in `<root>`, and **Add the entry now**. For **Add the entry now**, add this to `~/.codex/config.toml`, or set `trust_level` in the table if it already exists, keeping every other setting unchanged. It is the only change Repository-scope setup makes under `~/.codex/`, and only with the user's approval:

```toml
[projects."<root>"]
trust_level = "trusted"
```

Each hook from Steps 7 and 8 also needs its own trust in `/hooks`, which those steps cover.

CLI: [`cli/src/daily_dev/ops/codex_settings.py`](../cli/src/daily_dev/ops/codex_settings.py) (`trust`).

### Initialize Config

Create or update `$cfg`, and keep the shared values in `~/.daily-dev/config.json`. `$cfg` is `~/.daily-dev/config.json` in User scope and `~/.daily-dev/projects/<id>.json` in Repository scope (the Install Target block creates `~/.daily-dev/projects/`). Create either file as `{}` when it is missing, and merge the keys below into it, keeping every other key.

Set `repoMode` in `~/.daily-dev/config.json`, and the `codex` values in `$cfg`:

- `repoMode` (top-level) to `"clone"`, `"fork"`, or `"source"` based on the user's choice
- `codex.excludeSkills` to any excluded Codex skill names
- `codex.linkSkills` to `true` if the user chose to link the skills
- `codex.ref` to the commit the install is at: the full hash of `<pin>` from [The Release to Install](#the-release-to-install), or for a link-mode install the clone's HEAD, `git -C ~/.daily-dev/repo rev-parse HEAD`
- `codex.configVersion` to the highest version number in `~/.daily-dev/repo/codex/MIGRATION.md`
- When `CODEX_HOME` is set and not empty, `codex.configHome` to the absolute folder it names (the folder `$toml` is in for User scope); leave it out otherwise. The CLI refuses to update, repair, or uninstall the install while the variable names another folder.
- In Repository scope, also `codex.root` to `<root>` and `codex.skillsTracked` to the answer from Install Target. Step 6 adds `codex.instructions`.

Preserve any existing config values (`repoMode`, `oracle`, `claude` if the Claude edition is also installed).

The record tells updates, `$dd-check-daily-dev`, and uninstall what this install chose and added. CLI: [`cli/src/daily_dev/ops/record.py`](../cli/src/daily_dev/ops/record.py) writes the choices first and `ref` last, so a record without it marks an install that did not finish. Step 6, [Record What Was Installed](#record-what-was-installed), adds `codex.installed`, the skills and instruction sections the install put in place, so that uninstall finds them without the clone.

Example shape:

```json
{
  "repoMode": "clone",
  "codex": {
    "excludeSkills": [],
    "ref": "<the 40-character hash>",
    "configVersion": 5
  }
}
```

A Repository install record, `~/.daily-dev/projects/<id>.json`, holds only the `codex` object (and `claude` when that edition is installed there too):

```json
{
  "codex": {
    "root": "/path/to/repo",
    "skillsTracked": false,
    "instructions": "AGENTS.md",
    "excludeSkills": [],
    "ref": "<the 40-character hash>",
    "configVersion": 5
  }
}
```

### Install the Settings Resolver

Skills read their settings through the resolver `dd-config`, which both editions share. It has two copies. Skills run the project copy in a repository's `.daily-dev/bin/`, so that they keep working in a sandbox that reaches only the repository; each worktree gets its own. Skills never run a project copy that git tracks. The user copy in `~/.daily-dev/bin/` only restores the project copy: a skill that finds no project copy runs `~/.daily-dev/bin/dd-config bin sync`, which checks the user copy against its `SHA256SUMS` and copies it into the repository. This step creates the user copy in `~/.daily-dev/bin/` from the clone's `~/.daily-dev/repo/config/`, which holds `dd-config`, its schema `config.schema.json`, the list of paths that stay out of git `daily-dev.gitignore`, and `SHA256SUMS`. Both scopes use the same user copy. The copy is safe to repeat:

```bash
mkdir -p ~/.daily-dev/bin
cp ~/.daily-dev/repo/config/dd-config ~/.daily-dev/repo/config/config.schema.json \
  ~/.daily-dev/repo/config/daily-dev.gitignore ~/.daily-dev/repo/config/SHA256SUMS ~/.daily-dev/bin/
chmod +x ~/.daily-dev/bin/dd-config
```

The project copy must stay out of git, since anyone who can push could change a tracked one. `bin sync` writes `/bin/` and the other lines of `daily-dev.gitignore` into the repository's `.daily-dev/.gitignore` before it copies the files (Step 2). `~/.daily-dev/bin/dd-config bin status`, run in a repository, checks both copies. CLI: [`cli/src/daily_dev/ops/resolver_install.py`](../cli/src/daily_dev/ops/resolver_install.py) (`user_copy`).

Settings are optional, and with none every skill keeps its built-in behavior. Personal defaults go in the `settings` object of `~/.daily-dev/config.json`, a team's in `.daily-dev.json` at a repository's root, and personal overrides for one repository in `.daily-dev/config.local.json`. The `$dd-config` skill shows, explains, and changes them.

## Step 2: Ignore What Must Stay Out of Git

Skills keep durable files in a repository's `.daily-dev/` folder, such as plans, specs, and improvements, and those are meant to be shared like any other project file. Other paths there must stay out of git: the resolver's project copy, personal files such as handoffs, the retro ledger, and the local settings layer, and temporary folders. `~/.daily-dev/repo/config/daily-dev.gitignore` lists them, one line each, and each repository's `.daily-dev/.gitignore` holds those lines. Never add `.daily-dev/` to the global gitignore, or to a repository's `.gitignore` or exclude file: that would hide the files meant to be shared.

The resolver's `bin sync` writes or completes `.daily-dev/.gitignore` each time it restores the project copy, and skills run it before they read a setting, so a User install needs nothing here: the first skill run in a repository writes the file. In Repository scope, write it now. The block adds each line the file lacks, counts `/bin`, `/bin/`, and `bin` as one line, keeps every line already there, and writes nothing in User scope:

```bash
. ~/.daily-dev/target-codex.sh || exit 1; [ -n "$root" ] || exit 0
d="$root/.daily-dev" t=~/.daily-dev/repo/config/daily-dev.gitignore
if [ -L "$d" ] || [ -L "$d/.gitignore" ]; then
  echo "$d or its .gitignore is a symbolic link; leave it and tell the user"
elif [ ! -e "$d/.gitignore" ]; then
  mkdir -p "$d" && cp "$t" "$d/.gitignore.dd-tmp" && mv "$d/.gitignore.dd-tmp" "$d/.gitignore"
else
  missing=$(awk 'function key(s) { gsub(/^[ \t]+|[ \t]+$/, "", s); gsub(/^\/+|\/+$/, "", s); return s }
    FNR == NR { if ($0 !~ /^[ \t]*(#|$)/) have[key($0)] = 1; next }
    $0 !~ /^[ \t]*(#|$)/ && !(key($0) in have) { print }' "$d/.gitignore" "$t")
  if [ -n "$missing" ]; then
    { cat "$d/.gitignore"; [ -z "$(tail -c 1 "$d/.gitignore")" ] || echo; printf '%s\n' "$missing"; } > "$d/.gitignore.dd-tmp" &&
      mv "$d/.gitignore.dd-tmp" "$d/.gitignore"
  fi
fi
```

The file is the same for a committed and an uncommitted install, so teammates who get it ignore their own personal files too. It is a tracked file once the user commits it: tell the user to commit it with the install. When git already tracks a path the file lists (`git -C "$root" ls-files .daily-dev/handoff .daily-dev/retro-ledger.jsonl .daily-dev/config.local.json` prints one), say so: `daily-dev doctor` and `$dd-check-daily-dev` offers to stop tracking it.

**From an older setup:** a `.daily-dev/` line that an earlier setup added to the global gitignore (`core.excludesfile`, or `$XDG_CONFIG_HOME/git/ignore`, by default `~/.config/git/ignore`), or `/.daily-dev/` in a repository's `.gitignore` or exclude file, still hides the whole folder, `.daily-dev/.gitignore` included, because git never looks inside a folder that a higher-level file ignores. Leave such a line in place here; `daily-dev doctor` reports each one and removes exactly that line only after the user agrees.

CLI: [`cli/src/daily_dev/ops/gitignore.py`](../cli/src/daily_dev/ops/gitignore.py) (`daily_dev_folder`).

### Initialize the Repository's Settings

Repository scope only. After the ignore step above, invoke `$dd-config init` from `<root>`. It installs the project copy of the resolver in `<root>/.daily-dev/bin/`, writes `.daily-dev/config.example.json` with every key, its default, and its description, and checks that git ignores what it must. Step 10 reads settings through that project copy. If the session cannot load the skill yet, because its skills were installed in this session, run `cd "$root" && ~/.daily-dev/bin/dd-config bin sync` instead and tell the user to invoke `$dd-config init` in the next session for the example file.

In User scope, tell the user that `$dd-config init` prepares a repository the same way, and that skills restore the project copy on their own when it is missing.

CLI: [`cli/src/daily_dev/ops/resolver_install.py`](../cli/src/daily_dev/ops/resolver_install.py) (`init`); [`cli/src/daily_dev/commands/init.py`](../cli/src/daily_dev/commands/init.py) runs it as `daily-dev init`.

## Step 3: Install Prerequisites

Skills and setup call these tools; without them, parts of Daily-Dev fail or fall back. CLI: [`cli/src/daily_dev/ops/prereqs.py`](../cli/src/daily_dev/ops/prereqs.py) reports a missing `jq` or `gh`.

### jq (Required)

The install, setup, and update commands read and write the shared `~/.daily-dev/config.json` and the install's record `$cfg` (the same file in User scope, a file in `~/.daily-dev/projects/` in Repository scope) with `jq`. Without it, the setup and update blocks cannot read or write `$cfg`.

Install it from your package manager (for example `brew install jq` or `sudo apt install jq`). Verify: `jq --version`.

### GitHub CLI (Required)

Many skills use `gh` for PR operations, review comments, and repo queries.

Install it from [cli.github.com](https://cli.github.com/), then authenticate:

```bash
gh auth login
```

Verify: `gh auth status` should show the user is logged in.

### Claude Code CLI (Recommended)

The `$dd-peer-review` skill (used during `$dd-finalize`, `$dd-review-code`, and `$dd-refine-plan`) delegates to Claude for an independent review. Without it, those workflows ask whether to continue without the peer review.

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

The native installer is the recommended method and updates itself. `npm install -g @anthropic-ai/claude-code@latest` (Node.js 18+, without `sudo`) also works but needs manual upgrades.

Authenticate Claude Code per its instructions, then verify: `claude --help` should show usage info. `$dd-peer-review` calls Claude in non-interactive print mode through `$dd-claude-print`.

Smoke-test print mode in the current project: `claude -p "hello" < /dev/null` should return a response. If it fails because permissions are required, help the user configure Claude Code for read-only review in this trusted workspace. Do not enable broad write or bypass permissions for peer review — Claude only needs to read the repository and inspect diffs unless a specialized consultation explicitly asks for more.

## Step 4: Enable Structured User Input in Default Mode

Codex's `request_user_input` tool — used by Daily-Dev skills for structured choice gates — is only available in Plan mode by default. Default ("code") mode requires opting into the `default_mode_request_user_input` feature flag.

Without it, Daily-Dev skills that ask a structured question in Default mode either error with `request_user_input is unavailable in Default mode` or silently fall back to free-form chat, losing the option-list UI.

Ask the user whether to enable it. If yes, add `default_mode_request_user_input = true` under `[features]` in `$toml` (create the section if it doesn't exist; preserve existing keys).

The flag is experimental upstream and off by default. Revisit this step if Codex stabilizes, renames, or default-enables it.

CLI: [`cli/src/daily_dev/ops/codex_settings.py`](../cli/src/daily_dev/ops/codex_settings.py).

## Step 5: Raise Concurrent Subagent Limit

Codex caps concurrent subagents at `agents.max_threads`, which defaults to 6. Several Daily-Dev skills fan out into more parallel agents than that, and Codex errors with `AgentLimitReached` when the cap is hit — slow and noisy under the default.

Ask the user whether to raise it. If yes, add the following under `[agents]` in `$toml` (create the section if it doesn't exist; preserve existing keys):

```toml
[agents]
max_threads = 16
```

The Codex hard ceiling is 64. Per OpenAI ([issue #11965](https://github.com/openai/codex/issues/11965)), values significantly above 6 may occasionally trigger 429 rate-limit errors from the API. 16 is a comfortable headroom for Daily-Dev's largest fan-outs; users who hit 429s can dial it down (e.g., to 12 or 10).

This setting cannot be combined with `[features.multi_agent_v2]` — Codex rejects the config at startup if both are present.

CLI: [`cli/src/daily_dev/ops/codex_settings.py`](../cli/src/daily_dev/ops/codex_settings.py).

## Step 6: Add AGENTS.md Additions

Read [`ADDITIONS.md`](ADDITIONS.md) from `~/.daily-dev/repo/codex/` and add the sections to the user's Codex instructions, the file or files `instr` names.

In User scope, ask the user which target to use: user-global (recommended, applies to every project), project-local, or both.

In Repository scope, ask where the additions go, with **The repository's `AGENTS.md`** (Recommended), tracked and shared with the team, and **The global `~/.codex/AGENTS.md`**, which reaches every project on this machine. Codex has no personal, untracked file that adds instructions for one repository: `AGENTS.override.md` replaces a folder's `AGENTS.md` instead of adding to it. Record the choice as `codex.instructions` in `$cfg` (`AGENTS.md` or `~/.codex/AGENTS.md`), then run the Install Target block again so that `instr` names it.

- **User-global setup:** append to `~/.codex/AGENTS.md` (create the file if missing). This is the global instruction file Codex loads regardless of project.
- **Project-local setup:** append to the repository's root `AGENTS.md`. Codex walks from the project root down to the current working directory and merges every `AGENTS.md` it finds along the way.

Codex caps the combined instruction set at `project_doc_max_bytes` (32 KiB by default), so keep the additions focused. `AGENTS.override.md` at any level *replaces* the `AGENTS.md` at that level — do not introduce one as a workaround for merge friction.

Do not overwrite existing user instructions. Merge by section heading.

The additions are the rules that make the agent load and follow Daily-Dev's skills. CLI: [`cli/src/daily_dev/ops/instructions.py`](../cli/src/daily_dev/ops/instructions.py).

### Record What Was Installed

Record in `$cfg` the skills and instruction sections this install put in place, as `codex.installed`, so that [Uninstall](#uninstall) removes exactly those, even without the clone. A skill counts when its entry in `$skills` is Daily-Dev's: a copied folder, or in link mode only a link into the clone's skills, `$clone/codex/skills/`, which the block compares with even when `src` names the release's files; an excluded skill, a folder in link mode, and a link that points elsewhere are the user's own. A section counts when `$instr`, or a file in `codex.instructionsFiles`, holds a `#` heading that is a `##` heading of `ADDITIONS.md`. In User scope, when the additions also went to a repository's `AGENTS.md` (project-local or both), first add that file's absolute path to `codex.instructionsFiles` in `$cfg`, so that uninstall looks there too. Run the block after the skills and the additions are in place, and again at the end of every update:

```bash
. ~/.daily-dev/target-codex.sh || exit 1
src=~/.daily-dev/repo/codex/   # the release's files: ~/.daily-dev/trees/<pin>/codex/ (see The Release to Install)
clone=~/.daily-dev/repo       # links are Daily-Dev's only when they point into the clone's skills
heads() {  # the headings after $2 in file $1, outside fenced code
  awk -v m="$2" '/^[[:space:]]*(```|~~~)/ { f = !f; next } !f && index($0, m) == 1 && substr($0, length(m) + 1, 1) != "#" {
    t = substr($0, length(m) + 1); gsub(/^[[:space:]]+|[[:space:]]+$/, "", t); print t }' "$1" 2>/dev/null
}
link=$(jq -r '.codex.linkSkills // false' "$cfg") || exit 1
origin=$(cd "$clone/codex/skills" && pwd -P) || exit 1
names=$(for d in "$src"skills/*/; do
  n=$(basename "$d"); dest="$skills/$n"
  [ -f "$d/SKILL.md" ] && [[ $n =~ ^dd-[a-z0-9-]+$ ]] || continue
  jq -e --arg n "$n" '.codex.excludeSkills // [] | index($n)' "$cfg" >/dev/null && continue
  if [ -L "$dest" ]; then
    real=$(cd "$dest" 2>/dev/null && pwd -P) || continue
    case "$real/" in "$origin"/*) echo "$n" ;; esac
  elif [ -d "$dest" ] && [ "$link" != true ]; then
    echo "$n"
  fi
done | LC_ALL=C sort | jq -R 'select(length > 0)' | jq -s .)
titles=$(heads "${src}ADDITIONS.md" "## ")
sections=$({ printf '%s\n' "$instr"; jq -r '.codex.instructionsFiles // [] | .[]' "$cfg"; } | awk '!seen[$0]++' | while IFS= read -r f; do
  heads "$f" "# " | awk '!seen[$0]++' | while IFS= read -r t; do
    printf '%s\n' "$titles" | grep -Fxq -- "$t" && jq -n --arg f "$f" --arg t "$t" '{file: $f, title: $t}'
  done
done | jq -s .)
jq --argjson k "$names" --argjson x "$sections" '.codex.installed = {skills: $k, sections: $x}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
jq -c '.codex.installed | {skills: (.skills | length), sections: [.sections[].title]}' "$cfg"
```

CLI: [`cli/src/daily_dev/ops/record.py`](../cli/src/daily_dev/ops/record.py) (`installed`) records the same.

## Step 7: Secret Protection

Optional hooks that keep the agent from printing credentials. They are written to the install target's `$h`: in User scope they cover every project, in Repository scope that repository, for every teammate who trusts them.

- `dd-secret-guard.sh` (`PreToolUse`, shell): blocks full environment dumps, printing secret-looking variables, reading process environments, and HTTP requests with a secret variable in a header.
- `dd-secret-scrub.sh` (`PreToolUse`, shell): rewrites commands likely to print credentials (environment listings, `.env` files, credential stores, `curl`, `wget`) so that known token formats, private keys, and secret-looking `KEY=value` lines in their output become `[REDACTED]`. The command still runs inside Codex's sandbox. Codex accepts a rewritten command only when the hook marks it as allowed, and it does not document whether that also skips an approval prompt the original command would have triggered.

Codex cannot replace MCP tool output from a hook, so MCP results are not scrubbed, and Codex has no static deny list like Claude Code's permission rules; its sandbox modes cover that ground. The scrubber cannot redact secrets it does not recognize.

Ask the user whether to enable the hooks, with **Enable** (Recommended) and **Skip** as options. If the user skips, set `codex.secretProtection` to `{"enabled": false}` in `$cfg` and continue with the next step.

1. Install the hook scripts. Updates overwrite them, so local edits are not kept:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1
   mkdir -p "$hooks"
   cp ~/.daily-dev/repo/codex/hooks/dd-*.sh "$hooks/"
   chmod +x "$hooks"/dd-*.sh
   ```

2. Register the hooks in `$h`, skipping any that are already registered:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1; mkdir -p "$(dirname "$h")"; [ -f "$h" ] || echo '{"hooks": {}}' > "$h"
   jq --arg g "$hookcmd/dd-secret-guard.sh$hooktail" --arg c "$hookcmd/dd-secret-scrub.sh$hooktail" '
     def add(ev; m; cmd): .hooks[ev] = ((.hooks[ev] // []) | if any(.[]; any(.hooks[]?; .command == cmd)) then . else . + [{matcher: m, hooks: [{type: "command", command: cmd, timeout: 10}]}] end);
     add("PreToolUse"; "^Bash$"; $g) | add("PreToolUse"; "^Bash$"; $c)' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. Record the choice in `$cfg`:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1
   jq '.codex.secretProtection = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user that Codex skips new hooks until they are trusted: in the next Codex session, open `/hooks` and trust `dd-secret-guard.sh` and `dd-secret-scrub.sh`. Until then they do nothing. In Repository scope, `/hooks` lists them only once the project is trusted (Step 1, "Trust the Project"), and each teammate trusts them in their own Codex. `$dd-update-daily-dev` keeps them current.

CLI: [`cli/src/daily_dev/ops/hooks.py`](../cli/src/daily_dev/ops/hooks.py) installs and registers the hooks.

## Step 8: Task Continuation

An optional hook that keeps multi-step workflows going after Codex compacts the conversation. `dd-compact-reminder.sh` runs as a `SessionStart` hook with the matcher `compact`, right after a compaction, and adds a reminder to the agent's context: if it was working through a multi-step workflow, restore the remaining steps with `update_plan` from the summary and continue. Codex keeps no plan state a hook can read, so the reminder is the same after every compaction.

Ask the user whether to enable it, with **Enable** (Recommended) and **Skip** as options. If the user skips, set `codex.taskContinuation` to `{"enabled": false}` in `$cfg` and continue with the next step.

1. Install the hook scripts with the commands from Step 7, item 1.
2. Register the hook in `$h`, unless it is already registered:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1; mkdir -p "$(dirname "$h")"; [ -f "$h" ] || echo '{"hooks": {}}' > "$h"
   jq --arg r "$hookcmd/dd-compact-reminder.sh$hooktail" '
     .hooks.SessionStart = ((.hooks.SessionStart // []) | if any(.[]; any(.hooks[]?; .command == $r)) then . else . + [{matcher: "compact", hooks: [{type: "command", command: $r, timeout: 10}]}] end)' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. Record the choice:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1
   jq '.codex.taskContinuation = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user that Codex skips new hooks until they are trusted: in the next Codex session, open `/hooks` and trust `dd-compact-reminder.sh`, in Repository scope once the project is trusted. `$dd-update-daily-dev` keeps it current.

CLI: [`cli/src/daily_dev/ops/hooks.py`](../cli/src/daily_dev/ops/hooks.py).

## Step 9: Oracle Setup

Ask the user whether they want to set up the oracle. Explain that `$dd-consult-oracle` consults ChatGPT when completely stuck on a problem, but everything works without it. If the user declines, skip this step.

It requires:

- **macOS** (cookies are read from Chrome's macOS cookie store and Keychain)
- **Chrome** with an active ChatGPT session
- **Python 3** with the `cryptography` package (`pip3 install cryptography`)
- A `~/.daily-dev/config.json` file with `oracle` settings:

```json
{
  "oracle": {
    "chatgptUrl": "https://chatgpt.com/",
    "chromeProfile": "Default"
  }
}
```

Merge these values into the existing `~/.daily-dev/config.json`. The `oracle` object lives at the top level (shared across editions). See the [dd-consult-oracle skill](skills/dd-consult-oracle/SKILL.md) for details.

CLI: [`cli/src/daily_dev/ops/oracle.py`](../cli/src/daily_dev/ops/oracle.py).

## Step 10: MCP Servers

[`../claude/mcp.json`](../claude/mcp.json) defines optional MCP servers that both editions can install; [`../claude/docs/mcp-servers.md`](../claude/docs/mcp-servers.md) says what each one does and needs. No Daily-Dev skill requires them. Each server has a setting `mcpServers.<name>.enabled` (default `false`), and only one layer counts for it:

- **Repository scope:** the team layer, `<root>/.daily-dev.json`, because the servers go into the tracked `$toml` that every teammate shares. A server whose setting the team layer sets is Daily-Dev's to write (`true`) or remove (`false`), whoever added it; a server the team layer does not mention is left alone. A value from the user layer is ignored here, so a personal default never reaches the team's file. Codex reads a project's `[mcp_servers]` only once the project is trusted (Step 1, "Trust the Project").
- **User scope:** the user layer, the `settings` object of `~/.daily-dev/config.json`. The servers go into `~/.codex/config.toml`, and `codex.mcpServers.managed` in `$cfg` records the ones Daily-Dev added, so a table of the same name that the user added themselves is left alone and reported.

**No secrets in config.** `linear`, `notion`, and `context7` are the services' hosted servers. `linear` and `notion` sign in with OAuth (`codex mcp login <name>`), and Codex keeps the tokens in its own credential store, so the config holds only URLs and commands and is safe to commit. Never write a key, token, or password into `mcp.json`, `config.toml`, or a setting, and never use `codex mcp add --env KEY=VALUE`, which writes the value into the file. A server that needs one names an environment variable instead: `env_vars = ["VAR"]` for a local server, or `bearer_token_env_var` and `env_http_headers` for a hosted one. Codex reads the value from its environment, which also loads `~/.codex/.env` at startup. To tell the user whether such a variable is set, test it by name (`[ -n "${VAR+x}" ]`) and never print its value. (codex-cli 0.173.0: `codex mcp --help` and the config schema at `rust-v0.173.0`, checked 2026-12-15.)

Ask the user which servers to enable, listing each with its purpose and what it needs from `mcp-servers.md`. Write each answer as a setting, `true` for a chosen server and `false` for a previously enabled one the user dropped. In Repository scope run the project copy from `<root>` with `--layer team`, after the same check as the block below, which stops when git tracks a resolver in `.daily-dev`; in User scope run `~/.daily-dev/bin/dd-config` from `~` with `--layer user`:

```bash
! git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)' && .daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer team     # Repository scope, from <root>
~/.daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer user   # User scope, from ~
```

Then print the `[mcp_servers]` tables of the enabled servers and the names to remove. The block reads the settings through the resolver, so the result follows the layers rather than this conversation. In Repository scope it refuses a resolver git tracks in `.daily-dev` (a file under `.daily-dev/bin`, or a committed link or submodule, in any letter case) and restores a missing one; in User scope it reads with the user copy, since there is no repository whose project copy could answer. It translates `mcp.json` to Codex's form: `url` for a hosted server, `command` and `args` for a local one, Serena's `claude-code` context as `codex`, and the names of `env` entries as `env_vars`:

```bash
. ~/.daily-dev/target-codex.sh || exit 1
src=~/.daily-dev/repo/claude/mcp.json
if [ "$scope" = repository ]; then
  cd "$root" || exit 1
  ! git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)' || { echo "git tracks a resolver in .daily-dev; MCP servers left unchanged" >&2; exit 1; }
  [ -x .daily-dev/bin/dd-config ] || ~/.daily-dev/bin/dd-config bin sync >/dev/null
  dc=.daily-dev/bin/dd-config layer=team
else
  cd ~ && dc=~/.daily-dev/bin/dd-config layer=user
fi
got=$("$dc" get $(jq -r '.mcpServers | keys[] | "mcpServers.\(.).enabled"' "$src")) || { echo "dd-config get failed; MCP servers left unchanged" >&2; exit 1; }
pick() { printf %s "$got" | jq -c --arg l "$layer" --argjson v "$1" '[.settings | to_entries[] | select(.value.source == $l and .value.value == $v) | .key | split(".")[1]]'; }
on=$(pick true); off=$(pick false)
[ "$scope" = repository ] || off=$(jq -c --argjson on "$on" '[(.codex.mcpServers.managed // [])[] | select(. as $k | $on | index($k) | not)]' "$cfg")
echo "write: $on; remove: $off; installed by Daily-Dev before: $(jq -c '.codex.mcpServers.managed // []' "$cfg")"
jq -r --argjson on "$on" '.mcpServers | to_entries[] | select(.key as $k | $on | index($k)) | .value as $v | "[mcp_servers.\(.key | @json)]",
  (if $v.url then "url = \($v.url | @json)" else "command = \($v.command | @json)", "args = \($v.args | map(if . == "claude-code" then "codex" else . end) | @json)" end),
  (if $v["env"] then "env_vars = \($v["env"] | keys | @json)" else empty end), ""' "$src"
```

Edit `$toml`, creating it and its folder if missing and keeping every other setting unchanged: write each printed table, replacing a table of the same name, and remove the tables of the names under `remove`. In User scope, leave a table of the same name that Daily-Dev did not install before alone instead of replacing it, and say so. Check each written server with `codex mcp get <name>`, which fails when its table does not parse, and fix the table before going on. Then, in User scope, record the servers that `codex mcp get` shows as Daily-Dev's, so that updates and uninstall touch only those: the ones written now, plus any installed before that are still in `$toml` because their removal failed. The block refuses to run until `names` holds them:

```bash
. ~/.daily-dev/target-codex.sh || exit 1
names=''   # the servers this step wrote to $toml, as a JSON array, for example '["linear","serena"]'; '[]' when none
[ -n "$names" ] || { echo "set names to the servers written to $toml first" >&2; exit 1; }
jq --argjson n "$names" '.codex.mcpServers = {managed: $n}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
```

Tell the user:

- **Sign-in:** `linear` and `notion` need an OAuth sign-in per user, with `codex mcp login <name>`. Each teammate signs in for themselves; nothing is shared through the repository.
- **Trust:** in Repository scope, the servers start only once the project is trusted.
- **Commit:** in Repository scope, `.daily-dev.json` and `.codex/config.toml` are tracked files left uncommitted; the user commits them.
- **Changes later:** change a setting, then run `$dd-update-daily-dev`, which runs this step again. `$dd-config` changes the team layer from inside the repository; it works only inside a repository, so in User scope run `~/.daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer user` from `~` instead.

CLI: [`cli/src/daily_dev/ops/mcp.py`](../cli/src/daily_dev/ops/mcp.py) (`table` translates `mcp.json`).

## Step 11: Python Guard

An optional hook that keeps the agent on uv in uv projects. `dd-python-guard.sh` runs as a `PreToolUse` hook on shell commands. When uv is installed, it asks `dd-python-policy.sh` about each command of the shell command that starts with `pip`, `pip3`, `pipx`, `python`, `python3`, a versioned name such as `python3.13` or `pip3.13`, or `uv`, from the folder that command runs in, and blocks the shell command when the policy refuses one. A uv project is the nearest folder at or above the command's working folder, not past the git top level, that holds `uv.lock` or `pyproject.toml`, unless that folder belongs to Poetry, PDM, or Pipenv (`poetry.lock`, `pdm.lock`, `Pipfile.lock`, or a `[tool.poetry]` or `[tool.pdm]` table). Outside a uv project, every command runs unchanged.

- Refused, with the uv command to use instead: `pip` and `pip3`, `pipx`, `uv pip` (except for a tool that names its own environment with `--project`, `--directory`, `--target`, `--prefix`, or `--python`), `python -m pip`, and `python <script>` for a script inside the project. A script with inline script metadata gets `uv run --script` as the suggestion.
- Run unchanged: `python -c`, `python -m <module>`, a program on stdin (`python`, `python -`, or interpreter options alone such as `--version`), a script outside the project, and a script under the project's `.daily-dev/`, `.claude/`, `.agents/`, or `.codex/`, so Daily-Dev's settings resolver and skill scripts keep working. Every other `uv` command runs unchanged.

Codex hooks cannot change the session's environment, so the guard reads the command text instead of putting shims on `PATH`. It splits the text the way the shell quotes it, drops redirections, follows a literal `cd`, and expands a leading `~`. It sees only the commands the agent writes, never a `pip` call inside a script or a `Makefile` that a command runs, and a call by path, such as `.venv/bin/python`, passes. It allows a command it cannot read reliably: after a `cd` to a variable, a `python` command with `$` or a backtick in an argument, or a command longer than 16384 characters.

Ask the user whether to enable it, with **Skip** (Recommended) and **Enable** as options. If the user skips, set `codex.pythonShims` to `{"enabled": false}` in `$cfg` and continue with the next step.

1. Install the hook scripts with the commands from Step 7, item 1.
2. Register the hook in `$h`, unless it is already registered:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1; mkdir -p "$(dirname "$h")"; [ -f "$h" ] || echo '{"hooks": {}}' > "$h"
   jq --arg p "$hookcmd/dd-python-guard.sh$hooktail" '
     .hooks.PreToolUse = ((.hooks.PreToolUse // []) | if any(.[]; any(.hooks[]?; .command == $p)) then . else . + [{matcher: "^Bash$", hooks: [{type: "command", command: $p, timeout: 10}]}] end)' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. Record the choice:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1
   jq '.codex.pythonShims = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user that Codex skips new hooks until they are trusted: in the next Codex session, open `/hooks` and trust `dd-python-guard.sh`, in Repository scope once the project is trusted. `$dd-update-daily-dev` keeps it current.

CLI: [`cli/src/daily_dev/ops/hooks.py`](../cli/src/daily_dev/ops/hooks.py).

## Step 12: Quick Onboarding

Present the user with a summary of how to get started:

1. **The main workflow:** Run `$dd-planning` to draft and refine a plan, implement changes, then run `$dd-finalize` to test, review, commit, and create a PR. `$dd-planning` can also chain into implementation automatically.
2. **All available skills:** See [`SKILL-INDEX.md`](SKILL-INDEX.md) for the full Codex skill list with descriptions. The [root README](../README.md#all-skills) links both editions' indexes.
3. **The planning pipeline:** For larger projects, `$dd-planning` routes to a spec + shell decomposition. See [The Planning Pipeline](../README.md#the-planning-pipeline).
4. **Peer review:** Codex uses Claude as the independent reviewer through `$dd-peer-review`.
5. **Self-improvement:** Run `$dd-self-improve` before context runs out to capture lessons for future sessions.
6. **Track improvements:** When noticing something out of scope, run `$dd-note-improvement` so it doesn't get lost.
7. **Artifacts:** Plans, specs, shells, audit reports, and improvements live under `.daily-dev/`.
8. **Updating:** Run `$dd-update-daily-dev` to update installed Codex skills from the local repo with conflict detection and changelog.
9. **Browser and UI testing:** For web app testing, enable the `browser-use@openai-bundled` plugin. For desktop UI testing, enable the `computer-use@openai-bundled` plugin. Both are bundled in Codex's `openai-bundled` marketplace. See [Browser and UI Testing](../README.md#browser-and-ui-testing) for details.

## Uninstall

Remove the Codex edition of Daily-Dev when the user asks for it. This is not part of setup's plan.

`daily-dev uninstall` does this when the tool is installed. It removes only what Daily-Dev added, moves it to the trash, and confirms the full removal list first. With several installs it asks which one, or `--edition`, `--scope`, and `--root` name it; `--all` removes every recorded install after one confirmation of the full list. It reads the skills and instruction sections from the install record's `installed` object, so it works without the clone; only a record without that object needs the clone. It refuses, removing nothing, when a recorded skill name is not a Daily-Dev one or a recorded section names a file that is not one of the record's instruction files. It keeps a skill the user customized and the shared settings unless the user agrees; without the clone or a source tree of the recorded commit, it cannot compare a copied skill, so it asks about each and keeps it by default. `--self` also runs `uv tool uninstall daily-dev`. Without a terminal it stops for answers as `daily-dev install` does (see [Automated](#automated)). CLI: [`cli/src/daily_dev/commands/uninstall.py`](../cli/src/daily_dev/commands/uninstall.py) runs the steps below; each step's `remove` lives in the module of the matching setup step ([`skills.py`](../cli/src/daily_dev/ops/skills.py), [`hooks.py`](../cli/src/daily_dev/ops/hooks.py), [`instructions.py`](../cli/src/daily_dev/ops/instructions.py), [`codex_settings.py`](../cli/src/daily_dev/ops/codex_settings.py), [`mcp.py`](../cli/src/daily_dev/ops/mcp.py), [`record.py`](../cli/src/daily_dev/ops/record.py), [`gitignore.py`](../cli/src/daily_dev/ops/gitignore.py), and [`self_install.py`](../cli/src/daily_dev/ops/self_install.py) for `--self`).

To uninstall manually, confirm the plan with the user before removing anything, and prefer the system trash (`gio trash` on Linux, `trash` on macOS where installed) over `rm -rf` so mistakes can be undone. Never touch the `.daily-dev/` folders inside the user's projects; they hold the user's plans and notes.

Uninstall removes one install at a time. The User install is recorded in `~/.daily-dev/config.json`, and each Repository install in a file in `~/.daily-dev/projects/` that has a `codex` object. Ask which to remove when there are several, and run the [Install Target](#install-target) block for it. Removals from tracked files (`.codex/config.toml`, `.codex/hooks.json`, a tracked `AGENTS.md`, committed skills and scripts) show up as changes in the repository: leave them uncommitted and tell the user to commit them.

1. **Skills:** for each name in `codex.installed.skills` of the record (each must match `dd-[a-z0-9-]+`; stop on any other), or for a record without it each name in `~/.daily-dev/repo/codex/skills/`, remove `"$skills/<name>"` (a folder, or a link that points into `~/.daily-dev/repo/codex/skills/`; leave a link that points elsewhere, since it is the user's own). Before removing a copied folder, compare it with `diff -rq` against `~/.daily-dev/trees/<ref>/codex/skills/<name>`, the skill in a `git archive` of the recorded `ref` (when that folder is missing and `~/.daily-dev/repo` has the commit, extract the skill into a new temporary folder with `t=$(mktemp -d "${TMPDIR:-/tmp}/daily-dev-skill.XXXXXX") && git -C ~/.daily-dev/repo archive <ref> codex/skills/<name> | tar -x -C "$t"` and compare with `$t/codex/skills/<name>`, never writing into `~/.daily-dev/trees/`; the repository's checkout may be at another commit), and ask about any skill the user customized. A link-mode install, or a record without a `ref`, compares with `~/.daily-dev/repo/codex/skills/<name>`. With nothing to compare with, ask once whether to keep every copied skill (recommended), move them all to the trash, or ask about each.
2. **Hooks:** remove every hook registration in `$h` that starts with `$hookcmd/`, dropping groups and events that end up empty, then remove the Daily-Dev scripts in `$hooks` (`dd-*.sh`) and the folder if it is empty:

   ```bash
   . ~/.daily-dev/target-codex.sh || exit 1
   jq --arg p "$hookcmd/" 'if .hooks then .hooks |= (map_values(map(.hooks |= map(select((.command // "") | startswith($p) | not))) | map(select(.hooks | length > 0))) | with_entries(select(.value | length > 0))) else . end' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. **Instructions:** remove the sections that `codex.installed.sections` of the record names (each `file` must be `$instr` or one of `codex.instructionsFiles`, and each `codex.instructionsFiles` entry that exists must sit at a git repository's top level, as `git -C "$(dirname <file>)" rev-parse --show-toplevel` shows; stop on any other, and skip an entry whose file is gone), or for a record without it the sections of `$instr`, the file or files the user chose in Step 6, that match `~/.daily-dev/repo/codex/ADDITIONS.md`, after showing them to the user.
4. **Codex settings:** ask before removing the settings from Steps 1, 4, and 5 in `$toml` (`tools.update_plan.enabled` or `tools.update_plan`, `features.default_mode_request_user_input`, `agents.max_threads`); other workflows may rely on them. On remove, remove each only while it holds the value setup writes (`true`, and `16` for `agents.max_threads`), since a changed one is the user's. Leave `hooks.state` entries alone; Codex ignores entries for hooks that no longer exist. For a Repository install, also leave the project's `trust_level` in `~/.codex/config.toml`, which the user may want for other reasons, unless the user asks to remove it.
5. **MCP servers:** in User scope, remove the `[mcp_servers.<name>]` tables in `$toml` for the servers Daily-Dev recorded in `codex.mcpServers.managed`, and only those, leaving the settings in `~/.daily-dev/config.json` for the user. In Repository scope, leave the `[mcp_servers]` tables and `.daily-dev.json` alone: the team's settings decide its servers, and teammates still use them. Say so, and that the team removes a server by setting it to `false` and running the update. OAuth tokens stay in Codex's credential store until the user runs `codex mcp logout <name>`.
6. **Install record:** for a Repository install, remove the `codex` object from `$cfg`, and the file once it holds nothing else, then remove `/.agents/skills/dd-*/` and `/.codex/hooks/dd-*.sh` from `$ex`, unless another install record in `~/.daily-dev/projects/` belongs to a worktree of the same repository (the exclude file is shared). Keep any line for a personal file, and any `/.daily-dev/` line an older setup added, because those files stay behind and can hold personal data. For the User install, remove the `codex` object from `~/.daily-dev/config.json`. When the user kept the Codex settings in step 4, keep their claim instead of removing the whole object: keep in it only `settingsAdded`, listing those of `tools.update_plan.enabled` (or `tools.update_plan`), `features.default_mode_request_user_input`, and `agents.max_threads` that stay with Daily-Dev's value, and in Repository scope `root`, so the Repository record file stays; the Codex edition records no `skillRules`. A later uninstall finds that claim and asks about those settings again. When none of them is left, remove the object as above.
7. **Daily-Dev home:** keep `~/.daily-dev` while another install remains: a `claude` or `codex` object in `~/.daily-dev/config.json`, or any file in `~/.daily-dev/projects/`. An object that holds only a claim from step 6, and a file that holds nothing else, is no install. Both editions share `~/.daily-dev/bin`, the clone, and the `settings` object. When no install remains, ask whether to remove `~/.daily-dev` entirely (the local repo, config, and backups); when a claim remains, say that removing it drops the claim, so no later run can remove those settings.
8. Tell the user what was removed, and that each repository's `.daily-dev/.gitignore` was left in place because project folders may still exist. When the global gitignore still holds a `.daily-dev/` line from an older setup, say that it was left in place too and that `daily-dev doctor` offers to remove it.
9. Remove `~/.daily-dev/target-codex.sh`.
