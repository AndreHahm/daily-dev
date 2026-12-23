---
name: dd-ideate
description: "Generate grounded ideas for what to build or improve next in an area, without needing prior findings: scan the repository (and the web when it helps), split the topic into axes, generate ideas in parallel through six frames, critique every idea with a fresh-context verifier, and write the 5-7 survivors to an ideas file in the artifact root. Use when the user asks to \"ideate on\", \"generate ideas for\", \"what should we build next in\", \"what could we improve in\", \"give me ideas for\", or \"surprise me with ideas\". For refining one idea already in hand, use $dd-idea-refinement; for a backlog from SWOT or audit findings, use $dd-suggest-features."
---

# Ideate

Find the few ideas about a topic that are worth pursuing: ground the topic in evidence, generate many ideas from different angles, critique all of them, and keep the survivors with their reasons.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Settle the subject
2. Ground the topic
3. Split the topic into axes
4. Generate ideas
5. Verify and select survivors
6. Write the ideas file
7. Choose the next step
8. Run the `$dd-idea-refinement` skill
9. Run the `$dd-planning` skill

## Step 1: Settle the Subject

Read the subject from the invocation input (the text after the skill name, from the user or a calling skill) and the conversation. The subject is identifiable when a reader seeing only the request would know what to ideate on: a feature, flow, module, document, workflow, or problem. A request that names only a quality or a category ("improvements", "quick wins", "bugs", or nothing) is not identifiable, even inside a repository. When a short phrase leaves real doubt, search the repository's file names and docs for it once: any footprint makes it identifiable.

When the subject is not identifiable:

- If you are a sub-agent, present this message: "No subject to ideate on: name a feature, flow, module, or problem, then run `$dd-ideate` again." Call `update_plan` with a step list that omits the remaining steps. Then update or check the active plan and proceed to any remaining task.
- Otherwise, use `request_user_input` to ask **What should the ideas be about?** with **Name a subject (Recommended)**, **Surprise me** (each generator picks the subject it finds most promising in the repository), and **Cancel**. On Cancel, call `update_plan` with a step list that omits the remaining steps, then update or check the active plan and proceed to any remaining task. Ask at most twice; ask nothing about solution direction, audience, or success criteria.

Then record, from the request:

- **Focus:** the part of the subject the user named, and any constraints. Ideas stay inside it.
- **Survivor count:** a number the user asked for ("top 3") or any total too small to spread across six frames; otherwise 5-7. A larger raw total ("50 ideas") is a generation total instead: divide it across the frames in Step 4.
- **Tactical scope:** words such as "polish", "cleanup", "quick wins", "small fixes", or "typos". Tactical scope waives the discussion floor (ideas need not be worth a team discussion), aims at 3-4 ideas per frame instead of 6-8, and allows at most 3 axes.
- **Grounding source:** the repository when the subject lives in it; otherwise what the user supplied. When the subject is outside the repository and the user supplied no description, link, or draft, use `request_user_input` (or, if you are a sub-agent, proceed and note that the grounding is thin) to ask for one.

State the subject, the focus, and which of these apply in one or two lines.

Then look for an earlier run on the same subject, so this one extends it instead of writing a near-duplicate: in a repository, list the `*-ideation.md` files in `<artifacts>/ideas/` whose **Date** is within the last 30 days, and keep any whose subject or focus overlaps this one (for Surprise me, one recent open-ended file). When one overlaps, use `request_user_input` to ask **Extend the existing ideas file?** with **Extend `<path>`** (Recommended), **Start a new file**, and **Cancel**; if you are a sub-agent, start a new file and name the overlapping one in its Notes. To extend, read the file, summarize what it already explored in one or two lines, pass its ranked and rejected ideas to the generators in Step 4 as already covered, and in Step 6 update that file in place: keep its earlier survivors and rejections, add the new ones, rank the survivors again together, add to its counts, and set its **Date** to today, so the 30-day window counts from the latest run. On Cancel, call `update_plan` with a step list that omits the remaining steps, then update or check the active plan and proceed to any remaining task.

## Step 2: Ground the Topic

Before spawning any sub-agent, read the sub-agent settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this skill passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so.

If you are a sub-agent, do not spawn agents: under Codex's default `agents.max_depth` of 1, a sub-agent cannot spawn its own. Instead, do each sub-agent's work in this skill yourself, one at a time, by reading the same reference file and using the same inputs, and record in the ideas file's Notes that neither the generation nor the verification was independent.

Decide the scouts first:

- **Repository scout:** when the grounding source is the repository.
- **Web scout:** when the topic reaches beyond the code itself (users, workflows, product behavior, or a problem others have solved). Skip it when the topic is wholly internal to the code, or when the user asked to skip outside research.

Tell the user in one line which agents this run will launch: the scouts chosen here, 6 generators in Step 4, up to 2 recovery generators, and 1 verifier in Step 5.

Spawn the chosen scouts as Codex sub-agents in parallel with `spawn_agent` (with the sub-agent settings), then collect their reports with `wait_agent`:

