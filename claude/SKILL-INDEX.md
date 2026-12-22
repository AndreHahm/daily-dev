# Claude Code Skill Index

Full listing of skills in the Claude Code edition of Daily-Dev, grouped by category. Skill descriptions are summarized; see each `SKILL.md` for the full description and trigger phrases.

Paths under `.daily-dev/` below name the default artifact root; a team can move durable files elsewhere with the `artifactRoot` setting.

## Pipelines

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-planning`](skills/dd-planning/SKILL.md) | Universal planning entry: analyzes complexity and routes to direct, plan, or spec mode | [`/dd-implement`](skills/dd-implement/SKILL.md), [`/dd-draft-plan`](skills/dd-draft-plan/SKILL.md), [`/dd-refine-plan`](skills/dd-refine-plan/SKILL.md), [`/dd-self-improve`](skills/dd-self-improve/SKILL.md), [`/dd-implement-plan`](skills/dd-implement-plan/SKILL.md), [`/dd-draft-spec`](skills/dd-draft-spec/SKILL.md), [`/dd-draft-shells`](skills/dd-draft-shells/SKILL.md), [`/dd-assess-adoption`](skills/dd-assess-adoption/SKILL.md) |
| [`/dd-finalize`](skills/dd-finalize/SKILL.md) | Post-implementation QA: polish, docs cleanup, changelog, self-improve, commit, PR | [`/dd-polish-code`](skills/dd-polish-code/SKILL.md), [`/dd-update-changelog`](skills/dd-update-changelog/SKILL.md), [`/dd-self-improve`](skills/dd-self-improve/SKILL.md), [`/dd-ship`](skills/dd-ship/SKILL.md), [`/dd-split-and-ship`](skills/dd-split-and-ship/SKILL.md), [`/dd-simplify-docs`](skills/dd-simplify-docs/SKILL.md) |
| [`/dd-audit`](skills/dd-audit/SKILL.md) | Project-wide health audit: all analysis skills, evaluation, markdown report, plus HTML unless settings choose Markdown only | [`/dd-review-code`](skills/dd-review-code/SKILL.md), [`/dd-peer-review`](skills/dd-peer-review/SKILL.md), [`/dd-review-dependencies`](skills/dd-review-dependencies/SKILL.md), [`/dd-review-tooling`](skills/dd-review-tooling/SKILL.md), [`/dd-review-agentic-setup`](skills/dd-review-agentic-setup/SKILL.md), [`/dd-find-dead-code`](skills/dd-find-dead-code/SKILL.md), [`/dd-create-threat-model`](skills/dd-create-threat-model/SKILL.md), [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-frontend-design`](skills/dd-frontend-design/SKILL.md) |
| [`/dd-onboard`](skills/dd-onboard/SKILL.md) | Developer onboarding guide: architecture, tooling, agentic setup, prerequisites, troubleshooting, next steps | [`/dd-map-codebase`](skills/dd-map-codebase/SKILL.md), [`/dd-review-tooling`](skills/dd-review-tooling/SKILL.md), [`/dd-review-agentic-setup`](skills/dd-review-agentic-setup/SKILL.md), [`/dd-frontend-design`](skills/dd-frontend-design/SKILL.md) |

