---
name: dd-review-agentic-setup
description: "Detect agentic coding infrastructure in a project: CLAUDE.md, AGENTS.md, the team playbook, installed skills, MCP servers, hooks, permission rules, and cross-tool compatibility (Claude Code and Codex CLI). Returns structured findings about agentic readiness without applying changes. Use when the user asks to \"review agentic setup\", \"check agentic setup\", \"agentic readiness\", \"is this project set up for AI coding\", or \"review AI coding setup\"."
---

# Review Agentic Setup

Detect agentic coding infrastructure and flag gaps across Claude Code and Codex CLI conventions. Analysis only. Does not install or configure anything.

Durable files this skill reads live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line.

## Scope

Agentic setup review always operates at the project level. Scope parameters (diff commands, file lists) are accepted but ignored.

When called standalone, use the git repository root as the project root (fall back to the current working directory if not in a git repo).

## Step 1: Detect Infrastructure

Search for agentic coding configuration in the project. Classify findings into six categories:

### Agent Instructions

| File | Read by | What to check |
|---|---|---|
| `CLAUDE.md` (project root) | Claude Code | Exists? Sections present (project structure, conventions, build commands, rules)? |
| `CLAUDE.md` (subdirectories) | Claude Code | Any nested CLAUDE.md files for sub-module guidance? |
| `AGENTS.md` (root and subdirectories) | Codex | Exists? Content areas (setup, conventions, testing, architecture)? |
| `AGENTS.override.md` | Codex | Exists? Overrides AGENTS.md at the same directory level. |
| `README.md` | Both | Mentions AI-assisted development, agent workflows, or prompting guidance? |
| `<artifacts>/playbook/PLAYBOOK.md` | Both | Exists? Which stages have rule files? Does each root instruction file point to it? |

Read each file that exists and summarize its coverage areas. Note which tools can use it.

Claude Code does not read AGENTS.md directly. Projects share instructions across both tools by:

- **Import**: CLAUDE.md includes `@AGENTS.md` to pull in shared content
- **Symlink**: `CLAUDE.md` symlinked to `AGENTS.md` (or vice versa) so both tools read the same file

Check for both patterns when the project has agent instruction files.

When the playbook exists, check the root `CLAUDE.md` and `AGENTS.md` for its `## Playbook` section, which names the playbook's folder and tells agents to read its `PLAYBOOK.md` and follow the loading section before each stage; in `CLAUDE.md` the section also ends with the import line `@<playbook>/PLAYBOOK.md`, with `<playbook>` the playbook's folder from the repository root. When `CLAUDE.md` is a link to `AGENTS.md`, one section with the import serves both. A pointer that names a folder other than the playbook's is stale.

### Installed Skills

Check both skill locations. For each skill directory, read the SKILL.md frontmatter to extract `name` and `description`. Group skills by type:

| Location | Used by |
|---|---|
| `.claude/skills/` | Claude Code |
| `.agents/skills/` | Codex |

Skill types:

- **Analysis** — review, audit, or inspection skills
- **Workflow** — multi-step process skills
- **Pipeline** — skills that compose other skills
- **Utility** — formatting, staging, committing, or other focused tools

Both tools use the same SKILL.md format (YAML frontmatter with `name` and `description`). Projects can symlink one location to the other (e.g., `.agents/skills/` → `.claude/skills/`) to share skills across both tools. Check for symlinks.

### MCP Servers

| File | Used by | What to check |
|---|---|---|
| `.mcp.json` (project root) | Claude Code | Configured MCP servers with their types (stdio, http) |
| `.claude/settings.json` | Claude Code | MCP server entries in project settings |
| `.claude/settings.local.json` | Claude Code | MCP server entries in local settings (gitignored) |
| `.codex/config.toml` (`[mcp_servers]`) | Codex | MCP server entries in project config |

List each detected server by name, type, and which tool configuration it belongs to.

### Hooks

| File | Used by | What to check |
|---|---|---|
| `.claude/settings.json` | Claude Code | Hook configurations (PreToolUse, PostToolUse, etc.) |
| `.claude/settings.local.json` | Claude Code | Hook configurations in local settings (gitignored) |
| `.codex/hooks.json` | Codex | Hook configurations (PreToolUse, PostToolUse, etc.) |

List each detected hook with its trigger event, command, and which tool configuration it belongs to.

### Permissions

| File | Used by | What to check |
|---|---|---|
| `.claude/settings.json` | Claude Code | Shared `permissions.allow`, `ask`, and `deny` rules |
| `.claude/settings.local.json` | Claude Code | Personal permission rules (gitignored) |
| `.codex/config.toml` | Codex | `approval_policy` and `sandbox_mode` for the project (Codex loads project config only for trusted projects) |

