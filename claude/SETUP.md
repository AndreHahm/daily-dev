# Setup Guide

Walk the user through setting up Daily-Dev step by step. Use `AskUserQuestion` to confirm each step before proceeding.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Install Daily-Dev skills
2. Add `.daily-dev` to global gitignore
3. Install prerequisites
4. Configure context tracking
5. Add CLAUDE.md additions
6. Secret protection
7. Task continuation
8. Permission presets
9. Oracle setup
10. Quick onboarding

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

### Excluded Skills

Read `~/.daily-dev/config.json` and check for a `claude.excludeSkills` array. If it exists, those skills should be excluded from installation. Example config:

```json
{
  "claude": {
    "excludeSkills": ["dd-consult-oracle", "dd-codex-review"]
  }
}
```

For clone mode, add `dd-contribute-daily-dev` to `claude.excludeSkills` since it requires a fork or source access.

### Copy Skills

Copy each skill directory from the local repo to the global skills directory, skipping any skills in `claude.excludeSkills`:

The loop reads the exclusion list with `jq`. Check `jq --version` first; if it is missing, install it now (see the jq entry in Step 3), because without it the loop installs every skill.

```bash
mkdir -p ~/.claude/skills
exclude=$(jq -r '.claude.excludeSkills // [] | .[]' ~/.daily-dev/config.json 2>/dev/null)
for skill in ~/.daily-dev/repo/claude/skills/*; do
  [ -d "$skill" ] || continue
  name=$(basename "$skill")
  echo "$exclude" | grep -qxF "$name" && continue
  # A link here is the user's own (or an earlier link-mode install); cp would write into its target.
  [ -L ~/.claude/skills/"$name" ] && { echo "kept existing link: $name"; continue; }
  cp -R "$skill" ~/.claude/skills/
done
```

Many skills depend on each other, so installing only a subset will leave gaps in pipelines like `/dd-finalize`.

**Maintainers (fork or source mode):** to work on Daily-Dev itself, link the skills instead of copying them, so edits in `~/.daily-dev/repo` take effect in the next session without an update. Use `AskUserQuestion` to offer **Copy** (Recommended) and **Link**. For **Link**, first clear any copies from an earlier install (real folders only; the loop keeps existing links), because `ln` would otherwise create the link inside the existing folder: compare each copied skill with the repo (`diff -rq`), ask about any skill the user customized, and move the copies to the system trash. Then run the loop above with `ln -sfn "$skill" ~/.claude/skills/"$name"` in place of the `cp` line, and set `claude.linkSkills` to `true` in `~/.daily-dev/config.json` (Initialize Config below). Linked skills cannot carry local customizations apart from the repo's own working tree.

Verify installation by confirming the skill directories exist in `~/.claude/skills/`.

### Allow Skills Outside Auto Mode

Outside auto mode, Claude Code asks for permission the first time each skill is invoked, which interrupts nested pipelines such as `/dd-finalize`. Use `AskUserQuestion` to ask whether the user runs Claude Code in auto mode, with **No, add skill permissions** (Recommended) and **Yes, auto mode** as options. If not, add `Skill(<name>)` and `Skill(<name> *)` to `permissions.allow` in `~/.claude/settings.json` for each installed Daily-Dev skill, keeping every other entry unchanged.

### Enable Task Tools

Daily-Dev workflow skills track their steps with `TaskCreate` and `TaskList`. Claude Code enables these tools by default only on Opus 4.7, Sonnet 4.6, Haiku 4.5, and earlier models, so newer models skip the task tracking that keeps nested pipelines on course. Set `CLAUDE_CODE_ENABLE_TODO_TOOLS` to `"1"` under `env` in `~/.claude/settings.json`, keeping every other entry unchanged:

```json
{
  "env": {
    "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"
  }
}
```

The setting takes effect in new sessions and is harmless on models that already have the tools.

### Initialize Config

Create or update `~/.daily-dev/config.json`:

