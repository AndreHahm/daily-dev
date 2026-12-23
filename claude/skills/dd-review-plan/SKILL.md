---
name: dd-review-plan
description: "Review a planning artifact (plan, shells, or spec) by running internal and peer reviews in parallel and returning combined findings. Use when the user asks to \"review my plan\", \"review my shells\", \"review my spec\", \"check my plan\", \"check my shells\", \"check my spec\", \"critique my plan\", \"critique my shells\", \"critique my spec\", or wants feedback on a planning artifact."
---

# Review Plan

Review a planning artifact against type-specific criteria. Runs internal review and `/dd-peer-review` in parallel by default. Returns combined structured findings.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then use the TaskList tool and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Step 1: Determine Artifact Type and Resolve

### Determine Artifact Type

1. **Explicit argument** — If the user specified a type (e.g., "review shells", "review spec"), use it. No argument defaults to **plan**.
2. **Conversation context** — If artifact text or a path is already in context, infer the type.
3. **Auto-detect** — Check `<artifacts>/` for existing artifacts. If multiple types exist, pick the one with the most recently modified file.

### Resolve the Artifact

#### Plan (default)

1. **Plan text in conversation** — use it
2. **Explicit path** — read it
3. **Explicit slug** — resolve to `<artifacts>/plans/<slug>.md`
4. **Single file** — Glob `<artifacts>/plans/*.md`. If exactly one file exists, use it
5. **Most recent** — most recently modified file
6. **Legacy fallback** — `.daily-dev/plan.md` if `<artifacts>/plans/` does not exist
7. **Nothing found** — stop and state that no artifact was found to review

Then find the plan's source spec: the spec the plan names, such as the `spec` field in its frontmatter (a plan expanded from a shell records its spec there) or a `Drafted from <spec path>.` line opening its Context (a plan drafted from a spec records it there), or else `<artifacts>/specs/<plan slug>.md` when it exists. That fallback applies only when the plan slug and the spec slug match exactly, as they do for a plan drafted from a spec; a plan slug with a shell suffix finds its spec only through the `spec` field. Note its path for Step 2; with none, the plan has no source spec.

#### Shells

1. **Shell text in conversation** — use it
2. **Explicit spec slug** — Glob `<artifacts>/shells/<slug>-*.md`
3. **Explicit spec path** — derive slug from filename, glob as above
4. **Single spec** — Glob `<artifacts>/specs/*.md`. If exactly one, derive slug and glob for shells
5. **Most recent spec** — most recently modified spec, derive slug and glob
6. **Nothing found** — stop and state that no artifact was found to review

For shells, read each shell file and parse its YAML frontmatter (`spec`, `depends_on`). Read the source spec from the `spec` field.

#### Spec

1. **Spec text in conversation** — use it
2. **Explicit path** — read it
3. **Explicit slug** — resolve to `<artifacts>/specs/<slug>.md`
4. **Single file** — Glob `<artifacts>/specs/*.md`. If exactly one, use it
5. **Most recent** — most recently modified
6. **Legacy fallback** — `.daily-dev/spec.md` if `<artifacts>/specs/` does not exist
7. **Nothing found** — stop and state that no artifact was found to review

If multiple candidates exist, pick the most recently modified.

## Step 2: Run Reviews in Parallel

Before launching any subagent, read the settings: run `.daily-dev/bin/dd-config get subagents.claude.model subagents.claude.effort peerReview.mode` from the repository root, using `subagents.claude.model` (default `opus`) and `subagents.claude.effort` (default unset). Every Agent call in this skill passes that model as `model`, or omits `model` when the value is `inherit`, and passes the effort as `effort` when one is set. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If the host rejects the configured model, retry that call once without `model` and say so. When `peerReview.mode` (default `auto`) is `off`, skip the peer review as when the request asks to skip it, unless this run's request asks for a peer review, and say in the output that settings turned it off.

Read the reference file for the resolved type:

- **Plan** — [references/plan-review.md](references/plan-review.md)
- **Shells** — [references/shells-review.md](references/shells-review.md)
- **Spec** — [references/spec-review.md](references/spec-review.md)

When `<artifacts>/playbook/PLAYBOOK.md` exists, read it as it stands in the repository and follow its loading section for the `plan` stage with the files the artifact plans to touch, and keep each selected rule file's path and text for both reviews below: a violated active `must` rule is a finding graded on the reference's scale that cites the rule ID, and a `should` or `proposed` rule a P3 suggestion that cites it. The artifact is not a code diff, so no base commit applies.

Skip peer review when the caller asked (e.g., "without peer review", "no peer", "internal only"). For shells, the internal review focuses on structural wiring and skips the project context read.

Use the Agent tool to launch all agents below in a single assistant message so they run concurrently. Each Agent call uses the subagent `model` and `effort` from the settings and does not set `run_in_background`. That is two Agent tool calls when peer review is active (one internal + one peer), or one Agent tool call when peer review is skipped.

- **Internal Agent:** Pass the artifact text, the reference file's content, for a plan the source spec path from Step 1 or that it has none, and the user's request for the work, quoted, when the conversation holds it, and each playbook rule file with its path and the grading above when the playbook applies; the subagent reads project context (CLAUDE.md, relevant codebase files) before applying criteria, then returns findings in the output format below.
- **Peer review Agent (unless skipping):** Launch an Agent tool call whose prompt instructs the subagent to invoke `/dd-peer-review` via the Skill tool with a request describing: (a) the artifact under review, for a plan the source spec path from Step 1 or that it has none, and the user's request for the work, quoted, when the conversation holds it, and each playbook rule file with its path and the grading above when the playbook applies; (b) the criteria live in `<skill-dir>/references/<type>-review.md` (the absolute path, with `<skill-dir>` the folder this skill was loaded from) for the resolved type from Step 1 — the reviewer should read that file directly and use its priority scale; (c) the Overall Verdict should use the `Readiness: <ready | needs revision>` label. The prompt must also state explicitly that the subagent's final assistant message must contain the verbatim findings text `/dd-peer-review` produced.

Aggregate findings with attribution (reviewer: "internal" or "peer"). Present them in the output format below.

Then use the TaskList tool and proceed to any remaining task.

## Output Format

Return findings as a numbered list. For each finding:

```
### [P<N>] <title (imperative, ≤80 chars)>

**Section:** <plan section, shell number(s), or spec section>
**Reviewer:** <internal | peer>

<one paragraph explaining the issue and its impact>
```

After all findings, add:

```
## Overall Verdict

**Readiness:** <ready | needs revision>

<1-3 sentence assessment>
```

If there are no qualifying findings, state so and explain briefly.

## Rules

- Present findings grouped by priority.
