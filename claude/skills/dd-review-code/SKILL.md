---
name: dd-review-code
description: "Review code for bugs, security vulnerabilities, API misuse, breaking changes to public interfaces, unsafe data migrations, consistency issues, simplicity problems, test coverage gaps, failure scenarios, or drift from its plan by running internal reviews and a peer review in parallel and returning combined findings. Single-concern with a type argument, or full review with no argument. Use when the user asks to \"review my code\", \"full code review\", \"review my changes\", \"check for bugs\", \"scan for bugs\", \"review correctness\", \"security audit\", \"find vulnerabilities\", \"review security\", \"check API usage\", \"verify against docs\", \"check for breaking changes\", \"review API contract\", \"review migration\", \"check migration safety\", \"check for cross-file duplication\", \"review consistency\", \"check for code reuse\", \"review simplicity\", \"find untested code\", \"review test coverage\", \"adversarial review\", \"try to break this\", \"check against the plan\", or \"plan conformance\"."
---

# Review Code

Review code against type-specific criteria. Runs internal reviews and `/dd-peer-review` in parallel by default. Returns combined structured findings.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

**Types:** `correctness`, `security`, `api-usage`, `api-contract`, `data-migration`, `consistency`, `simplicity`, `coverage`, `adversarial`, `plan-conformance`

With a type argument, runs a single-concern internal review plus the peer review, unless settings turn peer review off. With no type argument, runs every type except `plan-conformance`, `api-usage`, `api-contract`, `data-migration`, and `coverage`, which join only when their Step 2 condition holds, plus the peer review.

## Step 1: Determine the Scope

Determine what to review:

