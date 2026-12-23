---
name: dd-swot-analysis
description: "Evidence-based SWOT analysis of a codebase across eight dimensions (setup and configuration, architecture, coding, automation and deployment, security, testing, documentation, best practices), run as parallel dimension agents and written to .daily-dev/swot.md. Optionally compares the codebase against a user-supplied baseline (standard, checklist, or target architecture) and adds a gap section. Analysis-only. Use when the user asks for a \"SWOT analysis\", \"strengths and weaknesses of this codebase\", to \"analyze this repo's strengths\", or a \"gap analysis against <baseline>\"."
---

# SWOT Analysis

Evidence-based SWOT analysis of a codebase. Fans out one agent per dimension, optionally adds a gap analysis against a baseline, and writes `<artifacts>/swot.md`. Analysis-only: reports findings and does not change code.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `update_plan` to track each phase:

1. Scope and baseline
2. Launch analysis agents
3. Synthesize and write report
4. Generate HTML report

## Step 1: Scope and Baseline

The invocation input (the text after the skill name, from the user or a calling skill) may carry paths to analyze, a baseline, and focus areas. Treat an input as the baseline when the user names it as one ("against", "compared to", "baseline"); treat other paths as scope.

**Scope:**

- If the invocation input specifies paths, use those directly (skip the question).
- If you are a sub-agent and no paths were passed, analyze the entire codebase without asking: `request_user_input` is not available to sub-agents.
- Otherwise, use `request_user_input` to confirm scope:
  - **Entire codebase** — analyze everything
  - **Specific paths** — user provides directories or file patterns

Once scope is determined, glob for files in the selected scope. Exclude generated and vendored directories (`node_modules/`, `dist/`, `build/`, `vendor/`, `__pycache__/`, `.build/`, `DerivedData/`, `target/`, `.tox/`, and others appropriate to the project). Build a file manifest grouped by top-level directory. Include configuration, CI, and documentation files alongside source: several dimensions depend on them.

**Baseline:** A baseline is an expected target state the user supplies: a standard, checklist, requirements document, architecture decision, or target architecture, given inline or as a path. Look for one in the invocation input and the conversation; do not prompt for one. When a baseline exists, read it in full. When the user named a baseline that cannot be found, record that in the report's scope section and continue without the gap analysis.

**Focus areas:** Record any focus areas or constraints the user gave. Pass them to every agent.

## Step 2: Launch Analysis Agents

Before spawning any sub-agent, read the sub-agent settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this skill passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so.

Determine the agent count first: 8 dimension agents, plus 1 gap agent when Step 1 found a baseline (9 total).

Spawn all Codex sub-agents below in parallel with `spawn_agent` (with the sub-agent settings), then collect their reports with `wait_agent`. State the count before spawning. If the count exceeds the configured `agents.max_threads`, spawn up to the cap, and spawn the rest as agents finish (and, in v1, are closed). Judge each agent by what `wait_agent` returned: a final status with its report, or a terminal error, means collected; an empty status after a timeout means it is still running, so call `wait_agent` again on every target not yet collected. A finished agent holds its slot until closed, so close it with `close_agent`, when that tool is available, once its report is collected and before spawning into that slot.

If you are a sub-agent, do not spawn agents: under Codex's default `agents.max_depth` of 1, a sub-agent cannot spawn its own. Instead, read both reference files below and work through the 8 dimensions yourself, one at a time, using the same manifest and exploration briefs, then the gap analysis when a baseline exists. Keep each dimension's findings separate for Step 3.

**Dimension agents (8).** Each prompt includes the file manifest, the dimension name and exploration brief from the table below, any focus areas, and an instruction to read the absolute path of [references/dimension-analyst.md](references/dimension-analyst.md) in this skill's directory for quadrant definitions, evidence rules, and output format before exploring. Sub-agents explore adaptively: deeper where complexity warrants it, high-level where things are straightforward.

| # | Dimension | Exploration Brief |
|---|---|---|
| 1 | Setup and configuration | How a fresh contributor gets running: install and bootstrap steps, toolchain and version pinning, environment variables, config files and their defaults, reproducibility of a clean setup. |
| 2 | Architecture | Module boundaries, layering, coupling and cohesion, dependency direction, extension points, and how well the structure supports change. |
| 3 | Coding | Readability, consistency, error handling, duplication, complexity hotspots, type safety, and dead or abandoned code. |
| 4 | Automation and deployment | CI pipelines, build and release scripts, deployment process, rollback path, and how repeatable each is. |
| 5 | Security | Secrets handling, input validation, authentication and authorization, trust boundaries, unsafe defaults, and dependency risk. |
| 6 | Testing | Test strategy, coverage of critical paths and failure modes, test reliability, and how tests run locally and in CI. |
| 7 | Documentation | README, setup and usage docs, architecture and decision records, inline docs, and their accuracy against the code. |
| 8 | Best practices | Conventions of the languages and ecosystems the project uses, where the code diverges, and whether each divergence looks deliberate. |

