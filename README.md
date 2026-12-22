# Daily-Dev

A composable dev process for agentic coding harnesses, packaged as modular skills. Daily-Dev has sibling editions for [Claude Code](claude/) and [Codex](codex/).

The Claude Code edition is production-tested. The Codex edition is currently experimental: the skill set has reached parity, but it has seen less real-world use.

**TL;DR** — Three steps to ship:

1. **Plan** — Run [`/dd-planning`](claude/skills/dd-planning/SKILL.md) (or enter raw plan mode) and describe what you want to build
2. **Implement** — Run [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) on the plan, or [`/dd-implement`](claude/skills/dd-implement/SKILL.md) for ad-hoc changes
3. **Finalize** — [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) runs tests, code polishing, commit, and PR. It kicks in automatically after any `/dd-implement*` skill; run it yourself if you built by hand.

This loop is the core. Two more pipelines run alongside it for work that does not fit the loop: [`/dd-audit`](claude/skills/dd-audit/SKILL.md) for project-wide health checks and [`/dd-onboard`](claude/skills/dd-onboard/SKILL.md) for ramping up on new projects. Beyond the four pipelines, Daily-Dev ships [70+ skills](#all-skills) for debugging, reviewing, dependency upgrades, and self-improvement that makes each session teach the next. See the [prompt examples](#prompt-examples) for how they look in practice, or read on for the full picture.

## Quick Start

### Prerequisites

Daily-Dev has an edition for Claude Code ([`claude/SETUP.md`](claude/SETUP.md)) and one for Codex ([`codex/SETUP.md`](codex/SETUP.md)); you can install either or both. Both editions work best with their respective Max-tier plans (pipeline workflows are context-heavy). The command-line installer needs [uv](https://docs.astral.sh/uv/); other tools are installed during setup.

**External services:** The Claude edition benefits from ChatGPT Plus or higher for Codex peer review. The Codex edition benefits from Claude Code access for Claude peer review. ChatGPT Pro or Business is useful for [`/dd-consult-oracle`](claude/skills/dd-consult-oracle/SKILL.md), where Pro models are the only ones that reliably solve very hard problems. [`/dd-peer-review`](claude/skills/dd-peer-review/SKILL.md) and [`/dd-consult-oracle`](claude/skills/dd-consult-oracle/SKILL.md) are designed as swappable puzzle pieces, so if you don't have access, replace them with alternatives that work for you.

### Install with the CLI (Recommended)

The [`daily-dev`](cli/README.md) command-line tool installs, updates, checks, and uninstalls both editions:

```sh
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
uv tool install --constraints ~/.daily-dev/repo/cli/constraints.txt ~/.daily-dev/repo/cli
daily-dev install
```

`daily-dev install` asks the questions setup asks, then installs one or both editions (`--edition claude|codex|all`) from the latest release. It is safe to repeat: a second run adds only what is missing and asks only the choices it has no answer for yet, and a run that stopped partway resumes. To change a choice you made, run `daily-dev install --reconfigure`. See [`cli/README.md`](cli/README.md) for every command and its flags.

### Manual Setup

Without the CLI, an agent can walk you through the same steps. In Claude Code or Codex, prompt:

```
Walk me through the Daily-Dev setup. Read SETUP.md from the AndreHahm/daily-dev repo and follow the guide for your edition.
```

The agent reads the root [`SETUP.md`](SETUP.md), picks the file that matches its harness ([`claude/SETUP.md`](claude/SETUP.md) or [`codex/SETUP.md`](codex/SETUP.md)), clones the repo, installs skills, configures the environment, and walks you through each step interactively.

### Install Scope

Setup first asks where Daily-Dev should live (`daily-dev install --scope`, with `--root` naming the repository). **User** scope installs it for every repository. **Repository** scope installs it for one git repository only: skills, hooks, and settings go into that repository's `.claude/` (or `.agents/` and `.codex/` for Codex), which keeps Daily-Dev out of other projects when you use another skill collection at user level. You choose whether a Repository install is committed or kept out of git. Each edition has one scope per repository, because a user-level skill would shadow the repository's copy. Updates, the health check, and uninstall handle both scopes.

### Updating

Run `daily-dev update`. The [`/dd-update-daily-dev`](claude/skills/dd-update-daily-dev/SKILL.md) (Claude Code) and [`$dd-update-daily-dev`](codex/skills/dd-update-daily-dev/SKILL.md) (Codex) skills do the same: they use the CLI when it is installed and otherwise follow the edition's `UPDATE.md`. An update moves every install to the latest release, a `vX.Y.Z` tag on the Daily-Dev repository's default branch, never to newer commits that no release holds yet (`daily-dev update --to <ref>` names another commit). It shows the changelog and each skill's fate first, asks how to handle skills you customized (merge, overwrite, skip, or exclude), and runs pending migrations. `daily-dev status` shows each install's release.

If something seems off, run `daily-dev doctor`, which checks prerequisites, the local repo, pending migrations, installed skills, settings, hooks, and MCP servers, and changes nothing; `daily-dev repair` then fixes what it safely can. [`/dd-check-daily-dev`](claude/skills/dd-check-daily-dev/SKILL.md) (Claude Code) or [`$dd-check-daily-dev`](codex/skills/dd-check-daily-dev/SKILL.md) (Codex) does the same from inside the agent.

To remove Daily-Dev, run `daily-dev uninstall` (`--self` also removes the tool), or ask the agent to follow the Uninstall section of [`claude/SETUP.md`](claude/SETUP.md#uninstall) or [`codex/SETUP.md`](codex/SETUP.md#uninstall). Either removes only what Daily-Dev installed and leaves your own settings and project `.daily-dev/` folders alone. Maintainers working in `~/.daily-dev/repo` can link the skills instead of copying them during setup, so their edits take effect without an update.

## Editions

```text
claude/   # Claude Code edition
codex/    # Codex edition
```

Each edition is a self-contained tree with its own `SETUP.md`, `UPDATE.md`, `MIGRATION.md`, `ADDITIONS.md`, `SKILL-CONVENTIONS.md`, `SKILL-INDEX.md`, and `skills/`. The root-level `SETUP.md`, `MIGRATION.md`, and `SKILL-CONVENTIONS.md` are short routers that point at the per-edition versions; the root `UPDATE.md` also migrates installs from before the edition split.

## What Is This?

Daily-Dev covers the full dev lifecycle. Five ideas shape its design:

1. **Standardized process.** Skills capture dev workflows so you can run them directly instead of prompting from scratch. [`/dd-planning`](claude/skills/dd-planning/SKILL.md) analyzes complexity and routes to the right mode. [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) runs your entire post-implementation QA in one command. [`/dd-investigate`](claude/skills/dd-investigate/SKILL.md) follows a structured root cause analysis cycle. The skill is the prompt.
2. **Layered design.** Skills compose other skills to any depth. [`/dd-review-code security`](claude/skills/dd-review-code/SKILL.md) runs a single-concern scan. [`/dd-review-code`](claude/skills/dd-review-code/SKILL.md) with no argument runs every review type in parallel. [`/dd-polish-code`](claude/skills/dd-polish-code/SKILL.md) loops stage → format → lint → test → review → evaluate → apply → smoke test until stable. [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) wraps the whole pipeline with self-improvement and commit. [`/dd-audit`](claude/skills/dd-audit/SKILL.md) fans out to all analysis skills in parallel, evaluates the combined findings, and produces a health report. Each pipeline composes with a natural, predictable interface. See [The Planning Pipeline](#the-planning-pipeline) and [The Finalize Pipeline](#the-finalize-pipeline) for worked examples.
3. **Swappable by design.** Every skill owns one concern and communicates through standard interfaces. Replace any piece with your own and the pipeline adapts. See [The Puzzle Piece Philosophy](#the-puzzle-piece-philosophy) for details.
4. **Works out of the box.** Install the skills and the full workflow is ready. Dependencies are standard dev tooling (GitHub CLI, `jq`, and Codex or Claude Code for peer review) that most teams already have.
5. **Just skills.** No framework, no custom runtime, no new memory system. Skills are plain markdown that use the harness's native primitives (git, filesystem, built-in tools). Remove an independent skill and the rest still work.

The one thing beyond skills is each edition's `ADDITIONS.md` (e.g. [`claude/ADDITIONS.md`](claude/ADDITIONS.md)), a small set of behavioral rules added to your harness's instruction file during setup. The most important one is **Skill Loading**: without it, the agent tends to skip reloading skills it has already seen in a session, which causes it to silently drop steps in nested pipelines like [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md). The additions are kept in sync by `daily-dev update` or [`/dd-update-daily-dev`](claude/skills/dd-update-daily-dev/SKILL.md). See [claude/docs/skill-loading-reasoning.md](claude/docs/skill-loading-reasoning.md) for the full rationale (Claude-specific failure modes and mitigations; the Codex edition adapts the same rules in [`codex/ADDITIONS.md`](codex/ADDITIONS.md)).

The other core piece is [`/dd-self-improve`](claude/skills/dd-self-improve/SKILL.md), which makes the whole system compound: it routes each session's lessons back into your project's instructions, memory, and skills. See [Self-Improvement](#self-improvement) below.

## Works Best With

Daily-Dev amplifies your existing process. It shines when your project has the right infrastructure in place:

- **Tests** — The [`/dd-polish-code`](claude/skills/dd-polish-code/SKILL.md) loop inside [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) runs your test suite and reviews test coverage gaps. Without tests, there's no safety net. If your project doesn't have automated tests, [`/dd-smoke-test`](claude/skills/dd-smoke-test/SKILL.md) can fill the gap by launching your app and verifying changes manually (it runs in the same loop), but real tests are always better. See [Browser and UI Testing](#browser-and-ui-testing) for the tools that power browser and native app verification.
- **Linters and formatters** — The [`/dd-polish-code`](claude/skills/dd-polish-code/SKILL.md) loop runs your formatter and linter before code review. If you don't have one, style issues slip through.
- **Pre-commit hooks** — [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) ends by running [`/dd-ship`](claude/skills/dd-ship/SKILL.md) (or [`/dd-split-and-ship`](claude/skills/dd-split-and-ship/SKILL.md) when changes split into multiple PRs), which commits your changes and triggers any pre-commit hooks you have configured. `/dd-ship` fixes hook failures and retries the commit. If your project uses tools like `husky`, `lint-staged`, or `pre-commit`, Daily-Dev works with them automatically.
- **Dead code analysis** — [`/dd-find-dead-code`](claude/skills/dd-find-dead-code/SKILL.md) (standalone skill, not part of [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md)) identifies unused code via parallel analysis, but it's even better when your project already has tools like `knip`, `vulture`, or `periphery` integrated.
- **Dependencies** — [GitHub CLI](https://cli.github.com/) powers PR operations, and `jq` handles the Daily-Dev config during setup and updates. The Claude edition uses Codex for peer review; the Codex edition uses Claude for peer review. Everything works without peer review, but the full pipeline is better with it. See the edition setup guides for details.

## Who It's For

The target audience is experienced developers who want to move faster without sacrificing quality. That said, beginners are welcome too. Daily-Dev is a great way to learn how a professional dev workflow looks. Just don't blindly trust outputs. Review what Claude produces, understand _why_ it made those choices, and build your own judgment alongside it.

If your plan is vague, your architecture is unclear, and you skip every review finding, Daily-Dev won't save you. Garbage in, garbage out.

## The Puzzle Piece Philosophy

Every skill is a self-contained piece. Pipeline skills like [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) and [`/dd-audit`](claude/skills/dd-audit/SKILL.md) compose them into workflows, but each piece works independently too.

Want to swap a piece? For example:

- Replace [`/dd-consult-oracle`](claude/skills/dd-consult-oracle/SKILL.md) with your own setup (it's macOS-only and has a cookies workaround)
- Replace [`/dd-commit-rules`](claude/skills/dd-commit-rules/SKILL.md) or [`/dd-changelog-rules`](claude/skills/dd-changelog-rules/SKILL.md) with your team's conventions. The pipeline adapts.
- Replace [`/dd-code-style`](claude/skills/dd-code-style/SKILL.md) with your team's style guide. The built-in one teaches general principles rather than opinionated rules, so it's a natural swap point.
- Replace [`/dd-plain-prose`](claude/skills/dd-plain-prose/SKILL.md) with your team's writing guide. PR text, handoffs, and changelog entries are written under it, and the docs review checks against it.

Skills communicate through standard interfaces: git staging area, PR state, and file conventions.

## The Planning Pipeline

Claude Code's built-in plan mode is a starting point, but it tends to produce plans that miss existing patterns, skip edge cases, or propose approaches that don't hold up under scrutiny. It can also feel too restrictive for iterative planning. Daily-Dev replaces raw plan mode with [`/dd-planning`](claude/skills/dd-planning/SKILL.md) as a universal entry point. You always start with `/dd-planning` — whether your task is a single-session change or a multi-subsystem project. `/dd-planning` analyzes the task, routes it through the right pipeline, and produces plans that survive contact with reality. `/dd-planning` does not require plan mode to be active. Direct work chains straight through [`/dd-implement`](claude/skills/dd-implement/SKILL.md) to [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md); plan-mode work halts once for a fresh [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) session, and spec-mode projects halt again after [`/dd-pick-next-shell`](claude/skills/dd-pick-next-shell/SKILL.md) before implementation.

![How Planning Connects](assets/how-planning-connects.svg)

[`/dd-planning`](claude/skills/dd-planning/SKILL.md) has three modes, named by what each one produces. Its complexity analysis recommends a mode, then you confirm the route:

- **Direct mode** — Clear scope and a known approach. Hands off to [`/dd-implement`](claude/skills/dd-implement/SKILL.md), which loads [`/dd-code-style`](claude/skills/dd-code-style/SKILL.md) plus any task-specific skills, applies the change, runs any verification checks in context, previews any UI/UX change for you to try, and runs [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md). No plan file is written.
- **Plan mode** — Single-session change whose approach warrants writing down before implementing. Runs [`/dd-draft-plan`](claude/skills/dd-draft-plan/SKILL.md) (survey + consult skills/docs + escalate + discuss + draft) → [`/dd-refine-plan`](claude/skills/dd-refine-plan/SKILL.md) → [`/dd-self-improve`](claude/skills/dd-self-improve/SKILL.md). Halts after self-improve; you run [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) in a fresh session.
- **Spec mode** — Multi-subsystem project with architectural decisions. Routes to [`/dd-draft-spec`](claude/skills/dd-draft-spec/SKILL.md) for a guided spec discussion, then [`/dd-refine-plan`](claude/skills/dd-refine-plan/SKILL.md) to iteratively review and revise the spec, then [`/dd-draft-shells`](claude/skills/dd-draft-shells/SKILL.md) to decompose the spec into shells with YAML frontmatter, then [`/dd-refine-plan`](claude/skills/dd-refine-plan/SKILL.md) to review and revise the shells, then [`/dd-self-improve`](claude/skills/dd-self-improve/SKILL.md) to compound planning learnings before context is cleared. Halts after self-improve; you run [`/dd-pick-next-shell`](claude/skills/dd-pick-next-shell/SKILL.md) in fresh sessions to plan each shell, then [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) to implement it.

Every sub-skill works standalone too. Run [`/dd-draft-plan`](claude/skills/dd-draft-plan/SKILL.md) directly if you want to draft a plan without the rest of the pipeline. Run [`/dd-refine-plan`](claude/skills/dd-refine-plan/SKILL.md) on a plan you wrote yourself. Run [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) in a fresh session on any plan file. Run [`/dd-draft-spec`](claude/skills/dd-draft-spec/SKILL.md) to write a spec without committing to the full pipeline.

Before planning, three skills help decide what to plan. [`/dd-ideate`](claude/skills/dd-ideate/SKILL.md) generates grounded ideas for an area and keeps the five to seven that survive a fresh-context check. [`/dd-bakeoff`](claude/skills/dd-bakeoff/SKILL.md) settles a consequential design fork by having independent agents propose competing solutions and a blind judge compare them, and picks one only when the evidence holds. [`/dd-draft-strategy`](claude/skills/dd-draft-strategy/SKILL.md) writes the product strategy that feature suggestions read, from your answers only.

### Shells and the Spec-Mode Flow

In spec mode, [`/dd-draft-shells`](claude/skills/dd-draft-shells/SKILL.md) decomposes the spec into **shells**: structured decomposition artifacts that capture the wiring invariants (Produces, Consumes, Covers spec requirements) and high-level Implementation Steps. Shells lock in the decomposition — what each session builds, what it depends on, what spec requirements it covers — without committing to concrete file paths. [`/dd-refine-plan`](claude/skills/dd-refine-plan/SKILL.md) reviews and tightens the shells until stable.

You then drive implementation one shell at a time. [`/dd-pick-next-shell`](claude/skills/dd-pick-next-shell/SKILL.md) picks the next shell whose dependencies are satisfied and chains into [`/dd-expand-shell`](claude/skills/dd-expand-shell/SKILL.md), which adds a fresh pattern survey and concrete references against the current codebase, then refine → self-improve → halt. You run [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) in a fresh session. Each implementation session gets fresh pattern surveys, so decisions from earlier sessions naturally inform later ones.

## The Finalize Pipeline

[`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) is the QA and commit side of the loop. Run it when you're done implementing, or let [`/dd-implement`](claude/skills/dd-implement/SKILL.md) / [`/dd-implement-plan`](claude/skills/dd-implement-plan/SKILL.md) chain into it automatically. One command runs tests, iterative code polishing, documentation cleanup, changelog updates, self-improvement, and commit.

![How Finalize Connects](assets/how-finalize-connects.svg)

`/dd-finalize` runs through these phases automatically:

1. **Polish Code** — Iterative loop: stage → format → lint → test → review → evaluate → apply → smoke test → re-run until stable
2. **Simplify Docs** — Strip unnecessary comments and documentation noise from the changed files
3. **Update Changelog** — Add entries to the Unreleased section of CHANGELOG.md (skipped if no changelog exists)
4. **Self-Improve** — Extract learnings, route to CLAUDE.md / AGENTS.md / memory / skills
5. **Ship It** — Branch if needed, commit, push, create or update PR

## Self-Improvement

[`/dd-self-improve`](claude/skills/dd-self-improve/SKILL.md) is a core skill that makes each session teach the next. Run it anytime before ending your session (it's also part of [`/dd-finalize`](claude/skills/dd-finalize/SKILL.md) Phase 4). It scans the conversation for corrections, repeated guidance, failure modes, and preferences, then routes each lesson to the right place: project `CLAUDE.md`/`AGENTS.md`, auto memory, or existing/new skills. Over time, Daily-Dev gets better at your specific project.

Notes go stale as the code moves on. [`/dd-refresh-knowledge`](claude/skills/dd-refresh-knowledge/SKILL.md) audits those layers against the current tree: it checks cited paths, line numbers, commits, and links, resolves notes that contradict each other, and gives each note one outcome (Keep, Update, Consolidate, Replace, or Delete). It trims or deletes a note only when another named artifact, such as a test or an instruction file, already states the same reasoning, and it applies nothing until you approve the plan.

Team rules about how each stage is done go in the playbook. [`/dd-playbook`](claude/skills/dd-playbook/SKILL.md) keeps them in `.daily-dev/playbook/`, one folder per stage (plan, implement, test, review, ship) plus `common/` and optional sections such as a security baseline. The rules are plain Markdown with IDs that reviews can cite, so Claude Code, Codex, and teammates without Daily-Dev all read the same rules: `CLAUDE.md` and `AGENTS.md` point to the playbook's index, which says which files to load for each stage. `init` installs a set of common rules and offers optional packs. `add`, `retire`, and `import` maintain the rules, `show` lists the ones that apply to a stage or a diff, and `check` validates the structure and offers shipped updates.

[`/dd-note-improvement`](claude/skills/dd-note-improvement/SKILL.md) captures improvement opportunities that come up during work but are out of scope: code review findings you chose to skip, refactoring ideas, missing tests. These get tracked in `.daily-dev/improvements.md` so they don't get lost, and you can commit the file to share it with your team. The folder's own `.daily-dev/.gitignore` keeps only personal and temporary files out of git, such as handoffs and the resolver copy. Each entry is tagged with a type — `direct`, `investigate`, or `plan` — so it can be routed correctly later. When you're ready to act on them, [`/dd-implement-improvements`](claude/skills/dd-implement-improvements/SKILL.md) validates each entry against the current codebase, filters stale items, and runs one lane per session: direct entries go through [`/dd-implement`](claude/skills/dd-implement/SKILL.md) for a clear-scope fix, investigate entries run [`/dd-investigate`](claude/skills/dd-investigate/SKILL.md) (the lane instructs it to always run [`/dd-consult-codex`](claude/skills/dd-consult-codex/SKILL.md)) and then [`/dd-implement`](claude/skills/dd-implement/SKILL.md), and plan entries go through [`/dd-planning`](claude/skills/dd-planning/SKILL.md).

## Out-of-Loop Pipelines

Three pipelines run alongside the main loop instead of inside it. They are not part of plan-implement-finalize, but they share the same composition style.

### Project-Wide Audit

[`/dd-audit`](claude/skills/dd-audit/SKILL.md) fans out to all analysis skills in parallel (correctness, security, API usage, consistency, simplicity, test coverage, dependencies, tooling, dead code, agentic setup), evaluates the combined findings, and produces a health report at `.daily-dev/audit.md` with a dashboard and, unless settings choose Markdown only, an interactive HTML version. Run it to assess codebase health before a major release, after onboarding to a new project, or on a regular cadence.

[`/dd-audit`](claude/skills/dd-audit/SKILL.md) is analysis-only: it produces the report and stops there. When you're ready to act on findings, use [`/dd-apply-findings`](claude/skills/dd-apply-findings/SKILL.md) or address them manually.

### Developer Onboarding

[`/dd-onboard`](claude/skills/dd-onboard/SKILL.md) generates a comprehensive onboarding guide for new developers joining a project. It composes [`/dd-map-codebase`](claude/skills/dd-map-codebase/SKILL.md) (architecture), [`/dd-review-tooling`](claude/skills/dd-review-tooling/SKILL.md) (development workflow), and [`/dd-review-agentic-setup`](claude/skills/dd-review-agentic-setup/SKILL.md) (AI coding infrastructure) with inline agents for prerequisites, troubleshooting, and next steps (top GitHub issues). The result is `.daily-dev/onboarding.md` with an interactive HTML version.

The guide covers both traditional onboarding (setup, build commands, tooling) and agentic onboarding (what CLAUDE.md/AGENTS.md cover, installed skills, MCP servers, Claude Code vs Codex CLI compatibility). If a [threat model](#project-wide-audit) exists, security considerations are included too.

[`/dd-map-codebase`](claude/skills/dd-map-codebase/SKILL.md) also works standalone when you just need the architecture report without the full onboarding guide.

### Project Setup

[`/dd-setup-project`](claude/skills/dd-setup-project/SKILL.md) scaffolds a new repository's tooling, or fills the gaps in an existing one, from [`/dd-dev-standards`](claude/skills/dd-dev-standards/SKILL.md): linters, formatters, type checking, tests with a coverage gate, prek pre-commit hooks, gitleaks secret scanning, Dependabot, GitHub Actions CI checked by actionlint and zizmor, and a task runner. It shows the plan first, changes no existing file without your yes for that file, looks up current versions instead of writing remembered ones, and runs the new checks before it reports. [`/dd-review-tooling`](claude/skills/dd-review-tooling/SKILL.md) reports the same gaps without changing anything, and with `standards.mode` set to `advise` or `enforce` it also lists where the project's tooling differs from the standard.

The standard covers Python 3.13 and later with uv, JavaScript and TypeScript on Node.js 24 and later with pnpm or on Bun, Go, Rust on the latest stable toolchain, Bash, Zsh, and PowerShell scripts, and GitHub repositories with GitHub Actions CI. `/dd-dev-standards` also guides everyday code changes, and it applies only where the project has made no choice of its own. With `standards.mode` at its default, `greenfield`, the project's own tools and versions win. `advise` also suggests each place the project differs from the standard, and `enforce` makes a review count each difference as a finding.

## Browser and UI Testing

[`/dd-smoke-test`](claude/skills/dd-smoke-test/SKILL.md) and [`/dd-exploratory-test`](claude/skills/dd-exploratory-test/SKILL.md) (Claude) / [`$dd-smoke-test`](codex/skills/dd-smoke-test/SKILL.md) and [`$dd-exploratory-test`](codex/skills/dd-exploratory-test/SKILL.md) (Codex) automate manual testing — the kind of hands-on verification you'd normally do yourself. The underlying tools differ per edition:

For changes where you want to judge the feel yourself, [`/dd-preview`](claude/skills/dd-preview/SKILL.md) / [`$dd-preview`](codex/skills/dd-preview/SKILL.md) stands up the live app and hands it to you to try a UI/UX change firsthand, then waits for your verdict before continuing. `/dd-implement` runs it automatically before `/dd-finalize` when a change touches a user-facing surface, and you can run it standalone any time you want to poke at the running app.

To polish a working feature with your own eyes on it, [`/dd-polish-ui`](claude/skills/dd-polish-ui/SKILL.md) / [`$dd-polish-ui`](codex/skills/dd-polish-ui/SKILL.md) puts it on its dev server, turns your observations into small UX edits you watch hot-reload, keeps a list of anything beyond polish to note as improvements, and commits locally without pushing.

**Claude Code:**

- **[`/agent-browser`](https://github.com/vercel-labs/agent-browser) skill** — Browser automation with the most control for web app testing.
- **`claude-in-chrome` MCP** — Built-in Claude Code browser automation using your real Chrome browser. Falls back to this when `/agent-browser` is not installed.
- **`computer-use` MCP** — Built-in Claude Code screen control for native app and UI testing on macOS.

**Codex:**

- **`browser-use@openai-bundled` plugin** — Browser automation for web app testing. Bundled in Codex's `openai-bundled` marketplace.
- **`computer-use@openai-bundled` plugin** — Screen control for native app and UI testing on macOS. Bundled in Codex's `openai-bundled` marketplace.

## Secret Protection

Setup offers optional, user-level protection that keeps the agent from reading, printing, or changing credentials. Updates keep it current and only touch the entries Daily-Dev added.

- **Secret guard** (both editions) — a `PreToolUse` hook that blocks full environment dumps, printing secret-looking variables, reading process environments, and HTTP requests with a secret variable in a header.
- **Secret scrub** — replaces known token formats, private keys, and secret-looking `KEY=value` lines with `[REDACTED]` before the agent reads them. In Claude Code it is a `PostToolUse` hook over all shell and MCP output; in Codex it rewrites risky shell commands to pipe their output through a redactor, because Codex hooks cannot replace tool output.
- **Deny presets** (Claude Code only) — [`dd-security-baseline`](claude/presets/dd-security-baseline.json) blocks credential stores, credential files, and process environments; the opinionated [`dd-security-tripwires`](claude/presets/dd-security-tripwires.json) blocks commands that mention production and `ssh`/`scp`/`sftp`.

These are guard rails, not a security boundary: shell rules match command text, and the scrubber only redacts what it recognizes. See [Claude setup](claude/SETUP.md#step-6-secret-protection) and [Codex setup](codex/SETUP.md#step-7-secret-protection).

## Task Continuation

Workflow skills track their steps with Claude Code's task tools, and child skills end by telling the agent to check the task list and continue. Setup also offers an optional `Stop` hook for the Claude Code edition, [`dd-task-continuation.sh`](claude/hooks/dd-task-continuation.sh), that backs this up: when the agent ends its turn while the session still has open tasks, the hook blocks the stop once and tells it to continue, delete tasks that no longer apply, or ask you. It never blocks twice in a row. A second hook, `dd-compact-reminder.sh`, lists the open tasks again right after the conversation is compacted. Codex gets its own compact reminder, which tells the agent to restore its plan with `update_plan`; Codex keeps no plan state a hook could check, so it has no stop hook. See [Claude setup](claude/SETUP.md#step-7-task-continuation) and [Codex setup](codex/SETUP.md#step-8-task-continuation).

## Python Shims

Setup also offers optional guard rails that keep the agent on uv in uv projects: a folder with `uv.lock`, or with a `pyproject.toml` that Poetry, PDM, or Pipenv does not own. They refuse `pip`, `pipx`, `uv pip`, `python -m pip`, and running a project script with a bare `python`, and name the uv command to use instead. `python -c`, modules, programs on stdin, scripts outside the project, and Daily-Dev's own scripts run unchanged, and any other project is left alone. Claude Code gets command shims that a `SessionStart` hook puts first on `PATH`. Codex gets a `PreToolUse` guard, because Codex hooks cannot change the session's environment, so it sees only the commands the agent writes. Both editions decide with the same [`dd-python-policy.sh`](claude/hooks/dd-python-policy.sh). They are off unless you enable them. See [Claude setup](claude/SETUP.md#step-11-python-shims) and [Codex setup](codex/SETUP.md#step-11-python-guard).

## Permission Presets

Outside auto mode, Claude Code asks before most shell commands. Setup can add two optional presets for the Claude Code edition: [`dd-readonly`](claude/presets/dd-readonly.json) allows read-only git inspection and directory listing and asks before git commands that write output files, force-pushing, hard resets, and `git clean`; [`dd-dev-tools`](claude/presets/dd-dev-tools.json) allows test, lint, format, type-check, workflow-check, audit, and coverage commands and asks before script runners, task runners such as `make` and `just`, and package installs. Codex needs no equivalent, because it already runs sandboxed commands without prompting. See [Claude setup](claude/SETUP.md#step-8-permission-presets).

## Settings

Daily-Dev works with no configuration. When you want to change its defaults, settings come in layers, highest first: a request in your prompt for one run, `.daily-dev/config.local.json` (your overrides for one repository, gitignored), `.daily-dev.json` at the repository root (the team's settings, tracked), the `settings` object in `~/.daily-dev/config.json` (your defaults everywhere), and each skill's own default. Skills read them through one resolver, the project copy `.daily-dev/bin/dd-config`, which checks every value against [the schema](config/config.schema.json) and skips an invalid one with a warning. Run [`/dd-config`](claude/skills/dd-config/SKILL.md) (Claude Code) or [`$dd-config`](codex/skills/dd-config/SKILL.md) (Codex) to see what is set and where, to explain a key, or to change one; `/dd-config init` installs the project copy and adds a reference file listing every key to a repository. Setup keeps a user copy in `~/.daily-dev/bin`, whose only job is to restore the project copy when it is missing; `/dd-config sync` checks both copies against their checksums and copies one over the other.

A team can move Daily-Dev's durable files (plans, specs, shells, the improvements backlog, the threat model, and reports) out of `.daily-dev/` by setting `artifactRoot` in `.daily-dev.json`, for example to a tracked `docs/daily-dev`. Only the team file can set it, and an unusable value stops the skill rather than falling back. Transient files such as watch state and drafts stay in `.daily-dev/`, and so do handoffs and the retro ledger, which can hold personal data or secrets.

`daily-dev install` and `daily-dev update` (or the manual setup and update) can also install optional MCP servers (documentation lookup, code navigation, Linear, Notion, browser devtools) for both editions. Each one is off until `mcpServers.<name>.enabled` turns it on, in `.daily-dev.json` for a repository install or in your user settings for a user install. The hosted ones sign in with OAuth, so no key or token is written to any file. See [MCP Servers](claude/docs/mcp-servers.md).

## Prompt Examples

These are prompts you can type directly into Claude Code or Codex (use `$skill-name` in Codex). Skill names work as natural words in your sentences.

```
# Planning a change (single entry — /dd-planning routes based on complexity)
/dd-planning add a caching layer to the image pipeline  ← plan mode → draft → refine → halt; run /dd-implement-plan after
/dd-planning build a notification system with backend, API, and UI  ← spec mode → spec → shells → halt
/dd-survey-patterns  ← pattern-ground an approach without drafting a plan
/dd-implement-plan  ← execute the latest plan in .daily-dev/plans/ in a fresh session

# Continuing a spec-mode project
/dd-pick-next-shell  ← pick next shell → expand → refine → halt; run /dd-implement-plan after

# Investigating bugs
tests are failing in the auth module, can you please /dd-investigate?
/dd-investigate the app crashes when i click "save" after editing a profile

# Reviewing code
/dd-review-code
/dd-review-pr for PR #42

# Auditing project health
/dd-audit
read @.daily-dev/audit.md and /dd-apply-findings  ← follow-up session
/dd-create-issues from the audit  ← file findings as GitHub issues after checking for duplicates

# Not sure which skill to run
/dd-help  ← reads the branch, PR, plans, and handoffs, and recommends one next skill

# Onboarding to a new project
/dd-onboard
/dd-map-codebase  ← architecture report only

# Resolving PR feedback
/dd-resolve-pr-comments

# Watching a PR until it is ready
/dd-watch-pr  ← handles feedback and CI as they arrive for the watch's duration (2 hours by default); your call to merge. /dd-ship and /dd-split-and-ship offer it for a PR they open (`ship.watchPr`)

# Rebasing a branch
/dd-rebase  ← stops at conflicts and reports them
/dd-rebase onto main and resolve the conflicts  ← resolve mode, then runs the tests

# Updating dependencies
/dd-update-dependencies

# Deciding whether to adopt something
should we migrate from moment to date-fns? /dd-assess-adoption
does CVE-2026-1234 affect us? /dd-assess-adoption  ← Not-our-problem when nothing reaches it

# Preparing a release
/dd-bump-version  ← proposes major/minor/patch from changes since the last tag; /dd-ship also offers it

# Working through the improvements backlog
the error messages in this module are inconsistent, /dd-note-improvement
/dd-implement-improvements  ← dedicated session

# Making something faster
make the build faster, /dd-optimize  ← measures the noise first; keeps only changes that beat it

# Trying options before building
show me three layouts for the settings page, /dd-prototype  ← static HTML variants side by side; your pick is recorded for planning

# Writing down review rules
/dd-draft-standards  ← drafts CODING_STANDARDS.md and REVIEW.md from your PR history; you see each rule's evidence first

# Keeping team rules by stage
/dd-playbook init  ← a playbook in .daily-dev/playbook/ that Claude Code, Codex, and teammates all read; ships common rules and optional packs
we always validate request input at the handler, /dd-playbook add
/dd-playbook show review  ← the rules a review of this diff loads

# Documenting code
/dd-document-code src/api  ← docstrings in your project's own style, and every example in them is run

# Learning from past sessions
/dd-retro  ← finds friction that repeats across the last 10 sessions; you approve each fix

# Cleaning up prose
remove the AI tells from this draft, /dd-plain-prose  ← edits only the sentences that fail; every fact stays

# Testing manually
/dd-smoke-test
/dd-exploratory-test
/dd-preview  ← stand up the app so you can try a UI change yourself
/dd-polish-ui  ← polish a working feature on its dev server; commits locally, never pushes

# Exploring an idea before planning
/dd-idea-refinement an offline mode for the app  ← options, challenge, one-pager → /dd-planning

# Finding what to build next in an area
/dd-ideate onboarding  ← grounded ideas from six angles, verified; 5-7 survivors → /dd-idea-refinement or /dd-planning

# Settling a hard design fork
/dd-bakeoff how should sync handle conflicts  ← three independent proposals, a blind judge, a verified pick

# Recording a decision
we chose a message queue over polling, /dd-write-adr  ← a numbered ADR with the options weighed; the index stays current

# Writing down the product strategy
/dd-draft-strategy  ← interview for STRATEGY.md; every answer is yours

# Assessing strengths and choosing what to build
/dd-swot-analysis
/dd-suggest-features  ← ranked backlog from the SWOT, audit, or issue themes

# Test-first development
/dd-tdd add rate limiting to the login endpoint

# Picking the next issue to work on
/dd-pick-next-issue

# Catching up on recent work
/dd-recap since Monday  ← grouped commits and PRs with their reasons

# Working in an isolated worktree
/dd-worktree  ← new worktree for this task; removes it safely when done

# Extracting session learnings
/dd-self-improve

# Checking that CLAUDE.md, memory, and project skills still match the code
/dd-refresh-knowledge

# Saving session state before compacting, and resuming later
/dd-create-handoff
/dd-resume-handoff  ← fresh session: verify the handoff against the repo, rebuild tasks, continue

# Creating a new skill
/dd-create-skill for a skill that <description>
```

## All Skills

For the full skill listing with descriptions and dependencies, see the per-edition index:

- **Claude Code** — [`claude/SKILL-INDEX.md`](claude/SKILL-INDEX.md) (`/skill-name` invocations)
- **Codex** — [`codex/SKILL-INDEX.md`](codex/SKILL-INDEX.md) (`$skill-name` invocations)

## License

Distributed under the MIT License. See the [LICENSE](LICENSE) file for details.
