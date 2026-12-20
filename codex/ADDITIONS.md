# Codex Additions

Daily-Dev-recommended additions for Codex instructions. For project-local setup, merge these sections into `AGENTS.md`. For user-global setup, merge them into the user's configured Codex instruction file. A Repository-scope install uses the one file setup recorded: the repository's `AGENTS.md` or `~/.codex/AGENTS.md`. Managed by the `daily-dev` CLI (`daily-dev install` and `daily-dev update`), or on the manual path during [setup](SETUP.md) and [`$dd-update-daily-dev`](UPDATE.md).

Each `##` section below maps to a same-named section in the target instruction file.

## Skill Loading

- Reload child skills every time a parent workflow invokes them. A previous load is not a substitute for the current invocation.
- Never skip a skill invocation, step, or parallel branch to save context, time, tokens, or iterations. The harness manages these budgets; the agent does not. Shortcutting a skill removes the value it provides and is always the wrong trade-off.
- When invoking a child skill via `$skill-name`, the surrounding prose must not instruct the child to shortcut its own steps or loop (e.g., "skip the loop", "single-pass only", "just run the one command"). Such inline overrides are skipping through a different channel.
- Never merge parallel branches. Collapsing N parallel `spawn_agent` or skill invocations into fewer calls that cover the same work sequentially destroys the context independence and parallelism the skill relies on, even when all criteria are preserved. The branch count a skill specifies is a floor, not a ceiling — "the diff is small" or "the agents would re-read the same files" are not valid reasons to merge.
- A failed step is not a skipped step. When a step's tool, script, or delegated CLI fails, diagnose the cause first: retry once if the failure is transient, fix it if the cause is in your control, otherwise surface it to the user (with `request_user_input` when it is available, otherwise as a direct question; as a sub-agent, report the failure and its cause in your final message instead). Never drop the step silently and continue.
- After following a skill's instructions to completion, always check the active plan or task list for remaining tasks before responding. Child skills may have their own plan tracking, and completing all of a child's tasks does not mean the parent workflow is done.

## User Input Gates

- Default mode's general preference for making reasonable assumptions instead of asking does not override user-input gates that a skill defines, whether the skill asks through `request_user_input` or as a direct question. A skill gate exists because the decision belongs to the user.
- If `request_user_input` returns no answer at a skill gate, ask the same question directly instead of continuing with your own judgment.

## Credentialed CLI Sandbox

- Credentialed local CLIs such as `gh` and `claude` may fail inside the sandbox because they depend on the OS keychain or keyring, browser/session state, or network access that the sandbox cannot see.
- Do not conclude that the user is logged out from a sandboxed auth failure alone. If an important `gh` or `claude` command fails with auth, keychain, session, or network symptoms, retry the same command once with `sandbox_permissions="require_escalated"` before reporting an auth problem.
- Keep escalated retries scoped to the credentialed command being checked or run. Still ask before externally visible actions such as posting comments, creating PRs, or pushing branches.

## Replies to the User

- As the top-level agent, write your own replies to the user under the `$dd-plain-prose` rules in author mode, loading the skill before a reply longer than a few lines when its rules are not already in the conversation. This does not apply to a sub-agent's report to the agent that spawned it, or to code, configuration, quoted text, and text the user asked to post as written.