List the rules in each file. For `.claude/settings.local.json`, note which allow rules are reusable by every contributor: rules for the project's own build, test, and lint commands, or for local read-only tools, whose full text you have checked and found free of absolute or home paths, user names, hosts, URLs, environment variables, and values that look like secrets. Rules that deploy, publish, reach the network, delete data, or read personal data are never reusable. When in doubt, treat a rule as personal.

### Documentation References

Search CLAUDE.md and AGENTS.md content for file paths, URLs, or section headings that reference documentation. Also check the project root for:

| File or directory | What it indicates |
|---|---|
| `docs/` directory | Project documentation |
| `CONTRIBUTING.md` | Contributing guidelines |
| `TROUBLESHOOTING.md` | Known issues and fixes |
| `ARCHITECTURE.md` | Architecture or design docs |
| API docs or schema files referenced in agent instructions | API reference material |

## Step 2: Analyze Gaps and Compatibility

For each category, assess agentic readiness:

- **Present and configured** — infrastructure detected with meaningful content
- **Partially configured** — file exists but content is minimal or boilerplate
- **Missing** — no infrastructure detected for this category

Gap analysis considers the project's complexity. A single-file script doesn't need installed skills. A multi-module application benefits from CLAUDE.md with build commands and architecture notes.

### Cross-Tool Compatibility

After detection, assess which agentic tools the project supports:

| Signal | Compatibility |
|---|---|
| Has `AGENTS.md` but no `CLAUDE.md` | Codex-ready only. Claude Code does not read AGENTS.md. |
| Has `CLAUDE.md` but no `AGENTS.md` | Claude Code-ready only. Codex does not read CLAUDE.md. |
| Has both, but CLAUDE.md lacks `@AGENTS.md` import | Both files exist but instructions are siloed. Claude Code misses AGENTS.md content. |
| Has both, and CLAUDE.md imports `@AGENTS.md` | Both tools supported. Shared instructions with tool-specific additions. |
| Instruction files are symlinked | Both tools supported. Identical instructions. |
| Has `.claude/skills/` but no `.agents/skills/` | Skills available to Claude Code only. |
| Has `.agents/skills/` but no `.claude/skills/` | Skills available to Codex only. |
| Skill directories are symlinked | Both tools supported. Shared skill set. |
| MCP configured in one tool's config only | MCP servers available to that tool only. |
| Has a playbook, but `AGENTS.md` is missing or lacks its pointer | Codex never learns the team's stage rules. Cross-tool gap. |
| Has a playbook, but `CLAUDE.md` lacks its pointer or import | Claude Code does not load the playbook index at the start of a session. |
| Has a playbook, and both files point to it | Both tools follow the team's stage rules. |

### Permission Promotion

Reusable allow rules that exist only in `.claude/settings.local.json` make every contributor approve the same safe commands again. Flag them as one finding that lists the rules to move into the shared `.claude/settings.json`. Propose only rules that meet every reusability criterion above, never a broad wildcard such as `Bash(*)`. Promotion covers `allow` rules only; `ask` and `deny` rules are out of its scope.

Flag any compatibility gaps as findings. A project that invests in one tool's config but not the other has a portability gap that may matter for teams using both.

Present the findings in the output format below.

Then update or check the active plan and proceed to any remaining task.

## Output Format

Return findings as a numbered list. For each finding:

```
### [P<N>] <title (imperative, <=80 chars)>

**Category:** <Agent Instructions | Installed Skills | MCP Servers | Hooks | Permissions | Documentation References | Compatibility>

<one paragraph: what is missing or underdeveloped and why it matters for agentic workflows>
```

After all findings, add:

```
## Agentic Setup Summary

| Category | Status | Details |
|---|---|---|
| Agent Instructions | <Present/Partial/Missing> | <detected files or "—"> |
| Installed Skills | <Present/Partial/Missing> | <N skills or "—"> |
| MCP Servers | <Present/Partial/Missing> | <detected servers or "—"> |
| Hooks | <Present/Partial/Missing> | <detected hooks or "—"> |
| Permissions | <Present/Partial/Missing> | <rule counts per file or "—"> |
| Documentation References | <Present/Partial/Missing> | <referenced docs or "—"> |

## Tool Support

| Tool | Supported | Key config |
|---|---|---|
| Claude Code | <Yes/Partial/No> | <detected Claude Code files> |
| Codex CLI | <Yes/Partial/No> | <detected Codex files> |

## Overall Verdict

**Agentic readiness:** <well-equipped | gaps found | not configured>

<1-3 sentence summary>
```

If all categories are adequately covered, report that and highlight what the project does well.

## Priority Levels

- **P0** — No agent instruction files (CLAUDE.md, AGENTS.md) in a project with meaningful source code
- **P1** — CLAUDE.md exists but missing build/test commands or project structure
- **P2** — No installed skills, agent instructions don't reference available documentation, or a root instruction file without a current pointer to the playbook
- **P3** — No MCP servers, no hooks, reusable permission rules kept only in local settings, or minor coverage gaps
