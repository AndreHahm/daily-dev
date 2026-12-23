---
name: dd-audit
description: "Project-wide health audit pipeline that fans out to all analysis skills in parallel, evaluates findings, and produces a unified report at .daily-dev/audit.md. Use when the user asks to \"audit the project\", \"run a full audit\", \"project health check\", \"audit my code\", \"codebase audit\", or \"comprehensive review\"."
---

# Audit

Project-wide health audit. Fans out to all analysis skills, evaluates findings, and writes `<artifacts>/audit.md` and, unless settings choose Markdown only, `<artifacts>/audit.html`. Analysis-only — does not apply fixes.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `TaskCreate` to create a task for each phase:

1. Scope and partition
2. Threat model
3. Run analysis skills
4. Run `/dd-evaluate-findings` skill
5. Generate markdown report
6. Generate HTML report

## Step 1: Scope and Partition

If `$ARGUMENTS` specifies paths, use those directly (skip the question).

Otherwise, use `AskUserQuestion` to confirm scope:

- **All source files** — audit everything
- **Specific paths** — user provides directories or file patterns
- **Critical paths** — heuristically identify high-risk areas (entry points, auth, data handling, payment processing)

Once scope is determined:

1. Glob for source files in the selected scope. Exclude generated and vendored directories (`node_modules/`, `dist/`, `build/`, `vendor/`, `__pycache__/`, `.build/`, `DerivedData/`, `target/`, `.tox/`, and others appropriate to the project).
2. Partition files by top-level source directory. Cap at 10 partitions. If more than 10 top-level directories exist, group related directories or use `AskUserQuestion` to narrow scope. If a single directory contains 50+ files, sub-partition it by its immediate subdirectories.

## Step 2: Threat Model

Before launching any subagent, read the settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort peerReview.mode audit.createThreatModel` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so. When `peerReview.mode` (default `auto`) is `off`, skip the `/dd-peer-review` row below, unless this run's request asks for a peer review, and say in the report that settings turned it off.

Check if `<artifacts>/threat-model.md` exists. If it does, continue to Step 3.

If missing, follow `audit.createThreatModel` (default `ask`), read with the settings above: `always` creates one without asking, `never` continues without one, and either says in one line that settings chose. With `ask`, use `AskUserQuestion` to ask whether to create one before proceeding. The security review benefits from threat model context, but creating one adds time.

- **Yes** — launch an Agent tool call (the subagent `model` and `effort` from the settings, do not set `run_in_background`) whose prompt instructs it to invoke the `/dd-create-threat-model` skill via the Skill tool. Wait for completion before continuing.
- **No** — continue without a threat model.

## Step 3: Launch All Analysis Agents

Use the Agent tool to launch all analysis agents below in a single assistant message so they run concurrently. Each Agent call uses the subagent `model` and `effort` from the settings and does not set `run_in_background`. Each Agent's prompt instructs the subagent to invoke its assigned skill via the Skill tool, with the partition's file list passed in for partitioned skills.

Expect (6 partitioned rows × number of partitions, plus 5 project-wide rows) Agent tool calls total, or 5 partitioned rows when settings skip the `/dd-peer-review` row. State the count explicitly when emitting the calls.

### Partitioned Skills

For each skill below, launch **one Agent per partition** with the partition's file list in the prompt. Pass `(skip peer review)` annotations through to `/dd-review-code` as an opt-out so it runs internal reviews only — `/dd-peer-review` is scheduled as its own row to avoid duplicate peer-review runs.

| Skill | Scope |
|---|---|
| `/dd-review-code` with `correctness` (skip peer review) | File list |
| `/dd-review-code` with `security` (skip peer review) | File list |
| `/dd-review-code` with `api-usage` (skip peer review) | File list |
| `/dd-review-code` with `consistency` (skip peer review) | File list |
| `/dd-review-code` with `simplicity` (skip peer review) | File list |
| `/dd-peer-review` (unless settings skip peer review) | File list |

### Project-Wide Skills

| Skill | Notes |
|---|---|
| `/dd-review-code` with `coverage` (skip peer review) | Project-wide |
| `/dd-review-dependencies` | Project-wide |
| `/dd-review-tooling` | Project-wide |
| `/dd-review-agentic-setup` | Project-wide |
| `/dd-find-dead-code` | Has its own partitioning |

## Step 4: Run `/dd-evaluate-findings` Skill

Aggregate all findings from all agents. Run the `/dd-evaluate-findings` skill once on the combined set.

## Step 5: Generate Markdown Report

Write `<artifacts>/audit.md` using the template below. Populate the dashboard by counting findings per category and applying health thresholds. Output the dashboard as text before writing the file.

### Report Template

```markdown
# Audit Report