## Planning

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-draft-plan`](skills/dd-draft-plan/SKILL.md) | Produces a plan at `.daily-dev/plans/<slug>.md`: guided discussion then draft | [`/dd-survey-patterns`](skills/dd-survey-patterns/SKILL.md), [`/dd-bakeoff`](skills/dd-bakeoff/SKILL.md), [`/dd-prototype`](skills/dd-prototype/SKILL.md), [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md), [`/dd-write-adr`](skills/dd-write-adr/SKILL.md) |
| [`/dd-idea-refinement`](skills/dd-idea-refinement/SKILL.md) | Explore and stress-test an idea before planning: divergent options, perspective challenge, one-pager at `.daily-dev/ideas/<slug>.md` | [`/dd-planning`](skills/dd-planning/SKILL.md), [`/dd-prototype`](skills/dd-prototype/SKILL.md), [`/dd-assess-adoption`](skills/dd-assess-adoption/SKILL.md) |
| [`/dd-prototype`](skills/dd-prototype/SKILL.md) | Build throwaway static HTML variants so the user can try competing options before planning, then record the chosen one | [`/dd-frontend-design`](skills/dd-frontend-design/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md) |
| [`/dd-draft-spec`](skills/dd-draft-spec/SKILL.md) | Guided discussion that produces a spec at `.daily-dev/specs/<slug>.md` | [`/dd-prototype`](skills/dd-prototype/SKILL.md), [`/dd-bakeoff`](skills/dd-bakeoff/SKILL.md), [`/dd-assess-adoption`](skills/dd-assess-adoption/SKILL.md) |
| [`/dd-draft-shells`](skills/dd-draft-shells/SKILL.md) | Decompose a spec into shells with YAML frontmatter and structured wiring invariants (Produces, Consumes, Covers) | |
| [`/dd-expand-shell`](skills/dd-expand-shell/SKILL.md) | Expand a shell with fresh pattern survey, concrete references, and verification | [`/dd-survey-patterns`](skills/dd-survey-patterns/SKILL.md) |
| [`/dd-refine-plan`](skills/dd-refine-plan/SKILL.md) | Iterative review loop over a planning artifact (plan, shells, or spec) until stable: review → evaluate → apply → re-run | [`/dd-review-plan`](skills/dd-review-plan/SKILL.md), [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-apply-findings`](skills/dd-apply-findings/SKILL.md) |
| [`/dd-review-plan`](skills/dd-review-plan/SKILL.md) | Review planning artifacts (plan, shells, or spec): internal review and peer review in parallel | [`/dd-peer-review`](skills/dd-peer-review/SKILL.md) |
| [`/dd-implement-plan`](skills/dd-implement-plan/SKILL.md) | Execute a plan file: pre-implementation prep, hand off to `/dd-implement` | [`/dd-implement`](skills/dd-implement/SKILL.md) |
| [`/dd-pick-next-shell`](skills/dd-pick-next-shell/SKILL.md) | Pick the next shell and carry it through planning: expand, refine, self-improve, halt | [`/dd-expand-shell`](skills/dd-expand-shell/SKILL.md), [`/dd-refine-plan`](skills/dd-refine-plan/SKILL.md), [`/dd-self-improve`](skills/dd-self-improve/SKILL.md) |
| [`/dd-pick-next-issue`](skills/dd-pick-next-issue/SKILL.md) | Pick the most popular open GitHub issue and plan it | [`/dd-planning`](skills/dd-planning/SKILL.md) |
| [`/dd-suggest-features`](skills/dd-suggest-features/SKILL.md) | Turn SWOT, audit, or GitHub issue-theme findings into a ranked feature backlog, then record or plan the chosen items | [`/dd-note-improvement`](skills/dd-note-improvement/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md) |
| [`/dd-survey-patterns`](skills/dd-survey-patterns/SKILL.md) | Survey the codebase for analogous features, reusable utilities, and convention anchors | |
| [`/dd-bakeoff`](skills/dd-bakeoff/SKILL.md) | Develop independent competing solutions for a consequential fork, judge them blind, and select one only when verified evidence supports it; decision record at `.daily-dev/bakeoffs/<date>-<slug>.md` | [`/dd-idea-refinement`](skills/dd-idea-refinement/SKILL.md), [`/dd-optimize`](skills/dd-optimize/SKILL.md), [`/dd-prototype`](skills/dd-prototype/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md), [`/dd-write-adr`](skills/dd-write-adr/SKILL.md) |
| [`/dd-write-adr`](skills/dd-write-adr/SKILL.md) | Record one durable decision as a numbered ADR at `.daily-dev/adr/NNNN-<slug>.md` or in the repository's existing series, keep the ADR index, and change a record's status when it is accepted, deprecated, or superseded | |
| [`/dd-ideate`](skills/dd-ideate/SKILL.md) | Generate grounded ideas for what to build or improve next in an area: axes, six parallel frames, fresh-context verification, 5-7 survivors at `.daily-dev/ideas/<slug>-ideation.md` | [`/dd-idea-refinement`](skills/dd-idea-refinement/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md) |
| [`/dd-draft-strategy`](skills/dd-draft-strategy/SKILL.md) | Write or update the repository's product strategy document through an interview where the user supplies every answer |  |

