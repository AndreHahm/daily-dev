---
name: dd-onboard
description: "Developer onboarding guide that composes architecture mapping, tooling review, and agentic setup review with setup, troubleshooting, and next-steps agents to produce a comprehensive guide at .daily-dev/onboarding.md and .daily-dev/onboarding.html. Use when the user asks to \"onboard me\", \"onboard to this project\", \"generate onboarding guide\", \"new developer guide\", \"how do I get started\", or \"help me ramp up\"."
---

# Onboard

Developer onboarding pipeline. Composes `/dd-map-codebase`, `/dd-review-tooling`, and `/dd-review-agentic-setup` with inline agents, then synthesizes everything into `<artifacts>/onboarding.md` and, unless settings choose Markdown only, `<artifacts>/onboarding.html`. Analysis-only.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `TaskCreate` to create a task for each phase:

1. Launch all agents
2. Synthesize and generate markdown report
3. Generate HTML report

## Step 1: Launch All Agents

Before launching any subagent, read the subagent settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so.

Use the Agent tool to launch all 6 agents below in a single assistant message so they run concurrently. Each Agent call uses the subagent `model` and `effort` from the settings and does not set `run_in_background`. Each Composed Skills agent invokes its assigned skill via the Skill tool; each Inline Agent follows its exploration brief directly.

### Composed Skills

Launch one Agent tool call per row. Each agent's prompt instructs it to invoke its assigned skill via the Skill tool.

| Skill | Onboarding role |
|---|---|
| `/dd-map-codebase` | Architecture understanding: structure, tech stack, entry points, patterns, data flow, dependencies, testing |
| `/dd-review-tooling` | Development workflow: linters, formatters, pre-commit hooks, test runners, CI/CD |
| `/dd-review-agentic-setup` | Agentic coding: CLAUDE.md, AGENTS.md, the team playbook, skills, MCP servers, hooks, permissions, cross-tool compatibility |

### Inline Agents

Launch one Agent tool call each with the exploration brief below.

| Agent | Exploration Brief |
|---|---|
| Prerequisites and Setup | Read README.md, CONTRIBUTING.md, and package manager configs (package.json, Gemfile, Cargo.toml, go.mod, pyproject.toml, Package.swift, etc.). Extract: required language runtimes and versions, system dependencies, environment variables, database or service requirements, first-time setup steps (install, build, run, seed), and any bootstrap or setup scripts. Also produce a verification checklist for the reader that lists the project's own commands for checking each required tool's version against the documented requirement, building the app, and running the test suite. Do not run the build or the tests; only list the commands. |
| Troubleshooting | Search for troubleshooting content in README.md, TROUBLESHOOTING.md, docs/ directory, FAQ files, and GitHub Discussions/Wiki if accessible. Extract common errors, known quirks, platform-specific gotchas, and debugging tips. If no troubleshooting docs exist, report that. Include a short checklist of the setup failure classes that apply to this project and how to diagnose each, for example a port already in use, missing environment variables, a wrong runtime version, or missing system dependencies. |
| Next Steps | Run `gh issue list --state open --json number,title,url,reactionGroups,comments,labels --limit 50`. Identify: (1) issues labeled `good-first-issue` or `good first issue`, (2) top 5 issues by engagement score (sum of reactions weighted 2x for thumbs-up, plus comment count). If `gh` is not available or not in a GitHub repo, skip and note that. |

Each agent writes its findings as structured markdown.

## Step 2: Synthesize and Generate Markdown Report

After all agents complete:

1. Read all agent reports. Check if `<artifacts>/threat-model.md` exists; if so, read it for the Security Considerations section. When `<artifacts>/playbook/PLAYBOOK.md` exists, read it and each rule file its rules table lists for the Team Rules section, skipping retired files and rules.
2. Reframe review skill outputs as documentation. `/dd-review-tooling` findings become "Development Workflow" (what tools are used and how to run them). `/dd-review-agentic-setup` findings become "AI-Assisted Development" (what's set up and how to use it). Focus on what exists, not what's missing. Strip severity labels, findings numbering, and gap framing from review skill outputs. Present detected tools and configurations as project conventions the new developer should know.
3. Write a brief welcome summary (3-5 sentences) capturing what the project is, who it's for, and the fastest path to a first contribution.
4. Write `<artifacts>/onboarding.md` using the report template. Output the welcome summary as text before writing the file.

### Report Template

```markdown
# Onboarding Guide

**Date:** <date>
**Project:** <project name>

## Welcome

<3-5 sentences: what this project is, who it's for, fastest path to a first contribution>

## Prerequisites and Setup

<from Prerequisites and Setup agent: language runtimes, dependencies, first-time setup steps, build/run commands, and a verification checklist (tool versions, build, tests)>

## Architecture Overview

<from /dd-map-codebase: condensed executive summary and key structural insights — not the full report, which lives at <artifacts>/codebase-map.md>

## Development Workflow

<from /dd-review-tooling: reframed as "how to develop" — what linters/formatters to run, how to test, pre-commit hooks, CI/CD pipeline>

## AI-Assisted Development

<from /dd-review-agentic-setup: reframed as "how to use AI coding tools" — what CLAUDE.md/AGENTS.md cover, installed skills, MCP servers, cross-tool compatibility>

## Team Rules

<from <artifacts>/playbook/ if present: for `common` and each stage (plan, implement, test, review, ship), its rule files' summaries and its active `must` rules by ID and title, plus the enabled sections; note that `proposed` rules are advice and that agents load these rules per stage from <artifacts>/playbook/PLAYBOOK.md — or omit this section if no playbook exists>

## Security Considerations

<from <artifacts>/threat-model.md if present: key trust boundaries, security-sensitive areas, and what to be careful with — or omit this section if no threat model exists>

## Troubleshooting

<from Troubleshooting agent: common errors, known quirks, debugging tips (or "no troubleshooting docs found"), and the setup failure checklist>

## Next Steps

<from Next Steps agent: good-first-issue issues, top-engaged issues, or "no GitHub issues found">
```

## Step 3: Generate HTML Report

Read the report format first: run `.daily-dev/bin/dd-config get reports.onboard.format reports.format` from the repository root, using `reports.onboard.format` (default unset) and `reports.format` (default unset). The first one set is the format; with neither set it is `both`. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When the format is `md`, say that settings skipped the HTML report and mark this task deleted with `TaskUpdate`; the Markdown report is the result. Otherwise continue below.

Convert the markdown report into a styled, interactive HTML page.

1. Run the `/dd-frontend-design` skill to load design principles.
2. Read `<artifacts>/onboarding.md` for the full report content.
3. Write a self-contained `<artifacts>/onboarding.html` (single file, no external dependencies beyond Google Fonts) that presents the onboarding guide with:
   - Welcome section as a prominent header card
   - Sticky navigation between sections
   - Collapsible sections for Architecture Overview and Development Workflow
   - File and directory references as styled inline code
   - GitHub issue links as clickable cards with engagement indicators
   - Entrance animations and hover states
   - Print-friendly styles via `@media print`
   - Responsive layout for mobile

## Rules

- If any skill or agent fails, proceed with the remaining results and note the failure in the report.
- The `/dd-map-codebase` skill produces its own full report at `<artifacts>/codebase-map.md`. The onboarding guide includes a condensed summary and links to the full report.
- Reframe review findings as documentation. The onboarding guide describes what exists and how to use it. Gaps from review skills can appear as brief recommendations, not as a findings list.
- Does not modify source code, stage files, or commit.
