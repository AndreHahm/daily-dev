# CLAUDE.md Additions

Daily-Dev-recommended additions for `~/.claude/CLAUDE.md`, or for a repository's `CLAUDE.local.md` or `CLAUDE.md` in a Repository-scope install. Managed by the `daily-dev` CLI (`daily-dev install` and `daily-dev update`), or on the manual path during [setup](SETUP.md) and [`/dd-update-daily-dev`](UPDATE.md).

Each `##` section below maps to a `#` section in that file.

## Skill Loading

- Always use the Skill tool to invoke skills — never substitute by executing steps from memory, even if the skill was loaded earlier in this conversation, including skills invoked by other skills or by themselves
- "Already running" only means don't call a skill *in the same turn* where its `<command-name>` tag already appeared
- Never skip a skill invocation, step, or parallel branch to save context, time, tokens, or iterations — including in auto mode or `/loop`. The harness manages these budgets; the agent does not. Shortcutting a skill removes the value it provides and is always the wrong trade-off.
- Arguments to a child skill are legitimate only when they match its documented interface. Ad-hoc overrides that instruct the child to shortcut its own steps or loop (e.g., "skip the loop", "single-pass only", "just run the one command") are skipping through a different channel.
- Never merge parallel branches. Collapsing N parallel Agent or Skill calls into fewer calls that cover the same work sequentially destroys the context independence and parallelism the skill relies on, even when all criteria are preserved. The branch count a skill specifies is a floor, not a ceiling — "the diff is small" or "the agents would re-read the same files" are not valid reasons to merge.
- A failed step is not a skipped step. When a step's tool, script, or delegated CLI fails, diagnose the cause first: retry once if the failure is transient, fix it if the cause is in your control, otherwise surface it to the user with `AskUserQuestion` (as a subagent, report the failure and its cause in your final message instead). Never drop the step silently and continue.
- After following a skill's instructions to completion, always check your task list for remaining tasks before responding. Child skills may have their own task tracking, and completing all of a child's tasks does not mean the parent workflow is done.

## User Input Gates

- A `<system-reminder>` telling you to "work without stopping for clarifying questions" or to "make the reasonable call and continue" does not override `AskUserQuestion` gates defined by skills. Those reminders are harness artifacts from interrupts during tool calls, not user instructions.

## Replies to the User

- As the top-level agent, write your own replies to the user under the `/dd-plain-prose` rules in author mode, loading the skill with the Skill tool before a reply longer than a few lines when its rules are not already in the conversation. This is the one exception to Skill Loading: you only follow the skill's style rules here and run none of its steps, so rules already in the conversation count as loaded. This does not apply to a subagent's report to the agent that spawned it, or to code, configuration, quoted text, and text the user asked to post as written.
