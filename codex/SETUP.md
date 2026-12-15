# Codex Setup Guide

Walk the user through setting up the Codex edition of Daily-Dev step by step. Ask before changing user-level configuration.

## Task Tracking

Track these setup phases with `update_plan`:

1. Install Daily-Dev Codex skills
2. Add `.daily-dev` to global gitignore
3. Install prerequisites
4. Enable structured user input in Default mode
5. Raise concurrent subagent limit
6. Add AGENTS.md additions
7. Secret protection
8. Task continuation
9. Oracle setup
10. Quick onboarding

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

### Excluded Skills

Read `~/.daily-dev/config.json` and check for a `codex.excludeSkills` array. If it exists, those skills should be excluded from installation. Example config:

```json
{
  "codex": {
    "excludeSkills": ["dd-consult-oracle"]
  }
}
```

For clone mode, add `dd-contribute-daily-dev` to `codex.excludeSkills` since it requires a fork or source access.

### Install Skills

Install Codex skills into `~/.agents/skills`, skipping any in `codex.excludeSkills`:

The loop reads the exclusion list with `jq`. Check `jq --version` first; if it is missing, install it now (see the jq entry in Step 3), because without it the loop installs every skill.

```bash
mkdir -p ~/.agents/skills
exclude=$(jq -r '.codex.excludeSkills // [] | .[]' ~/.daily-dev/config.json 2>/dev/null)
for skill in ~/.daily-dev/repo/codex/skills/*; do
  [ -d "$skill" ] || continue
  name=$(basename "$skill")
  echo "$exclude" | grep -qxF "$name" && continue
  # A link here is the user's own (or an earlier link-mode install); cp would write into its target.
  [ -L ~/.agents/skills/"$name" ] && { echo "kept existing link: $name"; continue; }
  cp -R "$skill" ~/.agents/skills/
done
```

Many skills depend on each other, so installing only a subset can leave gaps in pipelines like `$dd-finalize`.

**Maintainers (fork or source mode):** to work on Daily-Dev itself, link the skills instead of copying them, so edits in `~/.daily-dev/repo` take effect in the next session without an update. Ask the user whether to **Copy** (Recommended) or **Link**. For **Link**, first clear any copies from an earlier install (real folders only; the loop keeps existing links), because `ln` would otherwise create the link inside the existing folder: compare each copied skill with the repo (`diff -rq`), ask about any skill the user customized, and move the copies to the system trash. Then run the loop above with `ln -sfn "$skill" ~/.agents/skills/"$name"` in place of the `cp` line, and set `codex.linkSkills` to `true` in `~/.daily-dev/config.json` (Initialize Config below). Linked skills cannot carry local customizations apart from the repo's own working tree.

Verify installation by confirming the skill directories exist in `~/.agents/skills/`.

### Enable the Plan Tool

Daily-Dev workflow skills track their steps with `update_plan`. Since Codex 0.152.0 the tool is off by default, so without this setting the skills lose the task tracking that keeps nested pipelines on course. Enable it in `~/.codex/config.toml`. If the setting already exists, either in a `[tools.update_plan]` table or as `update_plan` under `[tools]`, set `enabled = true` there; otherwise append the table at the end of the file. Keep every other setting unchanged:

```toml
[tools.update_plan]
enabled = true
```

The setting takes effect in new sessions.

### Initialize Config

Create or update `~/.daily-dev/config.json`:

```bash
mkdir -p ~/.daily-dev
```

Set:

- `repoMode` (top-level) to `"clone"`, `"fork"`, or `"source"` based on the user's choice
- `codex.excludeSkills` to any excluded Codex skill names
- `codex.linkSkills` to `true` if the user chose to link the skills
- `codex.lastUpdateHead` to the current HEAD: `git -C ~/.daily-dev/repo rev-parse HEAD`
- `codex.configVersion` to the highest version number in `~/.daily-dev/repo/codex/MIGRATION.md`

Preserve any existing config values (`repoMode`, `oracle`, `claude` if the Claude edition is also installed).

Example shape:

```json
{
  "repoMode": "clone",
  "codex": {
    "excludeSkills": [],
    "lastUpdateHead": "<HEAD>",
    "configVersion": 5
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

Settings are optional, and with none every skill keeps its built-in behavior. Personal defaults go in the `settings` object of `~/.daily-dev/config.json`, a team's in `.daily-dev.json` at a repository's root, and personal overrides for one repository in `.daily-dev/config.local.json`. The `$dd-config` skill shows, explains, and changes them.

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

Ask the user whether to enable it. If yes, add `default_mode_request_user_input = true` under `[features]` in `~/.codex/config.toml` (create the section if it doesn't exist; preserve existing keys).

The flag is experimental upstream and off by default. Revisit this step if Codex stabilizes, renames, or default-enables it.

## Step 5: Raise Concurrent Subagent Limit

Codex caps concurrent subagents at `agents.max_threads`, which defaults to 6. Several Daily-Dev skills fan out into more parallel agents than that, and Codex errors with `AgentLimitReached` when the cap is hit — slow and noisy under the default.

Ask the user whether to raise it. If yes, add the following under `[agents]` in `~/.codex/config.toml` (create the section if it doesn't exist; preserve existing keys):

```toml
[agents]
max_threads = 16
```

The Codex hard ceiling is 64. Per OpenAI ([issue #11965](https://github.com/openai/codex/issues/11965)), values significantly above 6 may occasionally trigger 429 rate-limit errors from the API. 16 is a comfortable headroom for Daily-Dev's largest fan-outs; users who hit 429s can dial it down (e.g., to 12 or 10).

This setting cannot be combined with `[features.multi_agent_v2]` — Codex rejects the config at startup if both are present.

## Step 6: Add AGENTS.md Additions

Read [`ADDITIONS.md`](ADDITIONS.md) from `~/.daily-dev/repo/codex/` and add the sections to the user's Codex instructions. Ask the user which target to use: user-global (recommended, applies to every project), project-local, or both.

- **User-global setup:** append to `~/.codex/AGENTS.md` (create the file if missing). This is the global instruction file Codex loads regardless of project.
- **Project-local setup:** append to the repository's root `AGENTS.md`. Codex walks from the project root down to the current working directory and merges every `AGENTS.md` it finds along the way.

Codex caps the combined instruction set at `project_doc_max_bytes` (32 KiB by default), so keep the additions focused. `AGENTS.override.md` at any level *replaces* the `AGENTS.md` at that level — do not introduce one as a workaround for merge friction.

Do not overwrite existing user instructions. Merge by section heading.

## Step 7: Secret Protection

Optional hooks that keep the agent from printing credentials. They are written to the user-level `~/.codex/hooks.json`, so they cover every project.

- `dd-secret-guard.sh` (`PreToolUse`, shell): blocks full environment dumps, printing secret-looking variables, reading process environments, and HTTP requests with a secret variable in a header.
- `dd-secret-scrub.sh` (`PreToolUse`, shell): rewrites commands likely to print credentials (environment listings, `.env` files, credential stores, `curl`, `wget`) so that known token formats, private keys, and secret-looking `KEY=value` lines in their output become `[REDACTED]`. The command still runs inside Codex's sandbox. Codex accepts a rewritten command only when the hook marks it as allowed, and it does not document whether that also skips an approval prompt the original command would have triggered.

Codex cannot replace MCP tool output from a hook, so MCP results are not scrubbed, and Codex has no static deny list like Claude Code's permission rules; its sandbox modes cover that ground. The scrubber cannot redact secrets it does not recognize.

Ask the user whether to enable the hooks, with **Enable** (Recommended) and **Skip** as options. If the user skips, set `codex.secretProtection` to `{"enabled": false}` in `~/.daily-dev/config.json` and continue with the next step.

1. Install the hook scripts. Updates overwrite them, so local edits are not kept:

   ```bash
   mkdir -p ~/.daily-dev/hooks/codex
   cp ~/.daily-dev/repo/codex/hooks/dd-*.sh ~/.daily-dev/hooks/codex/
   chmod +x ~/.daily-dev/hooks/codex/dd-*.sh
   ```

2. Register the hooks in `~/.codex/hooks.json`, skipping any that are already registered:

   ```bash
   h=~/.codex/hooks.json; [ -f "$h" ] || echo '{"hooks": {}}' > "$h"
   jq --arg g "$HOME/.daily-dev/hooks/codex/dd-secret-guard.sh" --arg c "$HOME/.daily-dev/hooks/codex/dd-secret-scrub.sh" '
     def add(ev; m; cmd): .hooks[ev] = ((.hooks[ev] // []) | if any(.[]; any(.hooks[]?; .command == cmd)) then . else . + [{matcher: m, hooks: [{type: "command", command: cmd, timeout: 10}]}] end);
     add("PreToolUse"; "^Bash$"; $g) | add("PreToolUse"; "^Bash$"; $c)' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. Record the choice in `~/.daily-dev/config.json`:

   ```bash
   cfg=~/.daily-dev/config.json
   jq '.codex.secretProtection = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user that Codex skips new hooks until they are trusted: in the next Codex session, open `/hooks` and trust `dd-secret-guard.sh` and `dd-secret-scrub.sh`. Until then they do nothing. `$dd-update-daily-dev` keeps them current.

## Step 8: Task Continuation

An optional hook that keeps multi-step workflows going after Codex compacts the conversation. `dd-compact-reminder.sh` runs as a `SessionStart` hook with the matcher `compact`, right after a compaction, and adds a reminder to the agent's context: if it was working through a multi-step workflow, restore the remaining steps with `update_plan` from the summary and continue. Codex keeps no plan state a hook can read, so the reminder is the same after every compaction.

Ask the user whether to enable it, with **Enable** (Recommended) and **Skip** as options. If the user skips, set `codex.taskContinuation` to `{"enabled": false}` in `~/.daily-dev/config.json` and continue with the next step.

1. Install the hook scripts with the commands from Step 7, item 1.
2. Register the hook in `~/.codex/hooks.json`, unless it is already registered:

   ```bash
   h=~/.codex/hooks.json; [ -f "$h" ] || echo '{"hooks": {}}' > "$h"
   jq --arg r "$HOME/.daily-dev/hooks/codex/dd-compact-reminder.sh" '
     .hooks.SessionStart = ((.hooks.SessionStart // []) | if any(.[]; any(.hooks[]?; .command == $r)) then . else . + [{matcher: "compact", hooks: [{type: "command", command: $r, timeout: 10}]}] end)' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. Record the choice:

   ```bash
   cfg=~/.daily-dev/config.json
   jq '.codex.taskContinuation = {enabled: true}' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   ```

4. Tell the user that Codex skips new hooks until they are trusted: in the next Codex session, open `/hooks` and trust `dd-compact-reminder.sh`. `$dd-update-daily-dev` keeps it current.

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

## Step 10: Quick Onboarding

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

Remove the Codex edition of Daily-Dev when the user asks for it. This is not part of setup's plan. Confirm the plan with the user before removing anything, and prefer the system trash (`gio trash` on Linux, `trash` on macOS where installed) over `rm -rf` so mistakes can be undone. Never touch the `.daily-dev/` folders inside the user's projects; they hold the user's plans and notes.

1. **Skills:** for each name in `~/.daily-dev/repo/codex/skills/`, remove `~/.agents/skills/<name>` (a folder, or a link that points into `~/.daily-dev/repo/codex/skills/`; leave a link that points elsewhere, since it is the user's own). Before removing a copied folder, compare it with the repo (`diff -rq`) and ask about any skill the user customized.
2. **Hooks:** remove every hook registration in `~/.codex/hooks.json` that points into `~/.daily-dev/hooks/codex/`, dropping groups and events that end up empty, then remove that folder:

   ```bash
   h=~/.codex/hooks.json
   jq --arg p "$HOME/.daily-dev/hooks/codex/" 'if .hooks then .hooks |= (map_values(map(.hooks |= map(select((.command // "") | startswith($p) | not))) | map(select(.hooks | length > 0))) | with_entries(select(.value | length > 0))) else . end' "$h" > "$h.dd-tmp" && mv "$h.dd-tmp" "$h"
   ```

3. **Instructions:** remove the sections of `~/.codex/AGENTS.md`, or the project `AGENTS.md` the user chose in Step 6, that match `~/.daily-dev/repo/codex/ADDITIONS.md`, after showing them to the user.
4. **Codex settings:** ask before removing the settings from Steps 1, 4, and 5 in `~/.codex/config.toml` (`tools.update_plan.enabled`, `default_mode_request_user_input`, `agents.max_threads`); other workflows may rely on them. Leave `hooks.state` entries alone; Codex ignores entries for hooks that no longer exist.
5. **Daily-Dev home:** if `~/.daily-dev/config.json` still has a `claude` object, the Claude edition is installed: remove only the `codex` object from the config, and keep `~/.daily-dev/bin` and the `settings` object, which both editions share. Otherwise ask whether to remove `~/.daily-dev` entirely (the local repo, config, and backups).
6. Tell the user what was removed, and that the `.daily-dev` entry in the global gitignore was left in place because project folders may still exist.

