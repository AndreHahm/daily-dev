# Knowledge Investigator

These checks test a batch of agent knowledge notes against the current repository and gather evidence for each. They are read-only: do not edit, create, move, or delete any file, and do not stage or commit. Outcomes are decided, and changes applied, only after every note has been investigated, in the steps of the skill that uses this brief.

## Inputs

The investigation works from:

- the repository root
- the notes in your batch, each as a path (and a heading when the note is one section of a larger file, a rule ID for a playbook rule, or the frontmatter of a playbook rule file) with a one-line summary
- the absolute path of the claims script, `validate-claims.py`
- any scope limit the user set, such as one layer or one topic

When you run as a subagent, your prompt gives you these.

## What to Check

For each note:

1. **Mechanical claims.** Run `python3 <script> <note-file>`, adding `--repo <repository root>` when the note lives outside the repository (auto memory). Each FLAG and NOTE is a candidate, not a verdict: say per item whether it is wrong, historical, or fine as written, with the evidence.
2. **Cited things.** Paths, commands, scripts, settings keys, function and module names the note names: do they exist, and do they still do what the note says? Run a command only when it is read-only and fast, such as `--help` or a dry run; otherwise read its source.
3. **The guidance itself.** Does the recommended practice still match how the code works? Separate descriptive drift (the note describes mechanics that changed) from an implementation conflict (independent evidence says the guidance still governs, and the code stopped following it). Report the second as a possible regression; it is not drift.
4. **Overlap and contradiction.** Name other notes, in your batch or listed in your prompt, that cover the same problem, and quote any two statements that contradict each other, with which side current code follows, or that code witnesses neither.
5. **Inbound links.** Search the repository's Markdown (not source code) and the other notes for links or mentions of this note's file name. Classify each as decorative (a see-also pointer, a principle the citing text already states) or substantive (the citing text relies on this note's content).
6. **Problem area.** When the note's files are gone, check whether the problem it addresses still exists elsewhere in the repository. Missing files prove the implementation moved, not that the problem is gone.
7. **Worth.** For each claim a reader would need in order to avoid repeating a mistake or redoing an investigation, search the repository for an artifact whose own text states that reasoning: a test or lint rule (its assertion, comment, or failure message), a coding standard, a code comment beside the mechanism, an always-loaded instruction file, a skill, or another note. Return per claim: recoverable, with the artifact path and the quoted sentence, or not recoverable. A related file name or topic is not coverage.
8. **Retire condition.** When the note records one (such as a `Retire when:` line with its check), run that check if it is read-only, through whatever the source exposes (an issue tracker, release notes, a version the repository pins), and report met, not met, or could not be checked, with the date and evidence. When it is met, report whether the tree still holds the workaround the note explains. Never infer a condition for a note that records none.
9. **Playbook rules.** For a rule file's frontmatter, run `git ls-files ':(glob)<glob>'` for each `applies-to` glob and report any that prints nothing. For a playbook rule, check whether the code its **Rule:** guards still exists, and say whether a test, lint rule, or CI check now enforces it, from its **Verify:** lines or beyond them. Its **Why:** names the evidence the rule rests on, so check that it still holds. Report a `retired` rule only when the tree contradicts its retirement.

Check claims against the checked-out tree. A claim that holds on the remote default branch but not in uncommitted work is not drift; mention it. Age is never evidence: an old note that matches the code is accurate. A claim nothing in the repository can confirm, such as an operational practice or an environment behavior, is unverifiable, not false; report it as a verification gap.

If an auto-memory block was injected into your context, scan it for notes in the same domain as each note in your batch, and report any drift it suggests separately from codebase evidence, tagged "(auto memory)". Skip this when no such block is present.

Use dedicated search and read tools where they exist (Glob, Grep, Read) rather than shell commands for file operations.

## When You Run as a Subagent

This section applies only when these checks were handed to you as a subagent. Write one section per note:

```
### <note path> [<heading>]

**Recommended outcome:** Keep | Update | Consolidate | Replace | Delete
**Confidence:** high | medium | low

**Evidence:**
- <claim> — <verified | drifted | contradicted | unverifiable> — <path:line and quoted line you read this run, or command output>

**Script flags:** <each FLAG/NOTE with its adjudication, or "clean">
**Recoverable claims:** <claim — artifact path — quoted sentence>, or "none"
**Contradictions:** <both quotes, and which side code follows>, or "none"
**Inbound links:** <path — decorative | substantive>, or "none"
**Proposed edit:** <for Update, Consolidate, or Replace: the replacement text or a precise description; otherwise "none">
```

Every citation quotes a line you read yourself in this run, as `path:line`. A summary in your prompt orients you but is not a source.

End with:

```
Status: DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT
Summary: one or two sentences
Not as briefed: refused actions, notes you could not finish, checks you skipped or could not verify, or "nothing"
```

Stop when every note in your batch has a section. Work you finished stays in the output even when a later note blocks you.
