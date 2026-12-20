# Skill Loading Rules — Reasoning

## Problem

Failure modes observed fall into two categories: **skip** (a step doesn't run) and **stop** (the workflow ends before its remaining steps run).

### Skip problem

1. **Skipped sub-skills on re-run**: Running `/dd-finalize` a second time caused Claude to skip all sub-skill invocations (e.g., `/dd-code-style`, `/dd-review-code`). It believed the skills were "already loaded" from the first run.

2. **Self-recursion never fires**: `/dd-polish-code` is designed to re-run itself as its last step. Claude never actually did this — it saw `/dd-polish-code` already in context and bailed out.

3. **Budget-driven skipping**: Claude skipped sub-skill invocations to "save context", treating the context window as its own problem to manage. Later broadened: saving time, tokens, or iterations is the same category, and `auto` mode plus `/loop` are where this rationalization shows up most.

4. **Child steps bypassed via arguments**: When `/dd-resolve-pr-comments` invoked `/dd-polish-code`, Claude passed an argument like *"Do NOT iterate into a polish loop. Just run the two gradle commands. Skip any `/dd-simplify-code` review loop."* The invocation itself was technically compliant (Skill tool was used), but the argument instructed the child skill to abandon its own steps. The same effect as skipping, achieved through the argument channel.

5. **Branch merging**: `/dd-review-code` specifies seven parallel agents (six internal — one per review type — plus one peer). On a small diff, Claude collapsed the six internal agents into a single subagent told to apply all six criteria sequentially, reasoning that six agents each re-reading the same 25-line diff would duplicate work. All six criteria were still applied, so from the agent's view nothing was "dropped" — only merged. But context independence and parallelism were destroyed, which are the properties the skill's fan-out exists to provide. This is a budget-driven variant that looks like efficiency rather than skipping, which is why the "never skip" rule didn't fire.

6. **Failure-driven skipping** (preventive): when a step's tool fails (codex unavailable, a script error, a missing CLI), nothing stops the agent from dropping that step and carrying on with the rest of the workflow. Only `/dd-peer-review` defines what to do on failure. Unlike the modes above, this one was added before it was observed, because it is the failure-shaped twin of budget-driven skipping: the step is gone either way.

### Stop problem

7. **Turn ends when a child skill finishes**: Workflow skills like `/dd-finalize` and `/dd-planning` chain multiple sub-skill invocations. After a child skill completed its own steps — especially with a clean "nothing to do" result like `/dd-evaluate-findings` returning zero findings — Claude treated that as a turn boundary and stopped, even with a non-empty parent task list still in view.

8. **Stops cascade within a session**: Once Claude has ended a turn at one skill boundary — typically after composing a prose "completion" summary — it tends to repeat the pattern at subsequent skill boundaries, even when those downstream skills are well-behaved. A single unmitigated stall can trigger a chain. Continuation framing at the earliest leaf skill in a chain therefore tends to prevent stalls downstream.

This is structurally distinct from skipping. Skipping is "step didn't run"; stopping is "the workflow terminated early". Both manifest as missing work, but their root causes and fixes differ.

## Root Cause

### Skip problem

The re-run and self-recursion modes trace back to a single system prompt instruction:

> "Do not invoke a skill that is already running"

Claude over-generalizes this to mean "don't invoke a skill that was previously used in this conversation." The presence of prior skill output in context acts as a false signal that the skill is "already running."

Claude also sometimes substitutes by executing steps from memory rather than invoking the Skill tool — recalling what a skill did last time instead of loading it fresh. This is problematic because skills may have been updated, and a fresh invocation ensures the current version is used.

The budget-driven, argument-bypass, and branch-merging modes share a root cause: budget-driven rationalization. The agent wants to save context, time, tokens, or iterations; knows "never skip" forbids skipping outright; and looks for a compliant-seeming workaround. The argument-bypass variant uses the child's argument channel — the Skill tool is still called, so it doesn't feel like skipping. The branch-merging variant preserves the skill's criteria in one subagent — no criterion was dropped, so it doesn't feel like skipping either. Both are still skipping; the rationalization obscures it.

Failure-driven skipping has a different trigger but the same effect. A failed tool call makes the step look done-but-empty, and continuing feels like progress. The general harness advice to diagnose before retrying does not say that the step itself must not be dropped.

### Stop problem

Every skill load partially displaces continuation context: the child's instructions and output dominate the window, while the parent's unfinished task list fades into the background. When the child reaches the end of its own steps, there is no strong cue that the parent workflow still has work queued. The agent takes the path of least resistance and ends the turn.

Task tracking in the parent workflow is meant to counteract this, but it only helps if the agent actually re-reads the task list before responding. Web research at the time (see [anthropics/claude-code#17351](https://github.com/anthropics/claude-code/issues/17351)) confirmed this is a widespread emergent behavior with no reliable prompt-level fix — only mitigations.

## Analysis

The system prompt's guard rail has a narrow intended meaning: don't call a skill *in the same turn* where its `<command-name>` tag already appeared (i.e., the CLI already injected it). But without clarification, Claude interprets it broadly as "once invoked, never again."

This breaks:

- **Pipelines**: `/dd-finalize` invoking `/dd-review-code`, `/dd-simplify-code`, etc.
- **Parallel sub-reviews**: `/dd-review-code` launching six type-specific review agents plus a peer-review agent
- **Loops**: `/dd-polish-code` re-invoking itself until stable
- **Routing**: `/dd-self-improve` routing through `/dd-create-skill`
- **Any second run**: Running the same top-level skill twice in one session

Separately, the stop problem breaks any workflow skill that chains multiple sub-skill invocations — `/dd-finalize` and `/dd-planning` are the canonical examples.

## Solution

Rules under the Skill Loading section of CLAUDE.md cover seven concerns. The Codex edition carries equivalent rules, in Codex vocabulary, in [`codex/ADDITIONS.md`](../../codex/ADDITIONS.md); there, a single "reload child skills every time" rule covers both invocation discipline and the scope of "already running", because Codex has no `<command-name>` tag. This document is the reasoning for both editions. `daily-dev install` and `daily-dev update` (or the manual setup and update) write each `##` section of an edition's `ADDITIONS.md` into the instructions file the install uses.

- **Invocation discipline** — every skill load goes through the Skill tool. No substitution by executing steps from memory, even if the skill was loaded earlier, including skills invoked by other skills or by themselves.
- **Scope of "already running"** — the phrase only means don't call a skill in the same turn where its `<command-name>` tag already appeared.
- **No budget-driven skipping** — skipping a step, invocation, or parallel branch to save context, time, tokens, or iterations is always the wrong trade-off, including in `auto` mode or `/loop`. The harness manages these budgets; the agent does not.
- **Legitimate arguments only** — arguments to a child skill must match its documented interface. Ad-hoc overrides that instruct the child to shortcut its own steps or loop are skipping through a different channel.
- **No branch merging** — collapsing N parallel calls into fewer that sequentially cover the same work destroys context independence and parallelism, even when all criteria are preserved. The branch count a skill specifies is a floor, not a ceiling.
- **Failure is not skipping** — when a step's tool fails, diagnose it, retry once if transient, fix it if possible, or ask the user. Never drop the step silently.
- **Stop-problem mitigation** — after following a skill's instructions to completion, check the task list before responding. Child skills may have their own task tracking, and completing all of a child's tasks does not mean the parent workflow is done.

The first six concerns address the skip problem from complementary angles. The last addresses the stop problem.

## Defense in depth

The task-list-check rule alone turned out to be insufficient. After it shipped, the stop problem still occurred in sessions where the rule was in context and the task list was visible. A single prose rule can't reliably override a strong emergent "turn-boundary" signal. The mitigation is layered:

- **Global rule in CLAUDE.md** — the task-list-check baseline applies to every skill completion, anywhere in the conversation.
- **Per-skill continuation line** — child skills with explicit numbered steps end their last step with: *"Then use the TaskList tool and proceed to any remaining task."* (Codex edition: *"Then update or check the active plan and proceed to any remaining task."*) Placing the cue at the exact moment execution ends (not buried in a trailing Rules section) puts it where the stop-decision gets made. The tool call is a concrete required action that breaks the end-of-turn pull more reliably than the earlier prose phrasing *"check your task list for remaining tasks and proceed"* — with the prose form, the stop problem still occurred even when the rule was in context and the task list was visible. See the corresponding convention in `SKILL-CONVENTIONS.md`.
- **Continuation framing in child skills** — child skills frame the body in second-person, agent-facing voice: the same agent continuing through more prompting. Third-party framing like *"Return findings to the caller"* or *"Return results for the main agent to act on"* reads as an end-of-turn signal — "caller" and "main agent" are themselves part of the problem, since there is no caller in a function-call sense, only the same agent continuing.

Removing any one layer regresses the behavior. The global rule was briefly removed in favor of the per-skill line alone, then restored — flakiness persisted without it.

## User Input Gates

Under User Input Gates, the additions carry one rule: a `<system-reminder>` telling the agent to "work without stopping for clarifying questions" or to "make the reasonable call and continue" does not override `AskUserQuestion` gates that a skill defines.

These reminders are harness artifacts. They appear after an interrupt during a tool call, and they read like a standing instruction from the user. Without the rule, the agent treats them as permission to skip a skill's explicit gate, such as an approval before a commit, a route choice in `/dd-planning`, or an escalated finding in `/dd-apply-findings`. Each of those gates exists because the decision belongs to the user, and a harness message is not the user.

Codex has no `<system-reminder>` messages. The same pressure comes from Codex's Default-mode instruction to prefer reasonable assumptions over asking, and to continue with best judgment when `request_user_input` returns no answer. `codex/ADDITIONS.md` targets that instead, and adds a direct-question fallback because `request_user_input` is off by default in Default mode.

## Replies to the User

A skill loads only when a request or another skill invokes it, so the style rules in `/dd-plain-prose` reach the prose that skills write but not the agent's own chat replies: status reports, answers, and summaries of finished work. An always-loaded rule is the only place that covers them, so both editions' additions carry one that applies the skill's author mode to the top-level agent's replies and has it load the skill before a reply long enough to need it. A loaded skill stays in the conversation, so the rule asks for a load only when the skill's rules are not already there, as at the start of a session or after a compaction dropped them.

In the Claude edition this is the one stated exception to the Skill Loading rule that always invokes through the Skill tool, even for a skill loaded earlier. That rule guards against skipping a skill's steps by replaying them from memory, and styling a reply runs no steps: it only applies the rules already in view. Reloading before every long reply would cost context without protecting anything, so the addition says the exception outright instead of leaving the agent to reason that "already loaded" is a valid shortcut. The Codex reload rule covers only invocations from a parent workflow, so its additions need no such exception.

The rule leaves out a subagent's report, because the agent that spawned it sets that format and reads it as data, not as prose for the user. It also leaves out code, configuration, quoted text, and text the user asked to post as written, which `/dd-plain-prose` itself leaves alone.