**Gap agent (1, only when a baseline exists).** Its prompt includes the file manifest, the baseline (inline text or its path), and an instruction to read the absolute path of [references/gap-analyst.md](references/gap-analyst.md) in this skill's directory for gap categories, the severity model, and output format before exploring.

## Step 3: Synthesize and Write Report

After all reports are complete (from sub-agents or the sequential fallback):

1. Read all agent reports.
2. Deduplicate findings that several dimensions reported from different angles; keep the strongest evidence and note the other dimensions.
3. Number findings per quadrant across all dimensions: `S1`, `S2`, ... for strengths, `W1`, ... for weaknesses, `O1`, ... for opportunities, `T1`, ... for threats. Gap findings keep their `GAP-NNN` IDs. These IDs let later work trace back to a finding.
4. Rank recommendations by impact, severity, and effort. Prefer small, high-confidence changes in P1 when their impact is comparable.
5. Write a 3-5 sentence executive summary.
6. Output the executive summary and the SWOT matrix as text, then write `<artifacts>/swot.md` using the template below. Omit the Baseline Gap Analysis section when no baseline was given.

### Report Template

```markdown
# SWOT Analysis: <project name>

**Date:** <date>
**Scope:** <what was analyzed>
**Focus areas:** <focus areas, or "None">
**Baseline:** <baseline name and source, "None", or "Named but not found: <reference>">

## Scope and Evidence

- **Reviewed:** <key files and commands, grouped by dimension>
- **Not reviewed / unavailable:** <with reason>
- **Assumptions:** <assumptions, each labeled>

## Executive Summary

<3-5 sentences>

## SWOT Matrix

| Area | Strengths | Weaknesses | Opportunities | Threats |
|---|---|---|---|---|
| Setup and configuration | <IDs and short labels> | ... | ... | ... |
| Architecture | ... | ... | ... | ... |
| Coding | ... | ... | ... | ... |
| Automation and deployment | ... | ... | ... | ... |
| Security | ... | ... | ... | ... |
| Testing | ... | ... | ... | ... |
| Documentation | ... | ... | ... | ... |
| Best practices | ... | ... | ... | ... |

## Detailed Findings

### <Area>

#### Strengths
- **S1:** <finding>
  - **Evidence:** ...
  - **Confidence:** ...

#### Weaknesses
- **W1:** <finding>
  - **Evidence:** ...
  - **Severity:** ...
  - **Impact:** ...
  - **Suggested improvement:** ...
  - **Confidence:** ...

#### Opportunities
- **O1:** <finding>
  - **Evidence:** ...
  - **Why it matters:** ...
  - **Suggested next step:** ...
  - **Confidence:** ...

#### Threats
- **T1:** <finding>
  - **Evidence:** ...
  - **Severity:** ...
  - **Risk:** ...
  - **Mitigation:** ...
  - **Confidence:** ...

## Baseline Gap Analysis

<gap agent output: Baseline, Gap Matrix, Gap Details, Existing Coverage, Evidence Gaps and Assumptions>

## Prioritized Recommendations

| Priority | Recommendation | Area | Impact | Effort | Source findings |
|---|---|---|---|---|---|
| P1 | ... | ... | High / Medium / Low | S / M / L / XL | W1, T2, GAP-001 |

## Open Questions

- <areas that need deeper inspection or a maintainer decision>
```

## Step 4: Generate HTML Report

Read the report format first: run `.daily-dev/bin/dd-config get reports.swotAnalysis.format reports.format` from the repository root, using `reports.swotAnalysis.format` (default unset) and `reports.format` (default unset). The first one set is the format; with neither set it is `md`. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When the format is `md`, call `update_plan` with a step list that omits this step and go straight to the continuation line at the end of this step, skipping the list below; say that settings skipped the HTML report only when one of the two keys was set. Otherwise continue below.

Convert the markdown report into a styled HTML page.

1. Run the `$dd-frontend-design` skill to load design principles.
2. Read `<artifacts>/swot.md` for the full report content.
3. Write a self-contained `<artifacts>/swot.html` (single file, no external dependencies beyond Google Fonts) that presents the whole report with:
   - The SWOT matrix as a four-quadrant grid
   - Sticky navigation between report sections
   - Collapsible detailed findings, each with its evidence
   - Print-friendly styles via `@media print`
   - Responsive layout for mobile

Then update or check the active plan and proceed to any remaining task.

## Rules

- If any agent fails, proceed with findings from the remaining agents and record the failed dimension under "Not reviewed / unavailable".
- Does not modify source code, stage files, or commit.
