---
name: dd-interpret-feedback
description: "Interpret third-party feedback by running parallel internal and peer interpretations to surface intent, correctness concerns, and ambiguities. Use when the user asks to \"interpret feedback\", \"interpret comments\", \"what does this feedback mean\", \"clarify reviewer intent\", \"understand this review\", or \"interpret these suggestions\"."
---

# Interpret Feedback

Run two independent interpretations of third-party feedback in parallel (internal + Claude peer), then reconcile into enriched items with clear intent summaries. Designed for feedback where the author's intent is ambiguous or the correctness of suggestions is uncertain.

## Step 1: Identify Feedback Items

Determine the feedback to interpret:

- If feedback items are in conversation context, use them
- If a file path or URL was provided, read or fetch the content
- If called by another skill, use the items passed in

For each item, collect whatever context is available: code snippets, diffs, surrounding discussion, file paths, line numbers. More context produces better interpretation.

## Step 2: Run Two Interpretations in Parallel

Before spawning any sub-agent, read the settings: run `.daily-dev/bin/dd-config get subagents.codex.model subagents.codex.effort peerReview.mode` from the repository root, using `subagents.codex.model` (default unset) and `subagents.codex.effort` (default unset). Every `spawn_agent` call in this skill passes the model as `model` and the effort as `reasoning_effort` when each is set; leave out an unset one, so the sub-agent inherits the parent's. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. If Codex rejects the configured model or effort, retry that call once without them and say so. When `peerReview.mode` (default `auto`) is `off`, skip the peer interpretation below, unless this run's request asks for it; reconcile the internal interpretation alone, and say that settings turned the peer off.

When settings skip the peer, run only the internal branch and skip the peer subsection. Otherwise run both interpretation branches independently. Launch them with `spawn_agent` / `wait_agent` with the sub-agent settings.

### Internal Interpretation

Spawn a Codex sub-agent with the feedback items and all available context. Instruct it to:

1. Read all referenced code and surrounding context
2. For each feedback item, produce:
   - **Intent**: What the feedback author most likely wants changed and why (one to two sentences)
   - **Correctness**: Whether the suggestion is technically sound — flag concerns if the reviewer may be mistaken, with evidence
   - **Ambiguity**: Note where the intent is unclear or where multiple valid readings exist
3. Return structured results per item

### Run `$dd-peer-review` Skill

Spawn a Codex sub-agent and instruct it to read and follow `$dd-peer-review` from the installed skill directory, passing the feedback items and all available context. Describe the request in natural language:

- **Material** — the listed third-party feedback items and their surrounding context.
- **Task** — for each item, determine what the author most likely wants changed and why, whether the suggestion is technically sound, and where the phrasing is ambiguous enough to support multiple valid readings.
- **Skepticism guidance** — do not take feedback at face value. Check whether the author's stated concern matches the code reality. Look for cases where the reviewer misread the code, confused two similar constructs, or applied a general rule that does not fit this specific context.
- **Output format** — for each feedback item, return:
  1. Intent — what the author most likely wants changed and why (one to two sentences)
  2. Correctness — whether the suggestion is technically sound. If not, explain what the reviewer likely misunderstood, with evidence from the code
  3. Ambiguity — if the intent supports multiple valid readings, list each reading and which has stronger evidence
  4. Confidence — high (clear intent, sound suggestion), medium (likely intent but some uncertainty), or low (genuinely ambiguous or likely incorrect)

The branch prompt must also state explicitly that the sub-agent's final message must contain the verbatim findings text `$dd-peer-review` produced.

## Step 3: Reconciliation

Merge the two interpretations for each feedback item. When settings skipped the peer, rate each item's confidence from the internal interpretation alone and say that only one interpretation ran.

| Agreement | Action |
|-----------|--------|
| **Both agree** on intent and correctness | High confidence. Use the shared interpretation. |
| **Intent agrees, correctness differs** | Flag the correctness concern with both perspectives. |
| **Intent disagrees** | Flag as ambiguous. Present both readings and note which has stronger evidence. |

## Step 4: Output Enriched Items

For each feedback item, output the original feedback followed by the interpretation:

```
### Item <N>: <short label>

**Original:** <feedback text, truncated if long>
**File:** <path:line if applicable>

**Intent:** <reconciled interpretation of what the author wants>
**Correctness:** <sound | concern: <explanation>>
**Confidence:** <high | medium | low>
**Ambiguity:** <none | <description of unclear aspects>>

<If interpreters disagreed, show both perspectives>
```

After all items, add a summary:

```
## Interpretation Summary

- Total items: <N>
- High confidence: <N>
- Correctness concerns: <N>
- Ambiguous intent: <N>
```

Then update or check the active plan and proceed to any remaining task.

## Rules

- If either interpretation agent is unavailable or returns malformed output, proceed with results from the remaining agent.
