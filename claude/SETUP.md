# Setup Guide

Walk the user through setting up Daily-Dev step by step. Use `AskUserQuestion` to confirm each step before proceeding.

## Automated or Manual

Before creating any task, use `AskUserQuestion` to ask how to set up:

- **Automated** (Recommended): the `daily-dev` command-line tool runs this guide's steps and asks the same questions.
- **Manual**: follow the steps below one by one.

### Automated

Install [uv](https://docs.astral.sh/uv/) first. Then ask how the user relates to Daily-Dev, as [Clone, Fork, or Source](#clone-fork-or-source) describes, with `AskUserQuestion`: **Consume only (clone)** (Recommended), **Contribute (fork)**, or **Maintain (source)**. Clone the repo to match, so that it has the remotes the mode needs: the clone below for clone or source, or the commands under [Fork](#fork) for a fork. Skip the clone when `~/.daily-dev/repo` already exists. Then install the tool and run it. It takes the mode from the clone's remotes and never asks it: a fork's `origin` and `upstream` record `fork`, and a clone without `upstream` records `clone`; for **Maintain (source)**, run `daily-dev repo mode source` after the install. When `~/.daily-dev/config.json` already records a mode the remotes disagree with, install refuses before it writes anything and names the `daily-dev repo mode` switch that records the mode the remotes have. `uv tool install` ignores `uv.lock`, so `constraints.txt` pins the dependencies:

```bash
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
uv tool install --constraints ~/.daily-dev/repo/cli/constraints.txt ~/.daily-dev/repo/cli
daily-dev install --edition claude
```

If the shell does not find `daily-dev`, run `uv tool update-shell` and open a new shell, or run it as `"$(uv tool dir --bin)/daily-dev"`.

`daily-dev install` asks the questions this guide asks, then installs one or both editions. `--edition claude` installs this guide's edition (`--edition all` installs both, when the user wants Codex too); `--scope user|repository` picks the [Install Scope](#install-scope), and `--root` the repository of a Repository install. A new install lands on the latest release and installs every part from that release, whatever the clone has checked out; it refuses when the clone's remote has no release or cannot be reached, and `--to <ref>` installs a commit instead (asking first, a question only the user may answer, when that commit is not on the default branch). A new link-mode install follows the clone and needs no release. It is safe to repeat: a second run asks only the choices the install does not record yet and adds only what is missing, exactly as it was at the install's recorded commit, leaving a part that exists alone, changed or not; when the clone lacks that commit, it refuses and points to `daily-dev update`. A run that stopped partway resumes. `--reconfigure` asks every recorded choice again, with the recorded answers as defaults, and applies or undoes each change, removing only what Daily-Dev recorded as its own; a change it cannot undo that way is refused with what to do instead. It warns about missing prerequisites but does not install them. On the first run it also asks whether to reinstall daily-dev from the clone: **Reinstall it** records which build is installed, so later updates know when the tool changed; **Skip** leaves that unrecorded.

The shell tool has no terminal, so run it as `daily-dev install --edition claude --json`. A question with no answer ends the run with exit 4 and lists every open question under `questions`, each with its `id`, `text`, `options` (one marked `recommended`), `multiple`, `userOnly`, and, for a free-text question, `pattern` and `default`:

- Ask each with `AskUserQuestion`, labeling the recommended option "(Recommended)".
- A question with `multiple` takes a list. When it has more options than `AskUserQuestion` shows, list them as text and take the user's list.
- A question with a `pattern` takes free text that must match it; offer its `default` when it has one.
- Write the answers to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"`, as one JSON object of question `id` to answer, and run `daily-dev install --edition claude --json --answers <file>` again. Follow-up questions appear once the answers they depend on are known, so keep every earlier answer in the file and repeat until the exit code is not 4.
- Questions with `userOnly: true`, such as uninstalling an install in the other scope first or the reinstall above, need `--confirm-user-answers`; pass it only when the user gave every such answer in the file.

When install exits 1 or 3, show its `problems` to the user and stop. Otherwise run `daily-dev doctor`: it changes nothing and names the fix for each finding. When it exits 1, offer `daily-dev repair`, which puts back what install writes and asks before anything riskier.

When the user chose **Automated**, run these commands and stop following the manual steps: skip Task Tracking and Steps 1 to 11, except that for each prerequisite `daily-dev install` warns is missing, follow its subsection in [Step 3](#step-3-install-prerequisites). End with [Step 12](#step-12-quick-onboarding), which changes nothing.

### Manual

Follow Task Tracking and the steps below, and run each block as written. [`cli/src/daily_dev/commands/install.py`](../cli/src/daily_dev/commands/install.py) runs the same steps, in a different order (the oracle comes first, and the status line is written with the Step 1 settings), and [`cli/src/daily_dev/ops/questions.py`](../cli/src/daily_dev/ops/questions.py) holds each question with its options and recommended answer. Each step links the module that implements it, as the reference for what the step's prose describes without a block. When a block and its module differ, run the block and report the difference instead of improvising.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Install Daily-Dev skills
2. Ignore what must stay out of git
3. Install prerequisites
4. Configure context tracking
5. Add CLAUDE.md additions
6. Secret protection
7. Task continuation
8. Permission presets
9. Oracle setup
10. MCP servers
11. Python shims
12. Quick onboarding

## Step 1: Install Daily-Dev Skills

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

A copy-mode install lands on the latest release, as `daily-dev install` does, never on whatever the clone has checked out, which can be ahead of every release. Run the fetch block of [UPDATE.md](UPDATE.md#step-1-fetch-the-latest-release) Phase 1 Step 1, which lists the releases oldest first; a new install takes the last one, and its commit is `<pin>`. Then run the block of [UPDATE.md](UPDATE.md#step-1-extract-the-release) Phase 3 Step 1, which extracts that commit to `~/.daily-dev/trees/<pin>/`. Every later step reads Daily-Dev's files from there: where a step or block names `~/.daily-dev/repo/claude/` or `~/.daily-dev/repo/config/`, read `~/.daily-dev/trees/<pin>/claude/` or `~/.daily-dev/trees/<pin>/config/`, replacing the path in the block before running it. The clone stays where it is. A link-mode install (see Copy Skills) follows the clone instead: it reads from `~/.daily-dev/repo` and needs no release. CLI: [`cli/src/daily_dev/core/source_tree.py`](../cli/src/daily_dev/core/source_tree.py).

### Install Scope

Use `AskUserQuestion` to ask where Daily-Dev's skills should load, explaining that the choice holds for this machine and, for Repository, for one repository:

- **User** (Recommended): in every repository. Skills go to `~/.claude/skills`, or to `$CLAUDE_CONFIG_DIR/skills` when that variable is set: in User scope, `~/.claude` stands for Claude Code's config folder throughout this file (see [Install Target](#install-target)).
- **Repository**: in one repository only. This suits a user who keeps another skill collection at user level and wants Daily-Dev's skills, settings, and hooks to stay inside one repository. Setup runs once per repository.

For **Repository**, ask which repository (default: the one holding the current directory) and set `<root>` to its top level, `git -C <dir> rev-parse --show-toplevel`. If that fails, stop and say that Repository scope needs a git repository (`git init` first), because the settings resolver and the git-based skills need one.

**One scope per edition.** Claude Code runs a personal skill over a project skill of the same name, so a user-level install would shadow a repository install. Before installing, look for an install in the other scope:

- For Repository scope, a user-level install exists when `~/.daily-dev/config.json` has `claude.ref` (or `claude.lastUpdateHead`, which an older Daily-Dev wrote), or when `~/.claude/skills/` (or `$CLAUDE_CONFIG_DIR/skills/`) holds a folder named like a skill in `~/.daily-dev/repo/claude/skills/`.
- For User scope, a repository install exists for each file in `~/.daily-dev/projects/` that has a `claude` object.

If one exists, say which and why it conflicts, then use `AskUserQuestion` with **Uninstall it first** (Recommended), which follows [Uninstall](#uninstall) for that install and then continues, and **Stop**.

CLI: [`cli/src/daily_dev/ops/scope.py`](../cli/src/daily_dev/ops/scope.py) runs this check, with the recorded installs from [`cli/src/daily_dev/core/target.py`](../cli/src/daily_dev/core/target.py).

### Install Target

The scope decides where every later step writes. Write it once to `~/.daily-dev/target-claude.sh`; every later command loads that file, so the commands run unchanged in either scope. For Repository scope, change the first line to `scope=repository; root="<root>"`, with the repository's absolute path inside the double quotes. Run the block again after Step 5 records `claude.instructions`, and at the start of an update or uninstall for each install it handles:

```bash
scope=user; root=""   # Repository scope: scope=repository; root="/absolute/path/to/repo"
t=~/.daily-dev/target-claude.sh; mkdir -p ~/.daily-dev/projects
c=${CLAUDE_CONFIG_DIR:-$HOME/.claude}; case "$c" in /*) ;; *) c="$PWD/$c" ;; esac
if [ "$scope" = repository ]; then
  root=$(git -C "$root" rev-parse --show-toplevel) || { echo "not a git repository: $root" >&2; exit 1; }
  cfg=~/.daily-dev/projects/$(printf %s "$root" | tr -c 'A-Za-z0-9' '-').json
  instr=$(jq -r '.claude.instructions // "CLAUDE.local.md"' "$cfg" 2>/dev/null) || instr=CLAUDE.local.md
  ex=$(git -C "$root" rev-parse --path-format=absolute --git-path info/exclude)
  printf '%s=%q\n' scope repository root "$root" cfg "$cfg" ex "$ex" \
    skills "$root/.claude/skills" s "$root/.claude/settings.json" sl "$root/.claude/settings.local.json" \
    hooks "$root/.claude/hooks" hookcmd 'f="$CLAUDE_PROJECT_DIR"/.claude/hooks' hooktail '; [ ! -x "$f" ] || exec "$f"' \
    instr "$root/$instr" > "$t"
else
  printf '%s=%q\n' scope user root "" cfg "$HOME/.daily-dev/config.json" ex "" \
    skills "$c/skills" s "$c/settings.json" sl "$c/settings.json" \
    hooks "$HOME/.daily-dev/hooks/claude" hookcmd "$HOME/.daily-dev/hooks/claude" hooktail "" \
    instr "$c/CLAUDE.md" > "$t"
fi
cat "$t"
```

The file sets these variables, which the later steps name. In User scope, `~/.claude` here and in the later steps stands for Claude Code's config folder: the folder `CLAUDE_CONFIG_DIR` names when it is set and not empty, else `~/.claude`. Claude Code 2.1.325 reads `settings.json`, `skills/`, and `CLAUDE.md` from that folder, and `.claude.json` from it too, which otherwise sits beside `~/.claude` as `~/.claude.json`; a relative value counts from the working directory (checked with `strace` on 2026-12-20). So run setup, and later start Claude Code, with the same `CLAUDE_CONFIG_DIR`. Daily-Dev's own files in `~/.daily-dev/` stay where they are.

| Variable | What it holds | User scope | Repository scope |
|---|---|---|---|
| `skills` | Installed skills | `~/.claude/skills` | `<root>/.claude/skills` |
| `s` | Shared settings: task tools, hooks, permission rules | `~/.claude/settings.json` | `<root>/.claude/settings.json` |
| `sl` | Personal settings: skill permissions, status line | `~/.claude/settings.json` | `<root>/.claude/settings.local.json` |
| `cfg` | Install record | `~/.daily-dev/config.json` | `~/.daily-dev/projects/<id>.json` |
| `hooks` | Hook scripts | `~/.daily-dev/hooks/claude` | `<root>/.claude/hooks` |
| `instr` | Instructions for the additions | `~/.claude/CLAUDE.md` | `<root>/` plus `claude.instructions` (default `CLAUDE.local.md`) |
| `ex` | The repository's exclude file | none | `.git/info/exclude`, as `git rev-parse --git-path` names it |

A registered hook command is `$hookcmd/<script>$hooktail`. In User scope that is the script's absolute path, `/home/<user>/.daily-dev/hooks/claude/<script>`. In Repository scope it is `f="$CLAUDE_PROJECT_DIR"/.claude/hooks/<script>; [ ! -x "$f" ] || exec "$f"`: Claude Code runs hook commands through a shell with `CLAUDE_PROJECT_DIR` set, so the registration in a tracked `settings.json` works for every teammate, and it exits quietly where the script is missing, as in a checkout whose scripts are kept out of git. Hooks and the other settings in `.claude/settings.json` load from the directory Claude Code starts in, with no fallback to parent directories, so tell the user to start Claude Code from `<root>`.

`<id>` is the root path with every character other than a letter or digit replaced by `-`. The install record has the same `claude` object as `~/.daily-dev/config.json`, plus `claude.root`. The shared values (`repoMode`, `oracle`, `settings`) stay in `~/.daily-dev/config.json`.

CLI: [`cli/src/daily_dev/core/target.py`](../cli/src/daily_dev/core/target.py) resolves the same paths for each edition and scope.

**Repository scope and git.** Daily-Dev is MIT-licensed, so the user may commit it with the repository. Use `AskUserQuestion` to ask whether to commit the installed skills and hook scripts, with **Keep them out of git** (Recommended) and **Commit them with the repository**. Record the answer as `claude.skillsTracked` (`false` or `true`) in `$cfg`. Then add the ignore lines, skipping lines already present, with `mkdir -p "$(dirname "$ex")"` first:

- Always, in `$ex`: `/.claude/settings.local.json`, which holds personal settings.
- To keep them out, also in `$ex`: `/.claude/skills/dd-*/`, `/.claude/hooks/dd-*.sh`, and `/.claude/hooks/dd-*/`. Excluded files exist only in the checkout that has them: the exclude file is shared by every worktree of the repository, but a linked worktree or a teammate's clone has no copies, so its skills are missing and its hooks do nothing until setup runs there too.

`settings.json` holds the shared settings and is committed like any other project file. Setup and updates leave every change to a tracked file uncommitted (`settings.json`, a tracked `CLAUDE.md`, the `.gitignore`, and committed skills and scripts), and tell the user to commit them.

CLI: [`cli/src/daily_dev/ops/gitignore.py`](../cli/src/daily_dev/ops/gitignore.py) writes the exclude lines (`exclude_lines`).

### Excluded Skills

Read `$cfg` and check for a `claude.excludeSkills` array. If it exists, those skills should be excluded from installation. On a fresh install there is none yet: show the skill list from [`SKILL-INDEX.md`](SKILL-INDEX.md) and ask which skills to leave out, suggesting `dd-consult-oracle` off macOS. Write the answer to `claude.excludeSkills` in `$cfg` right away (creating the file with `{}` when it is missing), because the copy step below reads it from there. Example config:

```json
{
  "claude": {
    "excludeSkills": ["dd-consult-oracle", "dd-codex-review"]
  }
}
```

For clone mode, add `dd-contribute-daily-dev` to `claude.excludeSkills` in `$cfg` since it requires a fork or source access.

CLI: [`cli/src/daily_dev/ops/record.py`](../cli/src/daily_dev/ops/record.py) writes the list first and leaves out `dd-contribute-daily-dev` in clone mode.

### Copy Skills

Create `$skills` if it is missing, then copy each folder in `~/.daily-dev/repo/claude/skills/` into `$skills` under its own name: `~/.claude/skills/<name>` in User scope, `<root>/.claude/skills/<name>` in Repository scope. Copying over an earlier copy replaces its files. Skip a name when:

- it is listed in `claude.excludeSkills` in `$cfg` (Excluded Skills above, which adds `dd-contribute-daily-dev` in clone mode), or
- `$skills/<name>` is already a symbolic link. It is the user's own, or an earlier link-mode install, and a copy would write into its target; report it as `kept existing link: <name>`.

For example, with `"excludeSkills": ["dd-consult-oracle"]` in User scope, `~/.claude/skills/` ends up holding a folder for every skill in the clone except `dd-consult-oracle`:

```text
~/.claude/skills/dd-help/SKILL.md
~/.claude/skills/dd-finalize/SKILL.md
...
```

Many skills depend on each other, so installing only a subset will leave gaps in pipelines like `/dd-finalize`.

**Maintainers (fork or source mode):** to work on Daily-Dev itself, link the skills instead of copying them, so edits in `~/.daily-dev/repo` take effect in the next session without an update. Use `AskUserQuestion` to offer **Copy** (Recommended) and **Link**. For **Link**, first clear any copies from an earlier install (real folders only; the copy step keeps existing links), because `ln` would otherwise create the link inside the existing folder: compare each copied skill with the repo (`diff -rq`), ask about any skill the user customized, and move the copies to the system trash. Then link each skill instead of copying it, with the same skips: `. ~/.daily-dev/target-claude.sh && ln -sfn ~/.daily-dev/repo/claude/skills/<name> "$skills/<name>"`, and set `claude.linkSkills` to `true` in `$cfg` (Initialize Config below). Linked skills cannot carry local customizations apart from the repo's own working tree. In Repository scope, offer **Link** only when the skills stay out of git, since a committed link points into one user's home.

Verify installation by confirming the skill directories exist in `$skills`.

CLI: [`cli/src/daily_dev/ops/skills.py`](../cli/src/daily_dev/ops/skills.py) copies or links the skills, skipping excluded ones and links it did not make.

### Allow Skills Outside Auto Mode

Outside auto mode, Claude Code asks for permission the first time each skill is invoked, which interrupts nested pipelines such as `/dd-finalize`. Use `AskUserQuestion` to ask whether the user runs Claude Code in auto mode, with **No, add skill permissions** (Recommended) and **Yes, auto mode** as options. If not, add `Skill(<name>)` and `Skill(<name> *)` to `permissions.allow` in `$sl` for each installed Daily-Dev skill, keeping every other entry unchanged.

CLI: [`cli/src/daily_dev/ops/claude_settings.py`](../cli/src/daily_dev/ops/claude_settings.py).

### Enable Task Tools

Daily-Dev workflow skills track their steps with `TaskCreate` and `TaskList`. Claude Code enables these tools by default only on Opus 4.7, Sonnet 4.6, Haiku 4.5, and earlier models, so newer models skip the task tracking that keeps nested pipelines on course. Set `CLAUDE_CODE_ENABLE_TODO_TOOLS` to `"1"` under `env` in `$s`, keeping every other entry unchanged:

```json
{
  "env": {
    "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"
  }
}
```

The setting takes effect in new sessions and is harmless on models that already have the tools. In Repository scope it reaches every teammate, and Claude Code applies a tracked `settings.json`'s `env` only once the folder is trusted, so say that the user may have to accept the trust prompt.

CLI: [`cli/src/daily_dev/ops/claude_settings.py`](../cli/src/daily_dev/ops/claude_settings.py) writes the setting and adds it to the install's `settingsAdded` record, which [`cli/src/daily_dev/ops/shared_settings.py`](../cli/src/daily_dev/ops/shared_settings.py) starts, so that uninstall removes only the settings the install added. Only the CLI keeps that record; the manual path does not write it.

### Initialize Config

Create or update `$cfg`, and keep the shared values in `~/.daily-dev/config.json`. `$cfg` is `~/.daily-dev/config.json` in User scope and `~/.daily-dev/projects/<id>.json` in Repository scope (the Install Target block creates `~/.daily-dev/projects/`). Create either file as `{}` when it is missing, and merge the keys below into it, keeping every other key.

Set `repoMode` in `~/.daily-dev/config.json`, and the `claude` values in `$cfg`:
- `repoMode` (top-level) to `"clone"`, `"fork"`, or `"source"` based on the user's choice
- `claude.excludeSkills` to the exclusion list
- `claude.linkSkills` to `true` if the user chose to link the skills
- `claude.ref` to the commit the install is at: the full hash of `<pin>` from [The Release to Install](#the-release-to-install), or for a link-mode install the clone's HEAD, `git -C ~/.daily-dev/repo rev-parse HEAD`
- `claude.configVersion` to the highest version number in `~/.daily-dev/repo/claude/MIGRATION.md`
- In User scope, when `CLAUDE_CONFIG_DIR` is set and not empty, `claude.configHome` to the absolute folder it names (the folder `$skills` is in); leave it out otherwise. The CLI refuses to update, repair, or uninstall the install while the variable names another folder.
- In Repository scope, also `claude.root` to `<root>` and `claude.skillsTracked` to the answer from Install Target. Step 5 adds `claude.instructions`.

Preserve any existing config values (`repoMode`, `oracle`, `codex` if the Codex edition is also installed).

The record tells updates, `/dd-check-daily-dev`, and uninstall what this install chose and added. CLI: [`cli/src/daily_dev/ops/record.py`](../cli/src/daily_dev/ops/record.py) writes the choices first and `ref` last, so a record without it marks an install that did not finish. Step 5, [Record What Was Installed](#record-what-was-installed), adds `claude.installed`, the skills and instruction sections the install put in place, so that uninstall finds them without the clone.

Example shape:

```json
{
  "repoMode": "clone",
  "claude": {
    "excludeSkills": [],
    "ref": "<the 40-character hash>",
    "configVersion": 9
  }
}
```

A Repository install record, `~/.daily-dev/projects/<id>.json`, holds only the `claude` object (and `codex` when that edition is installed there too):

```json
{
  "claude": {
    "root": "/path/to/repo",
    "skillsTracked": false,
    "instructions": "CLAUDE.local.md",
    "excludeSkills": [],
    "ref": "<the 40-character hash>",
    "configVersion": 9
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

Settings are optional, and with none every skill keeps its built-in behavior. Personal defaults go in the `settings` object of `~/.daily-dev/config.json`, a team's in `.daily-dev.json` at a repository's root, and personal overrides for one repository in `.daily-dev/config.local.json`. The `/dd-config` skill shows, explains, and changes them.

## Step 2: Ignore What Must Stay Out of Git

Skills keep durable files in a repository's `.daily-dev/` folder, such as plans, specs, and improvements, and those are meant to be shared like any other project file. Other paths there must stay out of git: the resolver's project copy, personal files such as handoffs, the retro ledger, and the local settings layer, and temporary folders. `~/.daily-dev/repo/config/daily-dev.gitignore` lists them, one line each, and each repository's `.daily-dev/.gitignore` holds those lines. Never add `.daily-dev/` to the global gitignore, or to a repository's `.gitignore` or exclude file: that would hide the files meant to be shared.

The resolver's `bin sync` writes or completes `.daily-dev/.gitignore` each time it restores the project copy, and skills run it before they read a setting, so a User install needs nothing here: the first skill run in a repository writes the file. In Repository scope, write it now. The block adds each line the file lacks, counts `/bin`, `/bin/`, and `bin` as one line, keeps every line already there, and writes nothing in User scope:

```bash
. ~/.daily-dev/target-claude.sh || exit 1; [ -n "$root" ] || exit 0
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

The file is the same for a committed and an uncommitted install, so teammates who get it ignore their own personal files too. It is a tracked file once the user commits it: tell the user to commit it with the install. When git already tracks a path the file lists (`git -C "$root" ls-files .daily-dev/handoff .daily-dev/retro-ledger.jsonl .daily-dev/config.local.json` prints one), say so: `daily-dev doctor` and `/dd-check-daily-dev` offers to stop tracking it.

**From an older setup:** a `.daily-dev/` line that an earlier setup added to the global gitignore (`core.excludesfile`, or `$XDG_CONFIG_HOME/git/ignore`, by default `~/.config/git/ignore`), or `/.daily-dev/` in a repository's `.gitignore` or exclude file, still hides the whole folder, `.daily-dev/.gitignore` included, because git never looks inside a folder that a higher-level file ignores. Leave such a line in place here; `daily-dev doctor` reports each one and removes exactly that line only after the user agrees.

CLI: [`cli/src/daily_dev/ops/gitignore.py`](../cli/src/daily_dev/ops/gitignore.py) (`daily_dev_folder`).

### Initialize the Repository's Settings

Repository scope only. After the ignore step above, run `/dd-config init` from `<root>` with the Skill tool. It installs the project copy of the resolver in `<root>/.daily-dev/bin/`, writes `.daily-dev/config.example.json` with every key, its default, and its description, and checks that git ignores what it must. Step 10 reads settings through that project copy. If the session cannot load the skill yet, because its skills were installed in this session, run `cd "$root" && ~/.daily-dev/bin/dd-config bin sync` instead and tell the user to run `/dd-config init` in the next session for the example file.

In User scope, tell the user that `/dd-config init` prepares a repository the same way, and that skills restore the project copy on their own when it is missing.

CLI: [`cli/src/daily_dev/ops/resolver_install.py`](../cli/src/daily_dev/ops/resolver_install.py) (`init`); [`cli/src/daily_dev/commands/init.py`](../cli/src/daily_dev/commands/init.py) runs it as `daily-dev init`.

## Step 3: Install Prerequisites

Skills and setup call these tools; without them, parts of Daily-Dev fail or fall back. CLI: [`cli/src/daily_dev/ops/prereqs.py`](../cli/src/daily_dev/ops/prereqs.py) reports a missing `jq` or `gh` and installs the agent-browser companion when chosen.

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

### Codex CLI (Recommended)

The `/dd-peer-review` skill (used during `/dd-finalize`, `/dd-review-code`, and `/dd-refine-plan`) delegates to Codex for an independent review. Without it, those workflows ask whether to continue without the peer review.

```bash
npm install -g @openai/codex
```

Authenticate with `codex login`, then verify: `codex --help` should show usage info.

### Companion Skills (Recommended)

Use `AskUserQuestion` to ask whether the user wants to install agent-browser for browser automation. Explain that without it, testing skills fall back to the `claude-in-chrome` MCP, and without that, interactive testing is limited to CLI tools. If the user declines, skip the install.

**agent-browser** (highly recommended) — browser automation for web app smoke testing:

```bash
npx skills add https://github.com/vercel-labs/agent-browser --skill agent-browser --agent claude-code -y -g
```

In Repository scope, run the command from `<root>` with `-p` in place of `-g`, so the skill lands in the repository rather than at user level. It also writes a `skills-lock.json` there (`skills` 1.11.0, checked 2026-12-15). When the Daily-Dev skills stay out of git, add the paths the command created (`git -C <root> status --short` lists them) to the repository's exclude file too.

## Step 4: Configure Context Tracking

Daily-Dev workflows like `/dd-finalize` consume significant context. Knowing how much context is left prevents unexpected compaction mid-workflow.

Add this to `$sl`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "jq -r '\"\\(.context_window.remaining_percentage // 100 | floor)% context left\"'"
  }
}
```

The user should now see something like `92% context left` at the bottom of the Claude Code terminal.

> **Tip:** If there are already other settings in this file, merge the `statusLine` key into the existing JSON.

CLI: [`cli/src/daily_dev/ops/claude_settings.py`](../cli/src/daily_dev/ops/claude_settings.py).

## Step 5: Add CLAUDE.md Additions

In Repository scope, first use `AskUserQuestion` to ask where the additions go, with **`CLAUDE.local.md`** (Recommended), personal and kept out of git, and **`CLAUDE.md`**, tracked and shared with the team. Record the file name as `claude.instructions` in `$cfg`, then run the Install Target block again so that `instr` names it. For `CLAUDE.local.md`, append `/CLAUDE.local.md` to `$ex`, since Claude Code does not ignore it on its own.

Read [`ADDITIONS.md`](ADDITIONS.md) from `~/.daily-dev/repo/claude/` and add each `##` section to `$instr` as a `#` section. Create the file if it doesn't exist.

These additions are kept in sync by `/dd-update-daily-dev` for future updates.

The additions are the rules that make the agent load and follow Daily-Dev's skills. CLI: [`cli/src/daily_dev/ops/instructions.py`](../cli/src/daily_dev/ops/instructions.py) merges them by heading.

### Record What Was Installed

Record in `$cfg` the skills and instruction sections this install put in place, as `claude.installed`, so that [Uninstall](#uninstall) removes exactly those, even without the clone. A skill counts when its entry in `$skills` is Daily-Dev's: a copied folder, or in link mode only a link into the clone's skills, `$clone/claude/skills/`, which the block compares with even when `src` names the release's files; an excluded skill, a folder in link mode, and a link that points elsewhere are the user's own. A section counts when `$instr` holds a `#` heading that is a `##` heading of `ADDITIONS.md`. Run the block after the skills and the additions are in place, and again at the end of every update:

```bash
. ~/.daily-dev/target-claude.sh || exit 1
src=~/.daily-dev/repo/claude/   # the release's files: ~/.daily-dev/trees/<pin>/claude/ (see The Release to Install)
clone=~/.daily-dev/repo       # links are Daily-Dev's only when they point into the clone's skills
heads() {  # the headings after $2 in file $1, outside fenced code
  awk -v m="$2" '/^[[:space:]]*(```|~~~)/ { f = !f; next } !f && index($0, m) == 1 && substr($0, length(m) + 1, 1) != "#" {
    t = substr($0, length(m) + 1); gsub(/^[[:space:]]+|[[:space:]]+$/, "", t); print t }' "$1" 2>/dev/null
}
link=$(jq -r '.claude.linkSkills // false' "$cfg") || exit 1
origin=$(cd "$clone/claude/skills" && pwd -P) || exit 1
names=$(for d in "$src"skills/*/; do
  n=$(basename "$d"); dest="$skills/$n"
  [ -f "$d/SKILL.md" ] && [[ $n =~ ^dd-[a-z0-9-]+$ ]] || continue
  jq -e --arg n "$n" '.claude.excludeSkills // [] | index($n)' "$cfg" >/dev/null && continue
  if [ -L "$dest" ]; then
    real=$(cd "$dest" 2>/dev/null && pwd -P) || continue
    case "$real/" in "$origin"/*) echo "$n" ;; esac
  elif [ -d "$dest" ] && [ "$link" != true ]; then
    echo "$n"
  fi
done | LC_ALL=C sort | jq -R 'select(length > 0)' | jq -s .)
titles=$(heads "${src}ADDITIONS.md" "## ")
sections=$(heads "$instr" "# " | awk '!seen[$0]++' | while IFS= read -r t; do
  printf '%s\n' "$titles" | grep -Fxq -- "$t" && jq -n --arg f "$instr" --arg t "$t" '{file: $f, title: $t}'
done | jq -s .)
jq --argjson k "$names" --argjson x "$sections" '.claude.installed = {skills: $k, sections: $x}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
jq -c '.claude.installed | {skills: (.skills | length), sections: [.sections[].title]}' "$cfg"
```

CLI: [`cli/src/daily_dev/ops/record.py`](../cli/src/daily_dev/ops/record.py) (`installed`) records the same.

## Step 6: Secret Protection

Optional hooks and permission rules that keep the agent from reading, printing, or changing credentials. They are written to the install target's shared settings `$s`: in User scope they cover every project, in Repository scope that repository and every teammate who works in it.

- `dd-secret-guard.sh` (`PreToolUse`, shell): blocks full environment dumps, printing secret-looking variables, reading process environments, and HTTP requests with a secret variable in a header.
- `dd-secret-scrub.sh` (`PostToolUse`, shell and MCP tools): replaces known token formats, private keys, and secret-looking `KEY=value` lines and JSON fields with `[REDACTED]` in tool output before the agent reads it.
- [`presets/dd-security-baseline.json`](presets/dd-security-baseline.json): deny rules for credential stores (`~/.aws`, `~/.ssh`, `~/.kube`, registry tokens, and more), credential files (`.env` files, `*.pem`, `secrets/`, SSH keys, `credentials.json`, and more), and process environments.
- [`presets/dd-security-tripwires.json`](presets/dd-security-tripwires.json) (opinionated): deny rules for commands that mention production profiles or names, and for `ssh`, `scp`, and `sftp`. Expect false positives.

Before asking, tell the user the trade-offs: deny rules have no exceptions, so `.env.example` is blocked along with real `.env` files; shell rules match command text only, so they are a convenience rather than a security boundary; and the scrubber cannot redact secrets it does not recognize.

Use `AskUserQuestion` to ask which parts to enable, with **Hooks and baseline rules** (Recommended), **Hooks only**, and **Skip** as options. If the user chose the baseline rules, ask separately whether to add the tripwires, with **No** (Recommended) and **Yes** as options. If the user skips, set `claude.secretProtection` to `{"enabled": false}` in `$cfg` and continue with the next step.

1. Install the hook scripts. Updates overwrite them, so local edits are not kept:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   mkdir -p "$hooks"
   cp ~/.daily-dev/repo/claude/hooks/dd-*.sh "$hooks/"
   chmod +x "$hooks"/dd-*.sh
   ```

2. Register the hooks in `$s`, skipping any that are already registered:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1; mkdir -p "$(dirname "$s")"; [ -f "$s" ] || echo '{}' > "$s"
   jq --arg g "$hookcmd/dd-secret-guard.sh$hooktail" --arg c "$hookcmd/dd-secret-scrub.sh$hooktail" '
     def add(ev; m; cmd): .hooks[ev] = ((.hooks[ev] // []) | if any(.[]; any(.hooks[]?; .command == cmd)) then . else . + [{matcher: m, hooks: [{type: "command", command: cmd, timeout: 10}]}] end);
     add("PreToolUse"; "Bash"; $g) | add("PostToolUse"; "Bash|mcp__.*"; $c)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. Record the choice in `$cfg`, keeping any presets and managed rules from an earlier run:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   jq '.claude.secretProtection = ((.claude.secretProtection // {}) | .enabled = true | .presets //= [] | .managedDeny //= [])' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. For each enabled preset (`dd-security-baseline`, and `dd-security-tripwires` if chosen), add its deny rules to `permissions.deny`. Only the rules Daily-Dev added are recorded as managed, so rules the user already had stay theirs:

   ```bash
   preset=~/.daily-dev/repo/claude/presets/dd-security-baseline.json   # repeat for each enabled preset
   . ~/.daily-dev/target-claude.sh || exit 1
   new=$(jq -c --slurpfile p "$preset" '(.permissions.deny // []) as $have | [$p[0].deny[] | select(. as $r | $have | index($r) | not)]' "$s")
   jq --argjson n "$new" '.permissions.deny = ((.permissions.deny // []) + $n)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   jq --argjson n "$new" --arg name "$(jq -r .name "$preset")" '
     .claude.secretProtection.presets = (.claude.secretProtection.presets + [$name] | unique)
     | .claude.secretProtection.managedDeny = (.claude.secretProtection.managedDeny + $n | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

5. Tell the user the hooks and rules take effect in new sessions, and that `/dd-update-daily-dev` keeps them current.

CLI: [`cli/src/daily_dev/ops/hooks.py`](../cli/src/daily_dev/ops/hooks.py) installs and registers the hooks, and [`cli/src/daily_dev/ops/presets.py`](../cli/src/daily_dev/ops/presets.py) adds the preset rules and records the managed ones.

## Step 7: Task Continuation

Two optional hooks that keep multi-step workflows going. Both rely on the task tools enabled in Step 1.

- `dd-task-continuation.sh` (`Stop`): when the agent ends its turn while the session's task list still has pending or in-progress tasks, the hook blocks the stop once and tells it to use the TaskList tool and continue, or to mark tasks that no longer apply as deleted, or to ask the user. It never blocks twice in a row, so it cannot loop.
- `dd-compact-reminder.sh` (`SessionStart`, after compaction): when the conversation has just been compacted and the task list still has open tasks, the hook adds them to the agent's context, so it continues the task list after the summary.

The hooks read the task files Claude Code keeps under `~/.claude/tasks/`. That layout is not a documented interface, so the hooks do nothing if it changes. A session with leftover tasks the user no longer cares about gets one extra reminder per turn until they are completed or deleted.

Use `AskUserQuestion` to ask whether to enable them, with **Enable** (Recommended) and **Skip** as options. If the user skips, set `claude.taskContinuation` to `{"enabled": false}` in `$cfg` and continue with the next step.

1. Install the hook scripts with the commands from Step 6, item 1.
2. Register the hooks in `$s`, skipping any that are already registered:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1; mkdir -p "$(dirname "$s")"; [ -f "$s" ] || echo '{}' > "$s"
   jq --arg t "$hookcmd/dd-task-continuation.sh$hooktail" --arg r "$hookcmd/dd-compact-reminder.sh$hooktail" '
     def add(ev; group; cmd): .hooks[ev] = ((.hooks[ev] // []) | if any(.[]; any(.hooks[]?; .command == cmd)) then . else . + [group + {hooks: [{type: "command", command: cmd, timeout: 10}]}] end);
     add("Stop"; {}; $t) | add("SessionStart"; {matcher: "compact"}; $r)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. Record the choice:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   jq '.claude.taskContinuation = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user the hooks take effect in new sessions.

CLI: [`cli/src/daily_dev/ops/hooks.py`](../cli/src/daily_dev/ops/hooks.py).

## Step 8: Permission Presets

Optional permission rules that cut down on prompts for routine commands outside auto mode. They are written to `$s`, so in User scope they apply to every project and in Repository scope to that repository and its teammates.

- [`presets/dd-readonly.json`](presets/dd-readonly.json): allows read-only git inspection (`status`, `log`, `diff`, `show`, branch listing), `ls`, and `pwd`; asks before git commands that write an output file (`--output`), force-pushing, `git reset --hard`, and `git clean`.
- [`presets/dd-dev-tools.json`](presets/dd-dev-tools.json): allows test, lint, format, type-check, and workflow-check commands (`npm test`, `pnpm test`, `pnpm exec vitest`/`oxlint`, `bun test`, `cargo test`/`check`/`clippy`/`fmt`, `go test`/`vet`, `golangci-lint`, `pytest`, `ruff`, `ty`, each Python tool also through `uv run`, `shellcheck`, `shfmt -d`, `actionlint`, `zizmor`, `prek run`, `bats`) and the audit and coverage commands (`cargo llvm-cov`, `cargo deny check`, `govulncheck`, `pnpm audit --audit-level=`, `bun audit`, `uvx pip-audit==<version> -r`, `gitleaks git`/`dir`, still asking before their `--fix`, `clean`, and `--report-path` forms); asks before `npm run`, `pnpm run`, `make`, `just`, and package installs and syncs (`npm`/`pnpm`/`bun install`, `pnpm`/`bun`/`uv`/`cargo add`, `uv sync`, `go get`, `pip install`).

Allowed test commands run project code without a prompt, so only enable `dd-dev-tools` for projects whose tests you trust. Deny rules, including the secret protection rules from Step 6, still take precedence over these allow rules. Codex has no equivalent: its exec-policy `allow` rules would also run the command outside the sandbox, and Codex already runs sandboxed commands without prompting.

Use `AskUserQuestion` to ask which presets to enable, with **Read-only only** (Recommended), **Read-only and dev tools**, and **Skip** as options. If the user skips, set `claude.permissionPresets` to `{"presets": []}` in `$cfg` and continue with the next step.

1. Record the choice, keeping presets and managed rules from an earlier run:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   jq '.claude.permissionPresets = ((.claude.permissionPresets // {}) | .presets //= [] | .managed //= {allow: [], ask: [], deny: []})' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

2. For each chosen preset, add its rules to `$s`. Only the rules Daily-Dev added are recorded as managed, so rules the user already had stay theirs:

   ```bash
   preset=~/.daily-dev/repo/claude/presets/dd-readonly.json   # repeat for each chosen preset
   . ~/.daily-dev/target-claude.sh || exit 1; mkdir -p "$(dirname "$s")"; [ -f "$s" ] || echo '{}' > "$s"
   for kind in allow ask deny; do
     new=$(jq -c --slurpfile p "$preset" --arg k "$kind" '(.permissions[$k] // []) as $have | [($p[0][$k] // [])[] | select(. as $r | $have | index($r) | not)]' "$s")
     jq --argjson n "$new" --arg k "$kind" '.permissions[$k] = ((.permissions[$k] // []) + $n)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
     jq --argjson n "$new" --arg k "$kind" '.claude.permissionPresets.managed[$k] = ((.claude.permissionPresets.managed[$k] // []) + $n | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   done
   jq --arg name "$(jq -r .name "$preset")" '.claude.permissionPresets.presets = (.claude.permissionPresets.presets + [$name] | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

3. Tell the user the rules take effect in new sessions, and that `/dd-update-daily-dev` keeps them current.

CLI: [`cli/src/daily_dev/ops/presets.py`](../cli/src/daily_dev/ops/presets.py).

## Step 9: Oracle Setup

Use `AskUserQuestion` to ask whether the user wants to set up oracle. Explain that `/dd-consult-oracle` consults ChatGPT when completely stuck on a problem, but everything works without it. If the user declines, skip this step.

It requires:

- **macOS** (cookies are read from Chrome's macOS cookie store and Keychain)
- **Chrome** with an active ChatGPT session
- **Python 3** with the `cryptography` package (`pip3 install cryptography`)
- A `~/.daily-dev/config.json` file with oracle settings:

```json
{
  "oracle": {
    "chatgptUrl": "https://chatgpt.com/",
    "chromeProfile": "Default"
  }
}
```

Merge these values into the existing `~/.daily-dev/config.json`. See the [dd-consult-oracle skill](skills/dd-consult-oracle/SKILL.md) for details.

CLI: [`cli/src/daily_dev/ops/oracle.py`](../cli/src/daily_dev/ops/oracle.py).

## Step 10: MCP Servers

[`mcp.json`](mcp.json) defines optional MCP servers that both editions can install; [`docs/mcp-servers.md`](docs/mcp-servers.md) says what each one does and needs. No Daily-Dev skill requires them. Each server has a setting `mcpServers.<name>.enabled` (default `false`), and only one layer counts for it:

- **Repository scope:** the team layer, `<root>/.daily-dev.json`, because the servers go into the tracked `<root>/.mcp.json` that every teammate shares. A server whose setting the team layer sets is Daily-Dev's to write (`true`) or remove (`false`), whoever added it; a server the team layer does not mention is left alone. A value from the user layer is ignored here, so a personal default never reaches the team's file.
- **User scope:** the user layer, the `settings` object of `~/.daily-dev/config.json`. The servers go into the user's Claude Code config with `claude mcp add-json -s user`, and `claude.mcpServers.managed` in `$cfg` records the ones Daily-Dev added, so a server of the same name that the user added themselves is left alone and reported.

**No secrets in config.** `linear`, `notion`, and `context7` are the services' hosted servers. `linear` and `notion` sign in with OAuth, and Claude Code keeps the tokens in its own credential store, so the config holds only URLs and commands and is safe to commit. Never write a key, token, or password into `mcp.json`, `.mcp.json`, or a setting. A server that needs one names an environment variable instead (`${VAR}` in `env`, `args`, or `headers`), which Claude Code expands when it starts the server; the user exports the value in their shell profile. To tell the user whether such a variable is set, test it by name (`[ -n "${VAR+x}" ]`) and never print its value. (Claude Code 2.1.325 docs and `claude mcp --help`, checked 2026-12-15.)

Use `AskUserQuestion` to ask which servers to enable, in one call with two `multiSelect` questions of three servers each, listing each with its purpose and what it needs from `docs/mcp-servers.md`. Write each answer as a setting, `true` for a chosen server and `false` for a previously enabled one the user dropped. In Repository scope run the project copy from `<root>` with `--layer team`, after the same check as the block below, which stops when git tracks a resolver in `.daily-dev`; in User scope run `~/.daily-dev/bin/dd-config` from `~` with `--layer user`:

```bash
! git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)' && .daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer team     # Repository scope, from <root>
~/.daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer user   # User scope, from ~
```

Then install the enabled servers and remove the ones that are no longer enabled. The block reads the settings through the resolver, so the result follows the layers rather than this conversation. In Repository scope it refuses a resolver git tracks in `.daily-dev` (a file under `.daily-dev/bin`, or a committed link or submodule, in any letter case) and restores a missing one; in User scope it reads with the user copy, since there is no repository whose project copy could answer. It writes `.mcp.json` only when its servers change, removes it when no server is left, and records only the servers whose `claude mcp add-json` succeeded, plus any it installed earlier that are still configured after a failed refresh:

```bash
. ~/.daily-dev/target-claude.sh || exit 1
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
on=$(pick true); off=$(pick false); own='[]'
if [ "$scope" = repository ]; then
  mcp="$root/.mcp.json"; old='{}'
  [ ! -f "$mcp" ] || old=$(jq -c . "$mcp") || exit 1
  new=$(jq -c --slurpfile s "$src" --argjson on "$on" --argjson off "$off" '
    if .mcpServers or ($on | length > 0) then .mcpServers = ((.mcpServers // {}) | with_entries(select(.key as $k | $off | index($k) | not))
      | reduce $on[] as $n (.; .[$n] = $s[0].mcpServers[$n])) else . end' <<<"$old")
  if [ "$(jq -S -c . <<<"$new")" != "$(jq -S -c . <<<"$old")" ]; then
    if [ "$new" = '{"mcpServers":{}}' ]; then rm -f "$mcp"; else jq . <<<"$new" > "$mcp.dd-tmp" && mv "$mcp.dd-tmp" "$mcp"; fi
  fi
  managed=$on
else
  conf="${CLAUDE_CONFIG_DIR:-$HOME}/.claude.json"
  had=$(jq -c '.claude.mcpServers.managed // []' "$cfg")
  own=$(jq -c --argjson m "$had" '[(.mcpServers // {}) | keys[] | select(. as $k | $m | index($k) | not)]' "$conf" 2>/dev/null) || own='[]'
  managed='[]'
  for n in $(jq -r --argjson on "$on" '.[] | select(. as $k | $on | index($k) | not)' <<<"$had"); do
    claude mcp remove -s user "$n" >/dev/null 2>&1 || ! jq -e --arg n "$n" '.mcpServers[$n]' "$conf" >/dev/null 2>&1 \
      || { echo "could not remove $n"; managed=$(jq -c --arg n "$n" '. + [$n]' <<<"$managed"); }
  done
  for n in $(jq -r --argjson own "$own" '. - $own | .[]' <<<"$on"); do
    claude mcp remove -s user "$n" >/dev/null 2>&1
    if claude mcp add-json -s user "$n" "$(jq -c --arg n "$n" '.mcpServers[$n]' "$src")" >/dev/null; then
      managed=$(jq -c --arg n "$n" '. + [$n]' <<<"$managed")
    else
      echo "could not add $n"
      ! jq -e --arg n "$n" '.mcpServers[$n]' "$conf" >/dev/null 2>&1 || managed=$(jq -c --arg n "$n" '. + [$n]' <<<"$managed")
    fi
  done
fi
jq --argjson n "$managed" '.claude.mcpServers = {managed: $n}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
jq -r --argjson own "$own" '.[] | select(. as $k | $own | index($k)) | "kept your own server: \(.)"' <<<"$on"
echo "enabled: $on; installed: $managed"
```

Tell the user:

- **Sign-in:** `linear` and `notion` need an OAuth sign-in per user, with `claude mcp login <name>` or `/mcp` in Claude Code. Each teammate signs in for themselves; nothing is shared through the repository.
- **Approval:** Claude Code asks each user to approve the servers in a project's `.mcp.json` before it starts them.
- **Commit:** in Repository scope, `.daily-dev.json` and `.mcp.json` are tracked files left uncommitted; the user commits them.
- **Changes later:** change a setting, then run `/dd-update-daily-dev`, which runs this block again. `/dd-config` changes the team layer from inside the repository; it works only inside a repository, so in User scope run `~/.daily-dev/bin/dd-config set mcpServers.<name>.enabled true --layer user` from `~` instead.

CLI: [`cli/src/daily_dev/ops/mcp.py`](../cli/src/daily_dev/ops/mcp.py).

## Step 11: Python Shims

Optional command shims that keep the agent on uv in uv projects. `dd-python-shims.sh` runs as a `SessionStart` hook. When uv is installed, it puts the shims in `dd-python-shims/` first on `PATH` for the session's shell commands. The shims are `pip`, `pip3`, `pipx`, `python`, `python3`, `uv`, and the versioned names `python3.9` to `python3.16` and `pip3.9` to `pip3.16`, and each asks `dd-python-policy.sh` whether its command may run. A uv project is the nearest folder at or above the command's working folder, not past the git top level, that holds `uv.lock` or `pyproject.toml`, unless that folder belongs to Poetry, PDM, or Pipenv (`poetry.lock`, `pdm.lock`, `Pipfile.lock`, or a `[tool.poetry]` or `[tool.pdm]` table). Outside a uv project, every command runs unchanged.

- Refused, with the uv command to use instead: `pip` and `pip3`, `pipx`, `uv pip` (except for a tool that names its own environment with `--project`, `--directory`, `--target`, `--prefix`, or `--python`), `python -m pip`, and `python <script>` for a script inside the project. A script with inline script metadata gets `uv run --script` as the suggestion.
- Run unchanged: `python -c`, `python -m <module>`, a program on stdin (`python`, `python -`, or interpreter options alone such as `--version`), a script outside the project, and a script under the project's `.daily-dev/`, `.claude/`, `.agents/`, or `.codex/`, so Daily-Dev's settings resolver and skill scripts keep working. Every other `uv` command runs unchanged.

The shims only change what a bare command name runs: a call by path, such as `.venv/bin/python`, bypasses them, and a script with a `#!/usr/bin/env python3` line inside the project reaches the `python3` shim.

Use `AskUserQuestion` to ask whether to enable them, with **Skip** (Recommended) and **Enable** as options. If the user skips, set `claude.pythonShims` to `{"enabled": false}` in `$cfg` and continue with the next step.

1. Install the hook scripts with the commands from Step 6, item 1, then the shims folder. The folder is Daily-Dev's: updates overwrite its files and remove files it no longer ships, so local edits and added files are not kept. A link in its place is left as it is:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   mkdir -p "$hooks/dd-python-shims"
   cp ~/.daily-dev/repo/claude/hooks/dd-python-shims/* "$hooks/dd-python-shims/"
   chmod +x "$hooks/dd-python-shims"/*
   ```

2. Register the hook in `$s`, unless it is already registered:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1; mkdir -p "$(dirname "$s")"; [ -f "$s" ] || echo '{}' > "$s"
   jq --arg p "$hookcmd/dd-python-shims.sh$hooktail" '
     .hooks.SessionStart = ((.hooks.SessionStart // []) | if any(.[]; any(.hooks[]?; .command == $p)) then . else . + [{hooks: [{type: "command", command: $p, timeout: 10}]}] end)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. Record the choice:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   jq '.claude.pythonShims = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user the shims take effect in new sessions.

CLI: [`cli/src/daily_dev/ops/hooks.py`](../cli/src/daily_dev/ops/hooks.py).

## Step 12: Quick Onboarding

Present the user with a summary of how to get started:

1. **The main workflow:** Run `/dd-planning` to draft and refine a plan, implement changes, then run `/dd-finalize` to test, review, commit, and create a PR. `/dd-planning` can also chain into implementation automatically.
2. **All available skills:** See [`SKILL-INDEX.md`](SKILL-INDEX.md) for the full Claude skill list with descriptions. The [root README](../README.md#all-skills) links both editions' indexes.
3. **The planning pipeline:** For larger projects, `/dd-planning` routes to a spec + shell decomposition. See [The Planning Pipeline](../README.md#the-planning-pipeline).
4. **Peer review:** Claude uses Codex as the independent reviewer through `/dd-peer-review`.
5. **Self-improvement:** Run `/dd-self-improve` before context runs out to capture lessons for future sessions.
6. **Track improvements:** When noticing something out of scope, run `/dd-note-improvement` so it doesn't get lost.
7. **Artifacts:** Plans, specs, shells, audit reports, and improvements live under `.daily-dev/`.
8. **Updating:** Run `/dd-update-daily-dev` to update all skills from the local repo with conflict detection and changelog.
9. **Browser and UI testing:** For web app testing, enable the `claude-in-chrome` MCP via `/mcp` or start Claude Code with `--chrome`. For native app testing on macOS, enable the `computer-use` MCP via `/mcp`. Both are per-project settings. See [Browser and UI Testing](../README.md#browser-and-ui-testing) for details.

## Uninstall

Remove the Claude edition of Daily-Dev when the user asks for it. This is not part of setup's task list.

`daily-dev uninstall` does this when the tool is installed. It removes only what Daily-Dev added, moves it to the trash, and confirms the full removal list first. With several installs it asks which one, or `--edition`, `--scope`, and `--root` name it; `--all` removes every recorded install after one confirmation of the full list. It reads the skills and instruction sections from the install record's `installed` object, so it works without the clone; only a record without that object needs the clone. It refuses, removing nothing, when a recorded skill name is not a Daily-Dev one or a recorded section names a file that is not one of the record's instruction files. It keeps a skill the user customized and the shared settings unless the user agrees; without the clone or a source tree of the recorded commit, it cannot compare a copied skill, so it asks about each and keeps it by default. `--self` also runs `uv tool uninstall daily-dev`. Without a terminal it stops for answers as `daily-dev install` does (see [Automated](#automated)). CLI: [`cli/src/daily_dev/commands/uninstall.py`](../cli/src/daily_dev/commands/uninstall.py) runs the steps below; each step's `remove` lives in the module of the matching setup step ([`skills.py`](../cli/src/daily_dev/ops/skills.py), [`hooks.py`](../cli/src/daily_dev/ops/hooks.py), [`presets.py`](../cli/src/daily_dev/ops/presets.py), [`mcp.py`](../cli/src/daily_dev/ops/mcp.py), [`instructions.py`](../cli/src/daily_dev/ops/instructions.py), [`claude_settings.py`](../cli/src/daily_dev/ops/claude_settings.py), [`record.py`](../cli/src/daily_dev/ops/record.py), [`gitignore.py`](../cli/src/daily_dev/ops/gitignore.py), and [`self_install.py`](../cli/src/daily_dev/ops/self_install.py) for `--self`).

To uninstall manually, confirm the plan with `AskUserQuestion` before removing anything, and prefer the system trash (`gio trash` on Linux, `trash` on macOS where installed) over `rm -rf` so mistakes can be undone. Never touch the `.daily-dev/` folders inside the user's projects; they hold the user's plans and notes.

Uninstall removes one install at a time. The User install is recorded in `~/.daily-dev/config.json`, and each Repository install in a file in `~/.daily-dev/projects/` that has a `claude` object. Ask which to remove when there are several, and run the [Install Target](#install-target) block for it. Removals from tracked files (`settings.json`, a tracked `CLAUDE.md`, committed skills and scripts) show up as changes in the repository: leave them uncommitted and tell the user to commit them.

1. **Skills:** for each name in `claude.installed.skills` of the record (each must match `dd-[a-z0-9-]+`; stop on any other), or for a record without it each name in `~/.daily-dev/repo/claude/skills/`, remove `"$skills/<name>"` (a folder, or a link that points into `~/.daily-dev/repo/claude/skills/`; leave a link that points elsewhere, since it is the user's own). Before removing a copied folder, compare it with `diff -rq` against `~/.daily-dev/trees/<ref>/claude/skills/<name>`, the skill in a `git archive` of the recorded `ref` (when that folder is missing and `~/.daily-dev/repo` has the commit, extract the skill into a new temporary folder with `t=$(mktemp -d "${TMPDIR:-/tmp}/daily-dev-skill.XXXXXX") && git -C ~/.daily-dev/repo archive <ref> claude/skills/<name> | tar -x -C "$t"` and compare with `$t/claude/skills/<name>`, never writing into `~/.daily-dev/trees/`; the repository's checkout may be at another commit), and ask about any skill the user customized. A link-mode install, or a record without a `ref`, compares with `~/.daily-dev/repo/claude/skills/<name>`. With nothing to compare with, ask once whether to keep every copied skill (recommended), move them all to the trash, or ask about each.
2. **Hooks:** remove every hook registration that starts with `$hookcmd/`, dropping groups and events that end up empty, then remove the Daily-Dev scripts and folders in `$hooks` (`dd-*.sh` and `dd-python-shims/`) and the folder if it is empty:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   jq --arg p "$hookcmd/" 'if .hooks then .hooks |= (map_values(map(.hooks |= map(select((.command // "") | startswith($p) | not))) | map(select(.hooks | length > 0))) | with_entries(select(.value | length > 0))) else . end' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. **Managed permission rules:** remove the rules Daily-Dev recorded as managed, and only those:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   jq --slurpfile c "$cfg" '
     ($c[0].claude.secretProtection.managedDeny // []) as $sd | ($c[0].claude.permissionPresets.managed // {}) as $pm
     | def drop(k; managed): if .permissions[k] then .permissions[k] |= map(select(. as $r | managed | index($r) | not)) else . end;
     drop("deny"; $sd + ($pm.deny // [])) | drop("allow"; $pm.allow // []) | drop("ask"; $pm.ask // [])' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

4. **MCP servers:** in User scope, remove the servers Daily-Dev recorded in `claude.mcpServers.managed`, and only those, leaving the settings in `~/.daily-dev/config.json` for the user. In Repository scope, leave `.mcp.json` and `.daily-dev.json` alone: the team's settings decide its servers, and teammates still use them. Say so, and that the team removes a server by setting it to `false` and running the update. OAuth tokens stay in Claude Code's credential store until the user runs `claude mcp logout <name>`:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   [ "$scope" = user ] || { echo "Repository install: .mcp.json follows the team settings and was left unchanged"; exit 0; }
   for n in $(jq -r '.claude.mcpServers.managed // [] | .[]' "$cfg"); do claude mcp remove -s user "$n"; done
   ```

5. **Instructions:** remove the sections that `claude.installed.sections` of the record names (each `file` must be `$instr`, the only instructions file the Claude edition records; stop on any other), or for a record without it the `$instr` sections whose headings match the `##` sections of `~/.daily-dev/repo/claude/ADDITIONS.md`, after showing them to the user.
6. **Shared settings:** ask before removing `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` from `$s`, the `Skill(dd-...)` entries in `permissions.allow` of `$sl` that `claude.skillRules` records, and the `statusLine` in `$sl`; other tools may rely on the first. On remove, remove each setting only while it holds the value setup writes (`"1"`, and the status line from Step 4), since a changed one is the user's.
7. **Install record:** for a Repository install, remove the `claude` object from `$cfg`, and the file once it holds nothing else, then remove `/.claude/skills/dd-*/`, `/.claude/hooks/dd-*.sh`, and `/.claude/hooks/dd-*/` from `$ex`, unless another install record in `~/.daily-dev/projects/` belongs to a worktree of the same repository (the exclude file is shared). Keep `/.claude/settings.local.json`, `/CLAUDE.local.md`, and any `/.daily-dev/` line an older setup added, because those files stay behind and can hold personal data. For the User install, remove the `claude` object from `~/.daily-dev/config.json`. When the user kept the shared settings in step 6, keep their claim instead of removing the whole object: keep in it only `settingsAdded`, listing those of `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` and `statusLine` that stay with Daily-Dev's value (write `[]` when neither does), `skillRules`, listing the recorded rules still in `permissions.allow` of `$sl`, and in Repository scope `root`, so the Repository record file stays. A later uninstall finds that claim and asks about those settings again. When none of them is left, remove the object as above.
8. **Daily-Dev home:** keep `~/.daily-dev` while another install remains: a `claude` or `codex` object in `~/.daily-dev/config.json`, or any file in `~/.daily-dev/projects/`. An object that holds only a claim from step 7, and a file that holds nothing else, is no install. Both editions share `~/.daily-dev/bin`, the clone, and the `settings` object. When no install remains, ask whether to remove `~/.daily-dev` entirely (the local repo, config, and backups); when a claim remains, say that removing it drops the claim, so no later run can remove those settings.
9. Tell the user what was removed, and that each repository's `.daily-dev/.gitignore` was left in place because project folders may still exist. When the global gitignore still holds a `.daily-dev/` line from an older setup, say that it was left in place too and that `daily-dev doctor` offers to remove it. In Repository scope, also name what setup's companion step may have added there (the agent-browser skill and `skills-lock.json`), which Uninstall leaves alone.
10. Remove `~/.daily-dev/target-claude.sh`.
