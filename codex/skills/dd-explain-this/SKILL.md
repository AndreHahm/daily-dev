---
name: dd-explain-this
description: "Explain whatever the user is pointing at right now in plain language: a pending question, a piece of code, an error, a command output, or an artifact like a plan or findings report. Use when the user asks to \"explain this\", \"what am I being asked\", \"what's happening right now\", \"help me understand this\", \"what does this mean\", \"what does this error mean\", \"what is this code doing\", \"how does this work\", \"why is this code like this\", \"why was this done this way\", or \"what do these options mean\"."
---

# Explain This

Take whatever the user is pointing at and translate it into plain language. "This" is usually the most recent assistant output or something pasted as an argument: a multi-option prompt, a free-form question, a code block, an error, a command output, or an artifact like a plan, findings report, or diff.

## Step 1: Identify the Subject

Pick the subject in priority order:

1. Text passed as an argument — use that
2. A quoted or selected region from the user's most recent message — use that
3. The most recent non-trivial assistant output — use that
4. If the guess is not obvious, lead the explanation by naming what was picked so the user can redirect

## Step 2: Ground in State

Read whatever makes the explanation concrete, no more:

- Files the subject references
- The active skill's `SKILL.md` when a skill-specific question is being asked
- `git status` and `git diff --stat` when the subject involves staged or unstaged changes
- Any artifact cited (plan, spec, findings, test plan, audit, PR, commit)
- The history of the code in question when the user asks why it is the way it is (see the why branch in Step 3)

## Step 3: Produce the Explanation

The reader is an experienced developer who may not be fluent in every tech stack or acronym but doesn't need concepts from first principles. Skip ELI5. Use plain language; strip skill-internal jargon, or define it inline when the jargon is what the user needs explained (for example, "P1 peer" becomes "priority 1 finding from the peer reviewer").

Go beyond "what this does" and surface the trade-offs: pros and cons per choice, benefits and costs, whether the thing reads as clean and elegant or redundant and overcomplicated. Be honest about red flags; be honest about solid work.

Shape the output to match the subject. Use the branch that applies; drop the rest.

**Question with discrete options** — restate the question plainly, then enumerate options using this template:

```
**What you're being asked:** <plain-language restatement>

### Your Options
**1. <label as shown>** — <concrete effect: files changed, next step, what is lost>
  - **Pros:** <what you gain>
  - **Cons:** <what it costs>
**2. <label>** — <concrete effect>
  - **Pros:** <...>
  - **Cons:** <...>

### When Each Fits
- Pick **<option>** if your goal is <goal>.
- Pick **<option>** if your goal is <other goal>.
```

Apply these option-specific rules:

- Describe each option's real-world effect. Example:
  - Concrete: "Renames the module to `auth-v2` and updates the 3 import sites in `src/`."
  - Too abstract: "Cleans up the auth code."
- If an option was labelled "(Recommended)" in the original, repeat that label verbatim. Do not add a fresh recommendation.
- If an option would skip a safety step (tests, review, a gate), call that out.
- If the pending question was posed with a direct user question, re-invoke a user question after the explanation with the same question, header, and options so the user can answer inline without losing the dialog. Preserve any "(Recommended)" label verbatim. Otherwise (plain-text prompt from the assistant), end by noting the question is still pending and the user should reply to the original prompt directly.

**Free-form question** — restate the question plainly, say what the answer will be used for (which file gets written, which step consumes it), and call out what makes a good answer versus a problematic one. End by noting the question is still pending.

**Code, error, or command output** — say what it does or means, likely cause or purpose, and what action is typically expected. Judge the design: is it clean and idiomatic, or are there smells like redundant guards, tangled control flow, or unnecessary abstraction?

**Why the code is the way it is** — answer from the record, since code shows what it does, not why. Find the commits that introduced the lines and later changed them (`git blame -L <start>,<end> -- <file>` for the last change to each line, `git log -L <start>,<end>:<file>` for how the range evolved, `git log -S '<phrase>'` when the code moved between files). Then find the pull request each commit came from (`gh pr list --state merged --search <sha>`), and read its description and conversation (`gh pr view <number> --comments`), its inline review comments (`gh api repos/{owner}/{repo}/pulls/<number>/comments`), the issues it links, and the docs it cites. When the code came out of an agent session and the record says little about why, run the `$dd-recall-reasoning` skill for those commits. Quote what the authors wrote, with the commit hash, PR number, or file. Label each claim as documented (cited), your inference (say so), or unknown. A search that finds nothing does not show there was no reason, and a constraint from the past may no longer hold, so check it against the current code before presenting it as current.

**How it works (a mechanism, flow, or feature)** — trace it from the trigger through each state change and ownership boundary (which module, process, or service holds the data at that point) to the observable effect, citing `file:line` for each link. A call site shows only that the call happens, not what the callee guarantees, so read the callee before stating what it validates, changes, or returns. When one pass cannot trace the path, for example because it crosses several subsystems, split it into 2-4 scouts, one per segment, and spawn them as Codex sub-agents in parallel with `spawn_agent` (with the sub-agent settings), then collect their reports with `wait_agent`. First read the sub-agent settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this skill passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so. Instruct each scout to read `<skill-dir>/references/scout.md`, given as an absolute path with `<skill-dir>` the folder this skill was loaded from, and brief it with the question, its segment and the entry and exit points that bound it, the repository root, and the user's constraints; it is read-only, stops at its exit point or where it cannot trace further, keeps what it traced, and reports anything it could not trace or that did not go as briefed. When `spawn_agent` is not available to you, as in a sub-agent under Codex's default `agents.max_depth` of 1, trace the segments yourself one after another, following the same brief. Join the segments yourself and check each seam (one segment's exit is the next one's entry) before presenting the chain, and name any gap instead of bridging it with a guess.

**Artifact (plan, findings, diff, PR)** — summarize its contents, the decisions it represents, and what step comes next. Flag strengths and weaknesses: over-engineering, missing cases, clear wins.

**Restatement of an earlier answer ("explain simpler", "say that shorter")** — keep every caveat, open question, and failure the source carried, and never sound more certain than the source was: simpler wording drops jargon, not doubt. When rereading the source shows it was wrong, say so first and give the correction, instead of restating the error in plainer words.

## Rules

- Read-only. Do not modify files, stage changes, or answer a pending question on the user's behalf.
- Label a concept from outside the repository (a library's behavior, a protocol, a tool's default) as unverified when you did not check it against its source or documentation, so the reader knows which parts rest on recall.
- If an active skill's SKILL.md contradicts what the conversation shows, trust the conversation and note the discrepancy briefly.
- If the subject cannot be identified at all, say so and stop.