- If a specific **diff command** was provided (e.g., `git diff --cached`, `git diff main...HEAD`), use that.
- If a **file list or directory** was provided, review those files directly (read the full files, not a diff).
- If **neither** was provided, default to diffing against the repository's default branch (detect via `gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name'`). If there are no changes against the default branch, stop and state that there is nothing to review.

When the request says the workspace does not hold the diff's code, read that code only from the diff and the sources the request names, never from workspace files, and read the review docs below at the base commit it names, through those sources when that commit is not local. Pass that limit, and any limit on running the code, to every review below. Branch-name plan matching does not apply then.

Also read the repository's review docs when they exist: `REVIEW.md` and `CODING_STANDARDS.md` at the root, and a `CODING_STANDARDS.md` in the directory of a file in scope or one of its parents. For a diff, read them as they stand on the commit the diff compares against (`git show <commit>:<path>`), so a change cannot loosen its own review. When a review doc excludes paths from review, such as generated or vendored files, leave the matching files out of the scope and keep their count and the doc's path for the output.

When `<artifacts>/playbook/PLAYBOOK.md` exists on the same commit as the review docs above, also follow its loading section for the `review` stage with the files in scope after those exclusions, reading `PLAYBOOK.md` itself, its rules table, and every rule file it selects as they stand on that commit, so a change cannot add, loosen, or remove the rules that review it. Leave out a selected file already read as a review doc. When the diff deletes or moves files under `<artifacts>/playbook/`, or changes `.daily-dev.json`, which can move the artifact root, say so in the output, because the rules read at the base are then not where the change leaves them. Keep each selected rule file's path and text for Step 2.

In diff mode, also run `git status --porcelain --untracked-files=all` (unless the workspace does not hold the diff's code) and note the untracked files in or near the directories the diff touches. A diff leaves untracked files out, so the output names them as not reviewed.

Write a 2-3 line intent summary of what the change is meant to do, drawn from the commit messages in scope, the conversation, and the PR title and body. Read the PR the request names (`gh pr view <number or URL> --json title,body`), or else the current branch's open PR (`gh pr view --json title,body`) only when the workspace holds the diff's code, since otherwise the current branch's PR describes other code. Include each limit the user set on the work, quoted in the user's words. When the request holds only a diff, derive it from the commit messages and the conversation. When none of these sources exists, say so in the summary instead of inferring intent from the code, since a reviewer would then judge the code against itself.

Find the plan the change implements: a plan path passed in, a plan named in the conversation, or else the single `<artifacts>/plans/*.md` file, not marked `status: done`, whose slug appears in the current branch name as whole hyphen- or slash-delimited segments. Branch matching applies only when the scope is a diff. Note how the plan was found; the `plan-conformance` reference rates findings by it, and the plan's settled decisions bind every type (Step 2). When `plan-conformance` was asked for by name and no single plan is found, ask the user for the plan path; if you cannot ask, report that the type could not run.

## Step 2: Run Reviews in Parallel

Before launching any subagent, read the settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort peerReview.mode standards.mode` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so. When `peerReview.mode` (default `auto`) is `off`, skip the peer review as when the request asks to skip it, unless this run's request asks for a peer review, and say in the output that settings turned it off. When `standards.mode` (default `greenfield`) is `advise` or `enforce` and the scope includes or changes code, tests, dependency manifests, build configuration, shell scripts, or CI workflows, run the `/dd-dev-standards` skill via the Skill tool before launching the reviews, only to measure against it: while it is loaded, change no file, ask no question, and write no report of its own. Only the internal reviewers receive the standard, so standards findings come from them and not from the peer review; when the repository leaves the JavaScript profile open, say so in the output. In `greenfield` mode the standard adds no findings.

Each active type maps to a criteria reference file:

- **Correctness** — [references/correctness-review.md](references/correctness-review.md)
- **Security** — [references/security-review.md](references/security-review.md)
- **API usage** — [references/api-usage-review.md](references/api-usage-review.md)
- **API contract** — [references/api-contract-review.md](references/api-contract-review.md)
- **Data migration** — [references/data-migration-review.md](references/data-migration-review.md)
- **Consistency** — [references/consistency-review.md](references/consistency-review.md)
- **Simplicity** — [references/simplicity-review.md](references/simplicity-review.md)
- **Coverage** — [references/coverage-review.md](references/coverage-review.md)
- **Adversarial** — [references/adversarial-review.md](references/adversarial-review.md)
- **Plan conformance** — [references/plan-conformance-review.md](references/plan-conformance-review.md)

Full review activates every type except five, each of which it adds only when its condition holds: `plan-conformance` when Step 1 found a plan, `api-usage` when the scope uses a third-party library, framework, or external API, whether by calling it, configuring it, or changing its version, `api-contract` when the scope changes a public interface that code outside the change, another service, or a user depends on (an exported function or type, an endpoint, a command-line flag or output, a configuration key, an event, or a file or message format), `data-migration` when the scope changes persisted data or how it is stored (a schema migration, a stored file, cache, or message format, or a backfill or transform of existing records), and `coverage` when the scope includes runtime behavior or the tests for it, not only docs, comments, or formatting. When it is unclear whether a condition holds, add the type. These conditions are the only reasons to leave a type out; scope size, agent cost, and overlap with another type or the peer review are not. Give the reason for each type left out in the output (see Output Format). A single-concern argument activates that one type, whatever the scope. Skip peer review when instructed (e.g., "without peer review", "no peer", "internal only").

When Step 1 found a plan, its Key Decisions marked *Settled by the user* bind every active type, because the user already weighed their trade-offs. Do not report a finding that only argues for an alternative to a settled decision or names a disadvantage of it. Report one only with evidence that the decision cannot work, such as a conflicting constraint or a missing capability, and quote the decision in a `**Plan:** <plan path>:<line> — <quoted plan text>` line after `**Reviewer:**`. This does not stop `plan-conformance` from flagging a change that diverges from a settled decision.

Use the Agent tool to launch all agents below in a single assistant message so they run concurrently. Each Agent call uses the subagent `model` and `effort` from the settings and does not set `run_in_background`. That is one Agent tool call per active type, plus one for the peer review unless it is skipped.

- **Internal Agent (one per active type):** Launch a separate Agent tool call for each active type. The subagent's prompt must include the scope, the intent summary from Step 1 (code that does something other than the stated intent, or breaks a limit the user set, is a high-value finding), the artifact root that `<artifacts>` stands for, the plan path, how it was found, and the settled-decision rule above (when Step 1 found a plan), the text of each playbook rule file from Step 1 with its path (a violated rule counts only when this type covers its subject: an active `must` rule is a finding graded on the reference's scale that cites the rule ID, a `should` or `proposed` rule is a P3 suggestion that cites it, and a linked source without rule IDs is graded like a review doc), the text of each review doc from Step 1 with its path (a subdirectory's `CODING_STANDARDS.md` applies only to files under that directory; a violated rule whose subject this type covers is a finding even when the reference criteria would not flag it; report a finding `REVIEW.md` excludes like any other and grade it on the reference's scale, since its exclusions, caps, and severity overrides are applied once at aggregation, but a `REVIEW.md` rule that a class of finding needs particular evidence binds this review), the path to the type's reference file (`<skill-dir>/references/<type>-review.md` (the absolute path, with `<skill-dir>` the folder this skill was loaded from)), the output format below, and this directive: read that reference file directly, apply its determination criteria as the bar for a real finding, then report every finding that clears that bar tagged with its priority. Coverage is the goal at this stage, so surface everything that qualifies and let the priority tags convey severity. The subagent must also return the Overall Verdict block for its type, using the verdict label from the reference file it read. When this step loaded the development standard, the prompt also gives the absolute path of each of its references that applies to the scope (`<standards-dir>/references/<name>.md`, with `<standards-dir>` the folder `/dd-dev-standards` was loaded from; when the repository leaves the JavaScript profile open, only `js-ts-common.md`, with a note that the profile is open) and this rule: a deviation from the standard whose subject this type covers (in diff mode, only one the change introduces) is a P3 suggestion in `advise` mode and a finding graded on the reference's scale in `enforce` mode, and a stricter project or organization policy is never a deviation.
- **Peer review Agent (unless skipping):** Launch an Agent tool call whose prompt instructs the subagent to invoke `/dd-peer-review` via the Skill tool with a request describing: (a) the scope to review and the intent summary from Step 1, with the same high-value rule for an intent mismatch as for the internal reviewers; (b) each active type as a separate review dimension so they are reviewed independently, with the plan path, how it was found, and the settled-decision rule above when Step 1 found a plan, the text of each playbook rule file from Step 1 with its path and the same grading as for the internal reviewers, and the text of each review doc from Step 1 with its path, combined with each dimension's criteria the same way as for the internal reviewers; (c) for each dimension, the criteria live in `<skill-dir>/references/<type>-review.md` (the absolute path, with `<skill-dir>` the folder this skill was loaded from) — the reviewer should read that file directly, use its priority scale and verdict label, quote the line each finding concerns verbatim in a `**Quote:**` line after `**File:**`, say how the search was done for a finding or dismissal that rests on something being absent, following the absence rule under Output Format, and include any extra metadata fields it specifies (e.g., `**Category:**`, `**Library:**`, `**Docs:**`, `**Interface:**`) between the `**Reviewer:**` line and the paragraph. The prompt must also state explicitly that the subagent's final assistant message must contain the verbatim findings text `/dd-peer-review` produced.

Aggregate the findings and per-type verdicts the subagents return, with attribution (reviewer: "internal" or "peer"; type; file path). Merge findings that cite the same playbook rule ID at the same location into one, keeping every reviewer and type that reported it. When Step 1 loaded playbook rules, the output lists each `must` rule in scope by ID as violated (citing its findings), compliant, or N/A when it does not fit the change. Then apply `REVIEW.md` once, to all of them: drop the findings its "what not to flag" excludes, set the P level where its severity definitions give one, and where it caps a class of finding, keep that class's highest-ranked findings. A policy written for Claude Code Review names the levels Important (a bug to fix before merging), Nit (a minor issue), and Pre-existing: for Important, keep a reviewer's P0 or P1 and raise a P2 or P3 to P1; read Nit as P3; and Pre-existing (a bug that was in the codebase before the change) is out of scope in diff mode, so drop it and count it with the removed findings, while in file scope it keeps the reviewer's grade (Claude Code docs, https://code.claude.com/docs/en/code-review-pull-requests#severity-levels, checked 2026-12-20). For each rule that removed or regraded findings, keep its count and the highest priority it touched, so a quiet review never looks cleaner than it was. Present the result in the output format below.

Then use the TaskList tool and proceed to any remaining task.

## Output Format

Return findings as a numbered list. For each finding:

```
### [P<N>] <title (imperative, ≤80 chars)>

**File:** `<file path>` (lines <start>-<end>)
**Quote:** `<the line or lines the finding is about, copied verbatim>`
**Reviewer:** <internal | peer> (<type>)

<one paragraph explaining the issue and its impact>
```

Copy the quote from a read of the file in this review, not from memory, a summary, or the diff's description; a claim that cannot be tied to a quoted line is not a finding. When the issue is something missing, quote the existing line nearest to where it belongs, such as the signature of the function that lacks it.

A finding or a dismissal that rests on something being absent ("unused", "nothing calls this", "never set") says how the search was done, and says so when it was a text search only, because reflection, string-keyed routes or dispatch, generated code, and callers outside the repository all escape one. A symbol that generated code defines is shown to exist by quoting the construct that generates it, so a search that finds no definition does not prove it missing.

The reference file may specify additional metadata fields (e.g., `**Category:**`, `**Library:**`, `**Docs:**`, `**Interface:**`). Include them between the `**Reviewer:**` line and the paragraph.

After all findings, place the Overall Verdict block each internal subagent returned for its type (each uses the verdict label from its reference file). That is one verdict block per active type. After the per-type verdicts, add a single combined `## Peer Review Verdict` block summarizing what the peer review returned, or saying that it was skipped and why. Then list each type the full review left out, with the one-line reason its condition did not hold. Last, list what was not reviewed: `N files excluded by <review doc path>` for each review doc that excluded paths, `N findings removed by <review doc path>: <rule> (highest P<N>)` or `N findings regraded by ...` for each policy rule Step 2 applied, the untracked files Step 1 noted, and, when the JavaScript profile was open, that standards findings for JavaScript and TypeScript rest only on the common reference, so the user knows they were left out rather than found clean.

```
## Overall Verdict — <type>

**<Verdict Label>:** <status>

<1-3 sentence assessment>
```

If there are no qualifying findings for a type, state so under that type's verdict block and explain briefly.

## Rules

- Present findings grouped by priority.
- In full code review mode, present findings in file order to minimize context switching.