```bash
mkdir -p ~/.daily-dev
```

Set:
- `repoMode` (top-level) to `"clone"`, `"fork"`, or `"source"` based on the user's choice
- `claude.excludeSkills` to the exclusion list
- `claude.linkSkills` to `true` if the user chose to link the skills
- `claude.lastUpdateHead` to the current HEAD: `git -C ~/.daily-dev/repo rev-parse HEAD`
- `claude.configVersion` to the highest version number in `~/.daily-dev/repo/claude/MIGRATION.md`

Preserve any existing config values (`repoMode`, `oracle`, `codex` if the Codex edition is also installed).

Example shape:

```json
{
  "repoMode": "clone",
  "claude": {
    "excludeSkills": [],
    "lastUpdateHead": "<HEAD>",
    "configVersion": 9
  }
}
```

### Install the Settings Resolver

Skills read their settings through the resolver `dd-config`, which both editions share. It has two copies. Skills run the project copy in a repository's `.daily-dev/bin/`, so that they keep working in a sandbox that reaches only the repository; each worktree gets its own. Skills never run a project copy that git tracks. The user copy in `~/.daily-dev/bin/` only restores the project copy: a skill that finds no project copy runs `~/.daily-dev/bin/dd-config bin sync`, which checks the user copy against its `SHA256SUMS` and copies it into the repository. Install the user copy, its schema, and its checksums; the copy is safe to repeat:

```bash
mkdir -p ~/.daily-dev/bin
cp ~/.daily-dev/repo/config/dd-config ~/.daily-dev/repo/config/config.schema.json ~/.daily-dev/repo/config/SHA256SUMS ~/.daily-dev/bin/
chmod +x ~/.daily-dev/bin/dd-config
```

The project copy must stay out of git, since anyone who can push could change a tracked one. The global gitignore entry in Step 2 covers it; a repository that tracks `.daily-dev/` ignores `.daily-dev/bin/` itself. `~/.daily-dev/bin/dd-config bin status`, run in a repository, checks both copies.

Settings are optional, and with none every skill keeps its built-in behavior. Personal defaults go in the `settings` object of `~/.daily-dev/config.json`, a team's in `.daily-dev.json` at a repository's root, and personal overrides for one repository in `.daily-dev/config.local.json`. The `/dd-config` skill shows, explains, and changes them.

## Step 2: Add `.daily-dev` to Global Gitignore

Some skills store project-level files in a `.daily-dev/` directory (specs, plans, improvements). Add it to the user's global gitignore to keep project repos clean:

First, check if the user has `core.excludesfile` configured:

```bash
git config --global core.excludesfile
```

- If set, append `.daily-dev/` to that file if it is not already present.
- If not set, use Git's standard XDG path:

```bash
mkdir -p ~/.config/git
grep -qxF '.daily-dev/' ~/.config/git/ignore 2>/dev/null || echo '.daily-dev/' >> ~/.config/git/ignore
```

Do not set `core.excludesfile` — the XDG path works automatically without it.

## Step 3: Install Prerequisites

### jq (Required)

The install, setup, and update commands read and write `~/.daily-dev/config.json` with `jq`. Without it, the install loop cannot read `excludeSkills` and silently installs every skill.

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

## Step 4: Configure Context Tracking

Daily-Dev workflows like `/dd-finalize` consume significant context. Knowing how much context is left prevents unexpected compaction mid-workflow.

Add this to `~/.claude/settings.json`:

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

## Step 5: Add CLAUDE.md Additions

Read [`ADDITIONS.md`](ADDITIONS.md) from `~/.daily-dev/repo/claude/` and add each `##` section to `~/.claude/CLAUDE.md` as a `#` section. Create the file if it doesn't exist.

These additions are kept in sync by `/dd-update-daily-dev` for future updates.

## Step 6: Secret Protection

Optional hooks and permission rules that keep the agent from reading, printing, or changing credentials. Everything is written to user-level files, so it covers every project.