**Date:** <date>
**Scope:** <what was audited>

## Dashboard

| Category | Health | Findings | Critical |
|---|---|---|---|
| Correctness | <Pass/Warn/Fail> | <N> | <N> |
| Security | <Pass/Warn/Fail> | <N> | <N> |
| API Usage | <Pass/Warn/Fail> | <N> | <N> |
| Consistency | <Pass/Warn/Fail> | <N> | <N> |
| Simplicity | <Pass/Warn/Fail> | <N> | <N> |
| Test Coverage | <Pass/Warn/Fail> | <N> | <N> |
| Dependencies | <Pass/Warn/Fail> | <N> | <N> |
| Tooling | <Pass/Warn/Fail> | <N> | <N> |
| Dead Code | <Pass/Warn/Fail> | <N> | <N> |
| Agentic Setup | <Pass/Warn/Fail> | <N> | <N> |
| Threat Model | <Present/Missing> | — | — |

### Health Thresholds

- **Pass** — zero P0/P1 findings in this category
- **Warn** — P1 findings present but no P0
- **Fail** — P0 findings present

## Detailed Findings

### Correctness
<findings from /dd-review-code correctness>

### Security
<findings from /dd-review-code security>

### API Usage
<findings from /dd-review-code api-usage>

### Consistency
<findings from /dd-review-code consistency>

### Simplicity
<findings from /dd-review-code simplicity>

### Test Coverage
<findings from /dd-review-code coverage>

### Dependencies
<findings from /dd-review-dependencies>

### Tooling
<findings from /dd-review-tooling>

### Dead Code
<findings from /dd-find-dead-code>

### Agentic Setup
<findings from /dd-review-agentic-setup>

### Threat Model
<status and summary>
```

## Step 6: Generate HTML Report

Read the report format first: run `.daily-dev/bin/dd-config get reports.audit.format reports.format` from the repository root, using `reports.audit.format` (default unset) and `reports.format` (default unset). The first one set is the format; with neither set it is `both`. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When the format is `md`, say that settings skipped the HTML report and mark this task deleted with `TaskUpdate`; the Markdown report is the result. Otherwise continue below.

Convert the markdown report into a styled, interactive HTML page.

1. Run the `/dd-frontend-design` skill to load design principles.
2. Read `<artifacts>/audit.md` for the full report content.
3. Write a self-contained `<artifacts>/audit.html` (single file, no external dependencies beyond Google Fonts) that presents all findings from the markdown report with:
   - Dashboard health grid with severity color-coding (red=Fail, amber=Warn, green=Pass)
   - Severity summary bar (P0/P1/P2/P3 counts)
   - Sticky navigation between report sections
   - Collapsible category sections
   - Finding tables with file, line, and description columns
   - Severity badges and color-coded group labels
   - Entrance animations and hover states
   - Print-friendly styles via `@media print`
   - Responsive layout for mobile

## Rules

- If any skill is unavailable or fails, proceed with findings from the remaining skills and note the failure in the report.
- `/dd-peer-review` covers all concerns (correctness, security, api-usage, api-contract, data-migration, consistency, simplicity, coverage). Distribute its findings into their matching category sections, and its `api-contract` and `data-migration` findings, which have no section here, into Correctness. Deduplicate findings that overlap with the specialized reviewers.
- Does not modify source code, stage files, or commit.
