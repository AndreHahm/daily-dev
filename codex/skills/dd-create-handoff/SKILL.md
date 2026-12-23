---
name: dd-create-handoff
description: "Write a handoff file at .daily-dev/handoff/<YYYY-MM-DD>-<slug>.md capturing current session state — task, status, open decisions, in-flight changes, next step — so a fresh session can continue without re-deriving context. Use when the user asks to \"create a handoff\", \"create handoff\", \"save handoff\", \"handoff before compact\", \"save session state\", \"handoff for next session\", or \"capture session state\"."
---

# Create Handoff

Write a session handoff file at `.daily-dev/handoff/<YYYY-MM-DD>-<slug>.md` so a fresh session can pick up where this one left off. Handoffs stay in `.daily-dev/`, never in the artifact root, because handoffs can hold personal data or secrets.

Durable files this skill reads or writes live in the artifact root. Read it first: run `.daily-dev/bin/dd-config get artifactRoot` from the repository root, using `artifactRoot` (default `.daily-dev`). Below, `<artifacts>` stands for that folder, relative to the repository root. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If the command is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again. The setting fails closed: on any non-zero exit, or when the command is still missing while the repository has a `.daily-dev.json`, stop and report why instead of using `.daily-dev`, then update or check the active plan and proceed to any remaining task. Mention any `warnings` it prints in one line. Transient files, such as watch state, round ledgers, PR drafts, and temporary files, stay in `.daily-dev/`.

## Step 1: Resolve the Target Path

Get today's date: `date +%Y-%m-%d`.

Pick a slug for the current task:

- Lowercase
- Replace non-alphanumeric characters with hyphens
- Collapse consecutive hyphens
- Trim leading and trailing hyphens
- Truncate to 40 characters at a word boundary

If the work is anchored to an existing artifact (a plan at `<artifacts>/plans/<slug>.md`, a shell at `<artifacts>/shells/<slug>.md`, or a spec at `<artifacts>/specs/<slug>.md`), reuse that artifact's slug verbatim.

The user may pass an explicit slug or path; honor it.

The target path is `.daily-dev/handoff/<YYYY-MM-DD>-<slug>.md` at the repository root, not under the artifact root. If the path already exists, append `-2`, `-3`, etc. until the path is free.

State the chosen path before continuing.

## Step 2: Gather Session State

Run `git status --short` to see uncommitted changes in the working tree, and record where the work stands so the next session can check it: the branch (`git branch --show-current`), the commit (`git rev-parse HEAD`), and, when this is a linked worktree (`git rev-parse --path-format=absolute --git-dir` differs from `git rev-parse --path-format=absolute --git-common-dir`), the worktree path (`git rev-parse --show-toplevel`).

Survey the conversation context for:

- **Current task**: what is being worked on, in one or two sentences
- **Workflow status**: where in the workflow this session is (drafting, refining iteration N, applying findings, implementing step M of K, investigating, blocked on Q, etc.)
- **Active artifact**: path to the plan, shell, spec, or other file at the center of the work, if one exists
- **Decisions made**: the choices that shape the remaining work, each marked as the user's decision, your inference from what the user said, or your own call, so the next session knows which ones to confirm.
- **Open decisions**: questions raised but not resolved, choices the user is still weighing, escalations awaiting input
- **In-flight changes**: staged or unstaged edits that are not yet committed; what each change is doing and what is missing
- **Failed approaches**: what was tried and did not work, and why, so the next session does not retry it
- **Checks run**: the tests, builds, or commands already run, with their results and any failures seen
- **References**: the files, docs, or links the next session needs, each with what matters there and a line range where it helps, not just the path
- **Next step**: the first concrete action the new session should take

When something is genuinely unclear and would leave a gap in the handoff, use `request_user_input` to resolve it. Default to inferring quietly when the conversation makes the answer clear.

## Step 3: Write the Handoff File

Run the `$dd-plain-prose` skill in author mode, with the next session's agent as the reader. Then create `.daily-dev/handoff/` if it does not exist; it is not part of the artifact root. Then run two checks. First, if git tracks a file in it (`git ls-files .daily-dev/handoff` prints a path), stop before writing and ask the user to untrack the folder (`git rm -r --cached .daily-dev/handoff`). Then, if git does not ignore it (`git check-ignore -q .daily-dev/handoff/` exits non-zero), add a line `handoff/` to `.daily-dev/.gitignore`, creating the file when needed, and tell the user, because handoffs can hold personal data or secrets. Write the file at the path picked in Step 1.

Lead with `# Handoff: <Task Title>`. Cover the items gathered in Step 2 in whatever structure fits the session — drafting, refining, implementing, and investigating sessions each have different shapes and don't all map to the same headings. Close with a clear statement of the next concrete action so the new session knows exactly what to do first.

Keep it dense. Omit anything that has no real content.

Gitignoring the folder keeps the file out of commits, not out of reach, so write nothing that should not travel: replace credentials, tokens, and connection strings with `<REDACTED>`, and leave out personal data unrelated to the work. Mark absolute paths outside the repository as local to this machine. Apart from the next step, describe the state of the work rather than giving the next session orders; it checks the record before acting on it.

## Step 4: Confirm

Tell the user where the handoff was written and quote the next-step statement so the path forward is visible at a glance.

Then update or check the active plan and proceed to any remaining task.
