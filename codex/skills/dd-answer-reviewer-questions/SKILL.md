---
name: dd-answer-reviewer-questions
description: "For each reviewer question on a PR, recall implementation reasoning and compose a raw answer. Use when the user asks to \"answer reviewer questions\", \"draft answers to PR questions\", or \"explain reviewer questions\"."
---

# Answer Reviewer Questions

For each reviewer question thread, recall the implementer's reasoning and compose a raw answer. The answers are plain text; voice rules and reply formatting are applied later, when the replies are drafted.

## Step 1: Collect Question Threads

Use the question threads from conversation context. Each thread has: thread id, file path, line (use `originalLine` when `line` is null), the reviewer's original comment, and the reconciled intent from `$dd-interpret-feedback`.

If no question threads were provided, report that there are no questions to answer and skip to the end of this skill.

## Step 2: Answer Each Thread

For each thread:

1. Run the `$dd-recall-reasoning` skill with `<path>:<line>`. It returns either recalled reasoning from a past transcript, or a fallback derived from reading the commit diff and surrounding code.
2. Compose a one-or-two-sentence answer from the returned reasoning. Quote or paraphrase the implementer's own words when the recalled reasoning explains the decision well.
3. Do not mention the AI assistant, session history, or that the reasoning was recalled. The answer reads as the implementer's own explanation.

## Step 3: Output Answers

Output one block per thread:

```
**Thread <id>** (<path>:<line>)
<answer text>
_Grounding: derived from current code_
```

Include the `_Grounding:_` line only when `$dd-recall-reasoning` returned no transcript. Omit it when the answer is grounded in recalled reasoning.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Do not load `$dd-github-voice` or apply reply formatting. Voice rules are applied when the actual reply is drafted.
- When `$dd-recall-reasoning` returned no transcript, still compose an answer from the current code and include the `_Grounding:_` line so it is clear the answer has weaker grounding.