- `dd-secret-guard.sh` (`PreToolUse`, shell): blocks full environment dumps, printing secret-looking variables, reading process environments, and HTTP requests with a secret variable in a header.
- `dd-secret-scrub.sh` (`PostToolUse`, shell and MCP tools): replaces known token formats, private keys, and secret-looking `KEY=value` lines and JSON fields with `[REDACTED]` in tool output before the agent reads it.
- [`presets/dd-security-baseline.json`](presets/dd-security-baseline.json): deny rules for credential stores (`~/.aws`, `~/.ssh`, `~/.kube`, registry tokens, and more), credential files (`.env` files, `*.pem`, `secrets/`, SSH keys, `credentials.json`, and more), and process environments.
- [`presets/dd-security-tripwires.json`](presets/dd-security-tripwires.json) (opinionated): deny rules for commands that mention production profiles or names, and for `ssh`, `scp`, and `sftp`. Expect false positives.

Before asking, tell the user the trade-offs: deny rules have no exceptions, so `.env.example` is blocked along with real `.env` files; shell rules match command text only, so they are a convenience rather than a security boundary; and the scrubber cannot redact secrets it does not recognize.

Use `AskUserQuestion` to ask which parts to enable, with **Hooks and baseline rules** (Recommended), **Hooks only**, and **Skip** as options. If the user chose the baseline rules, ask separately whether to add the tripwires, with **No** (Recommended) and **Yes** as options. If the user skips, set `claude.secretProtection` to `{"enabled": false}` in `~/.daily-dev/config.json` and continue with the next step.

1. Install the hook scripts. Updates overwrite them, so local edits are not kept:

   ```bash
   mkdir -p ~/.daily-dev/hooks/claude
   cp ~/.daily-dev/repo/claude/hooks/dd-*.sh ~/.daily-dev/hooks/claude/
   chmod +x ~/.daily-dev/hooks/claude/dd-*.sh
   ```

