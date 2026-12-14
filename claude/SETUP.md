# Setup Guide

Walk the user through setting up Daily-Dev step by step. Use `AskUserQuestion` to confirm each step before proceeding.

## Task Tracking

At the start, use `TaskCreate` to create a task for each step:

1. Install Daily-Dev skills
2. Add `.daily-dev` to global gitignore
3. Install prerequisites
4. Configure context tracking
5. Add CLAUDE.md additions
6. Oracle setup
7. Quick onboarding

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
  cp -R "$skill" ~/.claude/skills/
done
```

Many skills depend on each other, so installing only a subset will leave gaps in pipelines like `/dd-finalize`.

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
    "configVersion": 6
  }
}
```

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

## Step 6: Oracle Setup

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

## Step 7: Quick Onboarding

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
