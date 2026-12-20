---
name: dd-apply-findings
description: "Apply findings by making the suggested code changes. Applies accepted verdicts, escalates ambiguous findings to the user, and offers to note genuine improvements for later. Use when the user asks to \"apply findings\", \"apply fixes\", \"apply suggestions\", \"apply accepted findings\", \"fix the findings\", or \"apply the review results\"."
---

# Apply Findings

Apply evaluated findings from the conversation context. Findings must have been through `$dd-evaluate-findings` first.

## Step 1: Identify Findings

Collect all findings from the conversation context. Findings should have Verdict columns (Apply, Skip, Escalate) from `$dd-evaluate-findings`.

If findings are unevaluated (raw output without verdicts), stop and say to run `$dd-evaluate-findings` first.

## Step 2: Apply in File Order

Group Apply findings by file path and apply in file order to minimize context switching. For each finding:

1. Read the full function or logical block at the referenced location
2. Verify the finding still applies to the current code
3. Make the fix
4. If the finding renames an identifier, search the file for all occurrences of the old name before marking the fix complete. The cited location is often only one of several references.
5. If the finding supersedes text, such as a statement in a plan, spec, doc, or comment that the finding corrects, rewrite or remove that text in place. Add no resolution note, strikethrough, or "superseded" marker beside it: the reader would have two versions to reconcile. When the fix would state a rule a second time, state it once, in the place that owns it, and cite that place wherever else it applies instead of repeating it.

If a finding references code that has changed since it was generated (e.g., by a prior fix in this same run), re-assess whether it still applies. Skip if the code has diverged.

## Step 3: Handle Escalated Findings

For findings with Escalate verdict, use `request_user_input` to let the user decide. Recommend the genuinely best option: place it first and append `(Recommended)` to its label, judging "best" on technical merit alone (the soundest engineering outcome), independent of how closely the option conforms to the task's original scope. When the choice hinges on product intent or domain knowledge you lack and merit cannot settle it, say so instead of forcing a pick. Give each option a plain-language description that carries the trade-off: its concrete effect and what it costs. When the recommended option also widens the changeset's scope, name both its merit and that scope cost so the user can weigh them.

- **Apply** — make the change
- **Skip** — leave as-is
- **Note for later** — run the `$dd-note-improvement` skill to capture it

When asking about several escalated findings in turn, judge each at its turn against every answer the user has already given. If an earlier answer resolves or contradicts it, do not ask: say in one line what the finding was and which answer settled it, so the user can object. An explicit user decision about the finding outranks this inference. A withdrawal that depends on a fix that has not been applied yet is provisional: if that fix fails, the finding comes back and is asked about.

## Step 4: Report Results

Summarize what was applied, what was escalated, and what was skipped.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Only edit files. Do not stage, build, or test.
- If two Apply findings conflict (suggest opposite changes to the same code), surface the conflict with `request_user_input`, recommend the genuinely best option on technical merit, and let the user choose, rather than applying either.