2. Register the hooks in `~/.claude/settings.json`, skipping any that are already registered:

   ```bash
   s=~/.claude/settings.json; [ -f "$s" ] || echo '{}' > "$s"
   jq --arg g "$HOME/.daily-dev/hooks/claude/dd-secret-guard.sh" --arg c "$HOME/.daily-dev/hooks/claude/dd-secret-scrub.sh" '
     def add(ev; m; cmd): .hooks[ev] = ((.hooks[ev] // []) | if any(.[]; any(.hooks[]?; .command == cmd)) then . else . + [{matcher: m, hooks: [{type: "command", command: cmd, timeout: 10}]}] end);
     add("PreToolUse"; "Bash"; $g) | add("PostToolUse"; "Bash|mcp__.*"; $c)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. Record the choice in `~/.daily-dev/config.json`, keeping any presets and managed rules from an earlier run:

   ```bash
   cfg=~/.daily-dev/config.json
   jq '.claude.secretProtection = ((.claude.secretProtection // {}) | .enabled = true | .presets //= [] | .managedDeny //= [])' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. For each enabled preset (`dd-security-baseline`, and `dd-security-tripwires` if chosen), add its deny rules to `permissions.deny`. Only the rules Daily-Dev added are recorded as managed, so rules the user already had stay theirs:

   ```bash
   preset=~/.daily-dev/repo/claude/presets/dd-security-baseline.json   # repeat for each enabled preset
   s=~/.claude/settings.json; cfg=~/.daily-dev/config.json
   new=$(jq -c --slurpfile p "$preset" '(.permissions.deny // []) as $have | [$p[0].deny[] | select(. as $r | $have | index($r) | not)]' "$s")
   jq --argjson n "$new" '.permissions.deny = ((.permissions.deny // []) + $n)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   jq --argjson n "$new" --arg name "$(jq -r .name "$preset")" '
     .claude.secretProtection.presets = (.claude.secretProtection.presets + [$name] | unique)
     | .claude.secretProtection.managedDeny = (.claude.secretProtection.managedDeny + $n | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

5. Tell the user the hooks and rules take effect in new sessions, and that `/dd-update-daily-dev` keeps them current.

## Step 7: Task Continuation

Two optional hooks that keep multi-step workflows going. Both rely on the task tools enabled in Step 1.

- `dd-task-continuation.sh` (`Stop`): when the agent ends its turn while the session's task list still has pending or in-progress tasks, the hook blocks the stop once and tells it to use the TaskList tool and continue, or to mark tasks that no longer apply as deleted, or to ask the user. It never blocks twice in a row, so it cannot loop.
- `dd-compact-reminder.sh` (`SessionStart`, after compaction): when the conversation has just been compacted and the task list still has open tasks, the hook adds them to the agent's context, so it continues the task list after the summary.

The hooks read the task files Claude Code keeps under `~/.claude/tasks/`. That layout is not a documented interface, so the hooks do nothing if it changes. A session with leftover tasks the user no longer cares about gets one extra reminder per turn until they are completed or deleted.

Use `AskUserQuestion` to ask whether to enable them, with **Enable** (Recommended) and **Skip** as options. If the user skips, set `claude.taskContinuation` to `{"enabled": false}` in `~/.daily-dev/config.json` and continue with the next step.

1. Install the hook scripts with the commands from Step 6, item 1.
2. Register the hooks in `~/.claude/settings.json`, skipping any that are already registered:

   ```bash
   s=~/.claude/settings.json; [ -f "$s" ] || echo '{}' > "$s"
   jq --arg t "$HOME/.daily-dev/hooks/claude/dd-task-continuation.sh" --arg r "$HOME/.daily-dev/hooks/claude/dd-compact-reminder.sh" '
     def add(ev; group; cmd): .hooks[ev] = ((.hooks[ev] // []) | if any(.[]; any(.hooks[]?; .command == cmd)) then . else . + [group + {hooks: [{type: "command", command: cmd, timeout: 10}]}] end);
     add("Stop"; {}; $t) | add("SessionStart"; {matcher: "compact"}; $r)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. Record the choice:

   ```bash
   cfg=~/.daily-dev/config.json
   jq '.claude.taskContinuation = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user the hooks take effect in new sessions.

## Step 8: Permission Presets

Optional permission rules that cut down on prompts for routine commands outside auto mode. They are written to `~/.claude/settings.json`, so they apply to every project.

- [`presets/dd-readonly.json`](presets/dd-readonly.json): allows read-only git inspection (`status`, `log`, `diff`, `show`, branch listing), `ls`, and `pwd`; asks before git commands that write an output file (`--output`), force-pushing, `git reset --hard`, and `git clean`.
- [`presets/dd-dev-tools.json`](presets/dd-dev-tools.json): allows test, lint, format, and type-check commands (`npm test`, `pnpm test`, `cargo test`/`check`/`clippy`/`fmt`, `pytest`, `ruff`, `mypy`); asks before `npm run`, `pnpm run`, `make`, and package installs.

Allowed test commands run project code without a prompt, so only enable `dd-dev-tools` for projects whose tests you trust. Deny rules, including the secret protection rules from Step 6, still take precedence over these allow rules. Codex has no equivalent: its exec-policy `allow` rules would also run the command outside the sandbox, and Codex already runs sandboxed commands without prompting.

Use `AskUserQuestion` to ask which presets to enable, with **Read-only only** (Recommended), **Read-only and dev tools**, and **Skip** as options. If the user skips, set `claude.permissionPresets` to `{"presets": []}` in `~/.daily-dev/config.json` and continue with the next step.

1. Record the choice, keeping presets and managed rules from an earlier run:

   ```bash
   cfg=~/.daily-dev/config.json
   jq '.claude.permissionPresets = ((.claude.permissionPresets // {}) | .presets //= [] | .managed //= {allow: [], ask: [], deny: []})' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

2. For each chosen preset, add its rules to `~/.claude/settings.json`. Only the rules Daily-Dev added are recorded as managed, so rules the user already had stay theirs:

   ```bash
   preset=~/.daily-dev/repo/claude/presets/dd-readonly.json   # repeat for each chosen preset
   s=~/.claude/settings.json; cfg=~/.daily-dev/config.json; [ -f "$s" ] || echo '{}' > "$s"
   for kind in allow ask deny; do
     new=$(jq -c --slurpfile p "$preset" --arg k "$kind" '(.permissions[$k] // []) as $have | [($p[0][$k] // [])[] | select(. as $r | $have | index($r) | not)]' "$s")
     jq --argjson n "$new" --arg k "$kind" '.permissions[$k] = ((.permissions[$k] // []) + $n)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
     jq --argjson n "$new" --arg k "$kind" '.claude.permissionPresets.managed[$k] = ((.claude.permissionPresets.managed[$k] // []) + $n | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   done
   jq --arg name "$(jq -r .name "$preset")" '.claude.permissionPresets.presets = (.claude.permissionPresets.presets + [$name] | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

3. Tell the user the rules take effect in new sessions, and that `/dd-update-daily-dev` keeps them current.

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

## Step 10: Quick Onboarding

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

Remove the Claude edition of Daily-Dev when the user asks for it. This is not part of setup's task list. Confirm the plan with `AskUserQuestion` before removing anything, and prefer the system trash (`gio trash` on Linux, `trash` on macOS where installed) over `rm -rf` so mistakes can be undone. Never touch the `.daily-dev/` folders inside the user's projects; they hold the user's plans and notes.

1. **Skills:** for each name in `~/.daily-dev/repo/claude/skills/`, remove `~/.claude/skills/<name>` (a folder, or a link that points into `~/.daily-dev/repo/claude/skills/`; leave a link that points elsewhere, since it is the user's own). Before removing a copied folder, compare it with the repo (`diff -rq`) and ask about any skill the user customized.
2. **Hooks:** remove every hook registration that points into `~/.daily-dev/hooks/claude/`, dropping groups and events that end up empty, then remove that folder:

   ```bash
   s=~/.claude/settings.json
   jq --arg p "$HOME/.daily-dev/hooks/claude/" 'if .hooks then .hooks |= (map_values(map(.hooks |= map(select((.command // "") | startswith($p) | not))) | map(select(.hooks | length > 0))) | with_entries(select(.value | length > 0))) else . end' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

3. **Managed permission rules:** remove the rules Daily-Dev recorded as managed, and only those:

   ```bash
   s=~/.claude/settings.json; cfg=~/.daily-dev/config.json
   jq --slurpfile c "$cfg" '
     ($c[0].claude.secretProtection.managedDeny // []) as $sd | ($c[0].claude.permissionPresets.managed // {}) as $pm
     | def drop(k; managed): if .permissions[k] then .permissions[k] |= map(select(. as $r | managed | index($r) | not)) else . end;
     drop("deny"; $sd + ($pm.deny // [])) | drop("allow"; $pm.allow // []) | drop("ask"; $pm.ask // [])' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   ```

4. **Instructions:** remove the `~/.claude/CLAUDE.md` sections whose headings match the `##` sections of `~/.daily-dev/repo/claude/ADDITIONS.md`, after showing them to the user.
5. **Shared settings:** ask before removing `env.CLAUDE_CODE_ENABLE_TODO_TOOLS` and the `Skill(dd-...)` entries in `permissions.allow`; other tools may rely on the first.
6. **Daily-Dev home:** if `~/.daily-dev/config.json` still has a `codex` object, the Codex edition is installed: remove only the `claude` object from the config, and keep `~/.daily-dev/bin` and the `settings` object, which both editions share. Otherwise ask whether to remove `~/.daily-dev` entirely (the local repo, config, and backups).
7. Tell the user what was removed, and that the `.daily-dev` entry in the global gitignore was left in place because project folders may still exist.