- **Repository scout.** Instruct it to read the absolute path of [references/repo-scout.md](references/repo-scout.md) in this skill's directory first. Pass the subject, the focus and constraints, the repository root, and the paths of any files the user named.
- **Web scout.** Instruct it to read the absolute path of [references/web-scout.md](references/web-scout.md) in this skill's directory first. Pass the subject, the focus, and a one-line description of the project; pass no code.

When the subject lives outside the repository, also read what the user supplied yourself. When a scout fails, retry it once; if it fails again, continue without it and record what is missing. Never wait on grounding that cannot arrive.

Consolidate the results into a grounding summary with these sections, omitting empty ones: **Current shape**, **Pain points and gaps**, **Leverage points**, **Goals and boundaries**, **User-named directives**, **User-named evidence**, **Outside context**, and **Gaps in grounding** (a scout skipped or failed, thin context).

## Step 3: Split the Topic into Axes

Split the topic into 3-5 axes: the parts of the subject to think about, where the frames in Step 4 are the ways to think. Without axes, parallel generators converge on the most obvious reading of the topic and leave the rest unexamined. Derive the axes from the grounding summary, with no further reads:

- **Orthogonal:** a single idea naturally falls on one axis. Merge axes that overlap.
- **Grounded:** drawn from this topic, not from a generic template applied to every topic.
- **Level:** all at the same scale; do not mix a whole page with one sentence on it.
- **In the topic's words:** names a reader of the topic would recognize.

Axes need not be components. Who acts (first-time user, maintainer, integrator) or how value accrues over time can cut a topic along lines a list of modules never shows; when the axes read like a directory listing, split again.

**Skip** when the user chose Surprise me, or when the subject is too small to split into 3 axes that meet these criteria (a single name, one narrow fix, or a topic whose parts are themselves the answer). Record the axes, or the reason for skipping, under **Topic axes** in the grounding summary.

## Step 4: Generate Ideas

Create a temporary directory with `mktemp -d "${TMPDIR:-/tmp}/daily-dev-ideate.XXXXXX"` for the candidate list.

Spawn all 6 generators as Codex sub-agents in parallel with `spawn_agent` (with the sub-agent settings), one per frame, then collect their reports with `wait_agent`. A finished agent holds its slot until closed, so close each scout and each generator with `close_agent`, when that tool is available, once its report is collected and before spawning into that slot. If 6 exceeds the configured `agents.max_threads`, spawn up to the cap, and spawn the rest as generators finish (and, in v1, are closed). Judge each agent by what `wait_agent` returned: a final status with its report, or a terminal error, means collected; an empty status after a timeout means it is still running, so call `wait_agent` again on every target not yet collected. The frames are Pain and friction; Inversion, removal, or automation; Assumption-breaking and reframing; Leverage and compounding; Cross-domain analogy; and Constraint-flipping. Each prompt instructs the generator to read the absolute path of [references/idea-generator.md](references/idea-generator.md) in this skill's directory first, and passes the same blocks in the same order:

- **Grounding:** the grounding summary and the repository root
- **Constraints:** the user's request, the focus, the user-named directives, and, when extending an earlier file, the ideas it already covers
- **Axes:** the axis list, or that the topic was not split
- **Task:** this generator's frame by name, the aim (6-8 ideas; 3-4 under tactical scope; or its share of a requested total), and whether the discussion floor applies. In Surprise me, add: "No subject was named. Through your frame, pick the subject in the grounding you find most promising and say why in the basis; different frames picking different subjects is the point."

When a generator fails, retry it once; if it fails again, continue and record the missing frame. When no generator returned any idea, so the merged list would be empty, the run cannot continue: report the blocker (which generators failed, and why), call `update_plan` with a step list that omits the remaining steps, remove the temporary directory (if removal is denied, mention its path), and then update or check the active plan and proceed to any remaining task.

Do not judge any idea yet. When every generator has reported:

1. Merge the ideas into one list and remove duplicates, keeping the stronger basis.
2. Look across frames for ideas that combine into something stronger, and add those combinations (3-5 at most; up to 8 in Surprise me, where they carry the coverage axes would have given).
3. **Axis coverage.** When there are axes, count the ideas per axis. For each axis with none, spawn one recovery generator (all of them in parallel, with the same settings and brief) with the frame that best fits that axis, the axis named as its only target, and an aim of 3-5 ideas, and close each one the same way once its report is collected. Recover at most 2 axes; record any further empty axis as "recovery skipped (cap reached)". Merge and deduplicate again.
4. Write the full list, with each idea's frame, to `candidates.md` in the temporary directory, so it survives a context compaction.

## Step 5: Verify and Select Survivors

Spawn one Codex sub-agent (with the sub-agent settings), instructing the sub-agent to read the absolute path of [references/idea-verifier.md](references/idea-verifier.md) in this skill's directory first. Pass only the grounding summary, the repository root, the user's scope (subject and focus), whether the discussion floor applies or is waived, and the path of `candidates.md`; pass none of the reasoning that produced the ideas, so that its judgment is independent. When it cannot run or fails, check the bases yourself and record that the check was not independent.