## Code

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-swot-analysis`](skills/dd-swot-analysis/SKILL.md) | Evidence-based SWOT analysis across eight dimensions, with an optional baseline gap section, written to `.daily-dev/swot.md`, plus HTML when settings ask for it | [`/dd-frontend-design`](skills/dd-frontend-design/SKILL.md) |
| [`/dd-map-codebase`](skills/dd-map-codebase/SKILL.md) | Deep architecture report: parallel inspections across structure, stack, APIs, patterns, data flow, dependencies, testing | [`/dd-frontend-design`](skills/dd-frontend-design/SKILL.md) |
| [`/dd-create-threat-model`](skills/dd-create-threat-model/SKILL.md) | Analyze a codebase and produce a threat model at `.daily-dev/threat-model.md` | |
| [`/dd-review-code`](skills/dd-review-code/SKILL.md) | Review code for bugs, security, API usage, API contracts, data migrations, consistency, simplicity, test coverage, failure scenarios, or plan conformance: internal review(s) and peer review in parallel | [`/dd-peer-review`](skills/dd-peer-review/SKILL.md), [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-find-dead-code`](skills/dd-find-dead-code/SKILL.md) | Identify unused code via parallel analysis | [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-investigate`](skills/dd-investigate/SKILL.md) |
| [`/dd-optimize`](skills/dd-optimize/SKILL.md) | Improve a measured metric through small experiments, each kept only when it beats the measured noise and passes the gates | [`/dd-commit-rules`](skills/dd-commit-rules/SKILL.md) |
| [`/dd-polish-code`](skills/dd-polish-code/SKILL.md) | Iterative quality loop: stage → format → lint → test → review → evaluate → apply → smoke test → re-run until stable | [`/dd-stage`](skills/dd-stage/SKILL.md), [`/dd-review-code`](skills/dd-review-code/SKILL.md), [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-apply-findings`](skills/dd-apply-findings/SKILL.md), [`/dd-smoke-test`](skills/dd-smoke-test/SKILL.md), [`/dd-investigate`](skills/dd-investigate/SKILL.md) |
| [`/dd-simplify-code`](skills/dd-simplify-code/SKILL.md) | Simplify code and fix quality issues; report first on a review request | |
| [`/dd-simplify-docs`](skills/dd-simplify-docs/SKILL.md) | Review code comments and markdown docs for unnecessary content and fix issues | [`/dd-plain-prose`](skills/dd-plain-prose/SKILL.md) |
| [`/dd-document-code`](skills/dd-document-code/SKILL.md) | Add or fix docstrings and API doc comments in the project's convention, check their examples, and report public-API documentation coverage | [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-implement`](skills/dd-implement/SKILL.md) | Standard implementation flow: load code-style rules, make the change, preview UI/UX changes, run `/dd-finalize` | [`/dd-code-style`](skills/dd-code-style/SKILL.md), [`/dd-preview`](skills/dd-preview/SKILL.md), [`/dd-finalize`](skills/dd-finalize/SKILL.md), [`/dd-investigate`](skills/dd-investigate/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md), [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-investigate`](skills/dd-investigate/SKILL.md) | Systematic root cause analysis for bugs and failures | [`/dd-consult-codex`](skills/dd-consult-codex/SKILL.md), [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-consult-oracle`](skills/dd-consult-oracle/SKILL.md), [`/dd-bakeoff`](skills/dd-bakeoff/SKILL.md) |