Then make the final cut yourself. Weigh each verdict; you may overrule one when evidence you hold contradicts it, and say so in the reason. Reject, each with a one-line reason:

- refuted by verification, or with no basis that supports the move
- too vague or not actionable
- a duplicate of a stronger idea
- already done by something that exists
- too expensive for its likely value
- below the discussion floor, when the floor applies
- outside the user's scope, or replacing the subject

Rank the rest by how well grounded they are (`direct:` above `external:` above `reasoned:`, other things equal), expected value, novelty, leverage on later work, and effort. Judge spread across the whole set: when two borderline ideas compete, prefer the one on an axis with fewer survivors. Keep the survivor count from Step 1. When more survive, cut again with a stricter bar. When fewer survive, keep the ones that do and say so; never lower the bar to fill the count. Record any axis left with no survivor as a gap, not as an oversight.

Generate no replacement ideas in this step.

## Step 6: Write the Ideas File

Pick a slug from the subject (`open` for Surprise me): lowercase, non-alphanumeric characters replaced with hyphens, consecutive hyphens collapsed, leading and trailing hyphens trimmed, truncated to 40 characters at a word boundary. The user may pass an explicit slug; honor it. The path is `<artifacts>/ideas/<slug>-ideation.md`; create `<artifacts>/ideas/` if it does not exist. Outside a repository, write the file to the temporary directory instead and say that it is temporary.

When extending an earlier file (Step 1), write to that file and skip the rest of this paragraph. If the file already exists, use `request_user_input` to choose between **Append a numeric suffix** (Recommended; `-2`, `-3`, ... picking the first free one), **Overwrite**, or **Pick a different slug**. If you are a sub-agent, append the suffix without asking.

Write the file using this template:

````markdown
# Ideas: <Subject>

- **Date:** <YYYY-MM-DD>
- **Focus:** <focus and constraints, or "Open">
- **Counts:** <N> generated, <M> kept

## Grounding

<The grounding summary from Step 2, shortened to what the survivors rest on.>

## Topic Axes

<One axis per line, or the reason the topic was not split.>

## Ranked Ideas

### 1. <Title>

- **Axis:** <axis; omitted when the topic was not split>
- **Summary:** <two to four sentences>
- **Basis:** <direct: | external: | reasoned:> <the evidence or argument>
- **Why it matters:** <why the basis makes this significant>
- **Downsides:** <costs and trade-offs>
- **Verification:** <sound | weak, with the reason; or overruled, with why>
- **Confidence:** <High | Medium | Low>
- **Effort:** <S | M | L | XL>

## Rejected

| Idea | Reason |
|---|---|
| ... | ... |

## Notes

<Gaps that shaped the result: a skipped or failed scout or generator, axes with no survivor, a verification that was not independent, fewer survivors than asked for. Or "None".>
````

Then remove the temporary directory, unless the ideas file is in it; if removal is denied, leave it and mention its path.

Output a short summary as text, not the file: one line with the counts and the path, one line per survivor (`<rank>. <title> · <axis> · Confidence <level> · Effort <size>`), a sentence naming the top pick and why, and one line for each axis with no survivor.

## Step 7: Choose the Next Step

If you are a sub-agent, skip the question below (`request_user_input` is not available to sub-agents), call `update_plan` with a step list that omits the remaining steps, and then update or check the active plan and proceed to any remaining task.

Otherwise, use `request_user_input` to ask **What next?**

- **Refine one idea (Recommended)** — develop it into a one-pager with `$dd-idea-refinement`
- **Plan one idea** — start `$dd-planning` with it
- **Done** — keep the file and stop

The auto-appended "Other" lets the user discuss the set, adjust an idea, or merge several. Do that here, grounded in the ideas' bases and the grounding summary. Rewrite the ideas file only when an idea's content changes: a merge replaces its source ideas with one combined idea (a single title, summary, and basis drawing on each source, with its axis and confidence judged again) and renumbers the list. Then ask this question again.

When the user chose to refine or plan and has not named the idea, use the only survivor without asking when just one survived; otherwise use `request_user_input` to ask **Which idea?**, offering the top-ranked survivors (at most 3, the first labeled "(Recommended)"); the auto-appended "Other" lets the user name another. When the user chose Done, call `update_plan` with a step list that omits Steps 8 and 9.

## Step 8: Run `$dd-idea-refinement` Skill

**Skip** when the user did not choose to refine an idea; mark this plan step completed.

Otherwise, run the `$dd-idea-refinement` skill by reading and following the installed skill instructions, with a seed built from the chosen idea, not the whole file: `<title> — <summary>. Basis: <basis>. Why it matters: <why it matters>. Known downsides: <downsides>. (From <path>, idea "<title>".)`

## Step 9: Run `$dd-planning` Skill

**Skip** when the user did not choose to plan an idea; mark this plan step completed.

Otherwise, run the `$dd-planning` skill by reading and following the installed skill instructions, with the same seed as Step 8 as the task description.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Steps 1-7 change no repository files except the ideas file under `<artifacts>/ideas/`, and they stage and commit nothing.