## Testing

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-tdd`](skills/dd-tdd/SKILL.md) | Test-driven development in vertical slices: red-green-refactor, refactoring only on green | [`/dd-investigate`](skills/dd-investigate/SKILL.md), [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-create-test-plan`](skills/dd-create-test-plan/SKILL.md) | Generate a structured test plan at `.daily-dev/test-plan.md` with four escalating levels | |
| [`/dd-smoke-test`](skills/dd-smoke-test/SKILL.md) | Launch the app and verify changes manually | [`/agent-browser`](https://github.com/vercel-labs/agent-browser), [`/dd-investigate`](skills/dd-investigate/SKILL.md) |
| [`/dd-preview`](skills/dd-preview/SKILL.md) | Stand up the live app and hand it to the user to judge a UI/UX change firsthand | |
| [`/dd-polish-ui`](skills/dd-polish-ui/SKILL.md) | Put a working feature on its dev server and turn the user's observations into bounded UX edits with hot reload; residuals beyond polish are listed, edits committed locally without pushing | [`/dd-stage-commit`](skills/dd-stage-commit/SKILL.md), [`/dd-note-improvement`](skills/dd-note-improvement/SKILL.md) |
| [`/dd-exploratory-test`](skills/dd-exploratory-test/SKILL.md) | Multi-level exploratory testing: basic, complex, adversarial, and cross-cutting scenarios | [`/dd-create-test-plan`](skills/dd-create-test-plan/SKILL.md), [`/dd-smoke-test`](skills/dd-smoke-test/SKILL.md), [`/agent-browser`](https://github.com/vercel-labs/agent-browser), [`/dd-investigate`](skills/dd-investigate/SKILL.md) |

## Dependencies and Tooling

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-review-dependencies`](skills/dd-review-dependencies/SKILL.md) | Detect outdated or vulnerable dependencies | [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-update-dependencies`](skills/dd-update-dependencies/SKILL.md) | Smart dependency upgrades with breaking change research | [`/dd-review-dependencies`](skills/dd-review-dependencies/SKILL.md), [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-assess-adoption`](skills/dd-assess-adoption/SKILL.md) | Verdict on adopting, migrating to, or comparing an external tool, or on whether a CVE or deprecation reaches the project: Adopt, Trial, Hold, Reject, or Not-our-problem, backed by verified project and outside evidence | |
| [`/dd-review-tooling`](skills/dd-review-tooling/SKILL.md) | Detect dev tooling gaps across linters, formatters, hooks, test runners, task runners, and CI/CD, plus deviations from the development standard per `standards.mode` | [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) |
| [`/dd-setup-project`](skills/dd-setup-project/SKILL.md) | Scaffold or complete a repository's tooling from the development standard after approving a plan, then run the new checks | [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md), [`/dd-config`](skills/dd-config/SKILL.md) |
| [`/dd-review-agentic-setup`](skills/dd-review-agentic-setup/SKILL.md) | Detect agentic coding infrastructure: CLAUDE.md, AGENTS.md, skills, MCP, hooks, permissions, cross-tool compatibility | |

## Findings

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-interpret-feedback`](skills/dd-interpret-feedback/SKILL.md) | Parallel internal + codex interpretation of third-party feedback | [`/dd-peer-review`](skills/dd-peer-review/SKILL.md) |
| [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md) | Triage review feedback with adversarial verification | |
| [`/dd-apply-findings`](skills/dd-apply-findings/SKILL.md) | Apply findings from evaluations or reviews | [`/dd-note-improvement`](skills/dd-note-improvement/SKILL.md) |
| [`/dd-resolve-findings`](skills/dd-resolve-findings/SKILL.md) | Choose implementation path (direct or plan) for evaluated findings and dispatch | [`/dd-code-style`](skills/dd-code-style/SKILL.md), [`/dd-apply-findings`](skills/dd-apply-findings/SKILL.md), [`/dd-finalize`](skills/dd-finalize/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md) |
| [`/dd-create-issues`](skills/dd-create-issues/SKILL.md) | File findings from an audit, the improvements backlog, or the conversation as GitHub issues: check for existing issues, draft, confirm, create | [`/dd-github-voice`](skills/dd-github-voice/SKILL.md) |

## Git and GitHub

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-stage`](skills/dd-stage/SKILL.md) | Stage implementation changes with precise file selection | |
| [`/dd-stage-commit`](skills/dd-stage-commit/SKILL.md) | Stage files and commit in one step | [`/dd-stage`](skills/dd-stage/SKILL.md), [`/dd-commit-staged`](skills/dd-commit-staged/SKILL.md) |
| [`/dd-stage-commit-push`](skills/dd-stage-commit-push/SKILL.md) | Stage, commit, and push in one step | [`/dd-stage-commit`](skills/dd-stage-commit/SKILL.md) |
| [`/dd-rebase`](skills/dd-rebase/SKILL.md) | Rebase onto the target branch: stop at conflicts by default, resolve them on request, then run the tests | [`/dd-investigate`](skills/dd-investigate/SKILL.md) |
| [`/dd-commit-staged`](skills/dd-commit-staged/SKILL.md) | Commit already-staged files with good message | [`/dd-commit-rules`](skills/dd-commit-rules/SKILL.md) |
| [`/dd-commit-staged-push`](skills/dd-commit-staged-push/SKILL.md) | Commit already-staged files and push | [`/dd-commit-staged`](skills/dd-commit-staged/SKILL.md) |
| [`/dd-ship`](skills/dd-ship/SKILL.md) | Commit, push, and optionally create or update a PR | [`/dd-create-pr`](skills/dd-create-pr/SKILL.md), [`/dd-update-pr`](skills/dd-update-pr/SKILL.md), [`/dd-commit-rules`](skills/dd-commit-rules/SKILL.md), [`/dd-bump-version`](skills/dd-bump-version/SKILL.md), [`/dd-watch-pr`](skills/dd-watch-pr/SKILL.md) |
| [`/dd-split-and-ship`](skills/dd-split-and-ship/SKILL.md) | Ship split plan as separate branches, commits, and PRs | [`/dd-create-pr`](skills/dd-create-pr/SKILL.md), [`/dd-update-pr`](skills/dd-update-pr/SKILL.md), [`/dd-commit-rules`](skills/dd-commit-rules/SKILL.md), [`/dd-watch-pr`](skills/dd-watch-pr/SKILL.md) |
| [`/dd-review-pr`](skills/dd-review-pr/SKILL.md) | PR review: fetch comments, detect base branch, run code review, evaluate findings, dispatch to implementation | [`/dd-fetch-pr-comments`](skills/dd-fetch-pr-comments/SKILL.md), [`/dd-review-code`](skills/dd-review-code/SKILL.md), [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-resolve-findings`](skills/dd-resolve-findings/SKILL.md) |
| [`/dd-create-pr`](skills/dd-create-pr/SKILL.md) | Draft and create a GitHub PR | [`/dd-github-voice`](skills/dd-github-voice/SKILL.md) |
| [`/dd-update-pr`](skills/dd-update-pr/SKILL.md) | Update existing PR title and description | [`/dd-github-voice`](skills/dd-github-voice/SKILL.md) |
| [`/dd-fetch-pr-comments`](skills/dd-fetch-pr-comments/SKILL.md) | Read-only summary of unresolved PR comments | |
| [`/dd-resolve-pr-comments`](skills/dd-resolve-pr-comments/SKILL.md) | Evaluate, fix, answer, and reply to PR comments (including reviewer questions) | [`/dd-interpret-feedback`](skills/dd-interpret-feedback/SKILL.md), [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-resolve-findings`](skills/dd-resolve-findings/SKILL.md), [`/dd-answer-reviewer-questions`](skills/dd-answer-reviewer-questions/SKILL.md), [`/dd-reply-to-pr-threads`](skills/dd-reply-to-pr-threads/SKILL.md), [`/dd-reply-to-pr-conversation`](skills/dd-reply-to-pr-conversation/SKILL.md) |
| [`/dd-watch-pr`](skills/dd-watch-pr/SKILL.md) | Watch an open PR until it looks merge-ready: feedback first, CI failures sorted by cause, real ones investigated and fixed; never merges | [`/dd-resolve-pr-comments`](skills/dd-resolve-pr-comments/SKILL.md), [`/dd-investigate`](skills/dd-investigate/SKILL.md), [`/dd-stage-commit-push`](skills/dd-stage-commit-push/SKILL.md), [`/dd-update-pr`](skills/dd-update-pr/SKILL.md) |
| [`/dd-answer-reviewer-questions`](skills/dd-answer-reviewer-questions/SKILL.md) | Recall implementation reasoning and compose raw answers to reviewer questions | [`/dd-recall-reasoning`](skills/dd-recall-reasoning/SKILL.md) |
| [`/dd-reply-to-pr-threads`](skills/dd-reply-to-pr-threads/SKILL.md) | Draft, confirm, and post PR thread replies; re-fetches resolution state to skip auto-resolved threads | [`/dd-github-voice`](skills/dd-github-voice/SKILL.md) |
| [`/dd-reply-to-pr-conversation`](skills/dd-reply-to-pr-conversation/SKILL.md) | Draft, confirm, and post a single conversational reply to PR issue comments, addressing tracked items as natural prose | [`/dd-github-voice`](skills/dd-github-voice/SKILL.md) |
| [`/dd-worktree`](skills/dd-worktree/SKILL.md) | Set up an isolated git worktree for new work or an existing branch, PR, or commit, and remove it safely |  |

## External Tools

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-peer-review`](skills/dd-peer-review/SKILL.md) | Independent peer review via Codex (code, plans, specs, shells, feedback) | [`/dd-codex-exec`](skills/dd-codex-exec/SKILL.md) |
| [`/dd-codex-review`](skills/dd-codex-review/SKILL.md) | Code review via Codex CLI | [Codex CLI](https://github.com/openai/codex) |
| [`/dd-consult-codex`](skills/dd-consult-codex/SKILL.md) | Multi-turn consultation with Codex CLI | [Codex CLI](https://github.com/openai/codex) |
| [`/dd-consult-oracle`](skills/dd-consult-oracle/SKILL.md) | Consult ChatGPT Pro when completely stuck (requires setup) | [ChatGPT Pro](https://chatgpt.com/) |
| [`/dd-codex-exec`](skills/dd-codex-exec/SKILL.md) | Autonomous task execution via Codex CLI | [Codex CLI](https://github.com/openai/codex) |

## Rules and Style

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-code-style`](skills/dd-code-style/SKILL.md) | Enforce mirror, reuse, and symmetry principles | |
| [`/dd-dev-standards`](skills/dd-dev-standards/SKILL.md) | Apply Daily-Dev's toolchain, check, dependency, and CI defaults where the project has made no choice, per `standards.mode` | |
| [`/dd-frontend-design`](skills/dd-frontend-design/SKILL.md) | Design guidelines for distinctive, production-grade frontend interfaces | |
| [`/dd-github-voice`](skills/dd-github-voice/SKILL.md) | Shared writing style rules for GitHub-facing output (PR comments, descriptions, titles) | [`/dd-plain-prose`](skills/dd-plain-prose/SKILL.md) |
| [`/dd-plain-prose`](skills/dd-plain-prose/SKILL.md) | Shared prose style: seven sentence tests, a catalog of AI writing tells, and edit limits; author, edit, and detect modes | |
| [`/dd-commit-rules`](skills/dd-commit-rules/SKILL.md) | Shared commit message rules and technical constraints | |
| [`/dd-changelog-rules`](skills/dd-changelog-rules/SKILL.md) | Shared changelog conventions and formatting rules | [`/dd-plain-prose`](skills/dd-plain-prose/SKILL.md) |

## Knowledge and Maintenance

| Skill | What It Does | Uses |
|---|---|---|
| [`/dd-self-improve`](skills/dd-self-improve/SKILL.md) | Extract session learnings to CLAUDE.md/AGENTS.md, memory, or skills | [`/dd-note-improvement`](skills/dd-note-improvement/SKILL.md), [`/dd-create-skill`](skills/dd-create-skill/SKILL.md), [`/dd-contribute-daily-dev`](skills/dd-contribute-daily-dev/SKILL.md), [`/dd-playbook`](skills/dd-playbook/SKILL.md) |
| [`/dd-refresh-knowledge`](skills/dd-refresh-knowledge/SKILL.md) | Audit CLAUDE.md, rules, auto memory, and project skills against the current tree: one outcome per note (Keep, Update, Consolidate, Replace, Delete), edits applied after approval | [`/dd-create-skill`](skills/dd-create-skill/SKILL.md), [`/dd-playbook`](skills/dd-playbook/SKILL.md) |
| [`/dd-retro`](skills/dd-retro/SKILL.md) | Retrospective over several past sessions: find friction that repeats, propose the few fixes worth making, commit each approved one alone, and grade earlier fixes through a ledger | [`/dd-commit-staged`](skills/dd-commit-staged/SKILL.md), [`/dd-note-improvement`](skills/dd-note-improvement/SKILL.md), [`/dd-playbook`](skills/dd-playbook/SKILL.md) |
| [`/dd-note-improvement`](skills/dd-note-improvement/SKILL.md) | Capture out-of-scope improvement ideas to `.daily-dev/improvements.md` | |
| [`/dd-implement-improvements`](skills/dd-implement-improvements/SKILL.md) | Validate improvements and run one lane per session (direct, investigate, or plan) | [`/dd-implement`](skills/dd-implement/SKILL.md), [`/dd-investigate`](skills/dd-investigate/SKILL.md), [`/dd-planning`](skills/dd-planning/SKILL.md) |
| [`/dd-recall-reasoning`](skills/dd-recall-reasoning/SKILL.md) | Recall implementation reasoning from past Claude Code transcripts for a commit or file location | |
| [`/dd-create-handoff`](skills/dd-create-handoff/SKILL.md) | Write a handoff file at `.daily-dev/handoff/<YYYY-MM-DD>-<slug>.md` capturing task, status, open decisions, in-flight changes, and next step | [`/dd-plain-prose`](skills/dd-plain-prose/SKILL.md) |
| [`/dd-resume-handoff`](skills/dd-resume-handoff/SKILL.md) | Resume from the latest handoff in `.daily-dev/handoff/`: verify its claims against the repo, rebuild the task list, confirm the next step | |
| [`/dd-explain-this`](skills/dd-explain-this/SKILL.md) | Explain whatever the user is pointing at in plain language: a pending question, code, an error, output, or an artifact | [`/dd-recall-reasoning`](skills/dd-recall-reasoning/SKILL.md) |
| [`/dd-understand-change`](skills/dd-understand-change/SKILL.md) | Teach the user to deeply understand a change through interactive tutoring: restate, drill why/what/how, and quiz until mastery | |
| [`/dd-create-skill`](skills/dd-create-skill/SKILL.md) | Create or update a skill with proper structure | [`/dd-evaluate-findings`](skills/dd-evaluate-findings/SKILL.md), [`/dd-apply-findings`](skills/dd-apply-findings/SKILL.md) |
| [`/dd-draft-standards`](skills/dd-draft-standards/SKILL.md) | Draft or update `CODING_STANDARDS.md` and `REVIEW.md` from the repository's PR history and fix commits, admitting a rule only on evidence | [`/dd-plain-prose`](skills/dd-plain-prose/SKILL.md) |
| [`/dd-playbook`](skills/dd-playbook/SKILL.md) | Create and maintain the repository's playbook: team rules grouped by development stage in `<artifacts>/playbook/`, readable by every agent and person, with shipped common rules, optional packs, and pointers from `CLAUDE.md` and `AGENTS.md` | |
| [`/dd-create-project-skills`](skills/dd-create-project-skills/SKILL.md) | Scan the codebase and generate project-specific skills that capture inferred conventions | [`/dd-create-skill`](skills/dd-create-skill/SKILL.md) |
| [`/dd-update-daily-dev`](skills/dd-update-daily-dev/SKILL.md) | Update Daily-Dev skills with always-latest instructions fetched from GitHub | |
| [`/dd-help`](skills/dd-help/SKILL.md) | Recommend the next Daily-Dev skill from where the work stands or a stated goal, tell apart skills that sound alike, and point to fixes for common problems; never runs anything | |
| [`/dd-check-daily-dev`](skills/dd-check-daily-dev/SKILL.md) | Check the Daily-Dev installation: prerequisites, repo, config and pending migrations, installed skills, settings, optional hooks; report, then fix the chosen problems | [`/dd-update-daily-dev`](skills/dd-update-daily-dev/SKILL.md) |
| [`/dd-config`](skills/dd-config/SKILL.md) | Show, explain, or change Daily-Dev settings (user, team, and local layers), and prepare a repository for them | |
| [`/dd-migrate-daily-dev-files`](skills/dd-migrate-daily-dev-files/SKILL.md) | Migrate legacy files in `.daily-dev/` to current formats (plans/shells layout, improvements.md Type values) | |
| [`/dd-contribute-daily-dev`](skills/dd-contribute-daily-dev/SKILL.md) | Submit daily-dev skill improvements back to upstream | [`/dd-commit-rules`](skills/dd-commit-rules/SKILL.md), [`/dd-github-voice`](skills/dd-github-voice/SKILL.md), [`/dd-create-skill`](skills/dd-create-skill/SKILL.md), [`/dd-update-daily-dev`](skills/dd-update-daily-dev/SKILL.md) |
| [`/dd-create-changelog`](skills/dd-create-changelog/SKILL.md) | Create a CHANGELOG.md with version history backfilled from GitHub releases or git tags | [`/dd-changelog-rules`](skills/dd-changelog-rules/SKILL.md) |
| [`/dd-update-changelog`](skills/dd-update-changelog/SKILL.md) | Update the Unreleased section of CHANGELOG.md based on current changes (no-op if no changelog) | [`/dd-changelog-rules`](skills/dd-changelog-rules/SKILL.md) |
| [`/dd-bump-version`](skills/dd-bump-version/SKILL.md) | Bump the project version: find version files, propose a semver level from changes since the last tag, update files and lock files, move the changelog's Unreleased entries; no commit or tag | [`/dd-changelog-rules`](skills/dd-changelog-rules/SKILL.md) |
| [`/dd-recap`](skills/dd-recap/SKILL.md) | Recap what happened in the repository over a window (catch me up, standup prep): grouped commits, PRs when `gh` responds, quoted reasons |  |
