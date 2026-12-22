---
summary: How to classify, report, and recover from errors, and how to change an agreed plan
level: must
status: active
---

# Errors and Recovery

Severity levels used in these rules:

- **Critical:** the work cannot continue, for example a required input is missing or a file operation fails.
- **High:** a step cannot finish as planned, for example answers are incomplete or contradictory, or an earlier result is missing.
- **Medium:** the step can finish with a workaround, for example an optional output is missing or a non-blocking check failed.
- **Low:** a minor issue that does not block progress, such as formatting.

## ERR-01: Identify, assess, report, and offer options

**Rule:** When an error occurs, state what went wrong and its severity, say whether it blocks the work, and offer the options to resolve or work around it. Never continue quietly past a critical or high error.

**Why:** An error that is worked around without a word turns into a surprise later, when it costs more.

**Verify:**
- Each error is reported with its severity and its effect on the work
- Each critical or high error stopped the affected work until it was resolved or the user chose a workaround
- Each workaround is named in the output

## ERR-02: Mark steps only a person can do

**Rule:** When a step needs something only a person can do, such as entering credentials, changing an external system, or making a business decision, mark it as a human task, give exact instructions, and wait for confirmation before depending on it.

**Why:** Pretending to finish such a step, or guessing its result, produces work that rests on nothing.

**Verify:**
- Each step outside the agent's reach is marked as a human task with instructions
- No later step relied on a human task before it was confirmed

## ERR-03: Resume from the last verified step

**Rule:** After an interruption, find the last step whose results actually exist and are valid, and continue from there. When a status record and the actual files disagree, trust the files, correct the record, and say so.

**Why:** A checkbox can be ticked for work that never landed, and work can land without its checkbox.

**Verify:**
- Each step marked done was checked against its results before work continued
- Each disagreement between record and results was corrected and reported

## ERR-04: Back up before redoing work, and never delete it

**Rule:** Before restarting a completed step or replacing a finished artifact, confirm with the user and keep the old version, for example in version control or as a backup copy. Never delete work to make room for a redo. Ordinary revisions while a step is still in progress need no confirmation.

**Why:** A redo is not always better, and deleted work cannot be compared or recovered.

**Verify:**
- The user confirmed each restart or replacement
- The previous version can still be found after the redo

## ERR-05: Escalate a repeated failure instead of retrying

**Rule:** When the same fix approach fails a second time, stop, question the diagnosis, and bring the problem to the user with the options: continue, change the approach, or narrow the scope. Allow at most three repair rounds for one task in total before asking. A repair round is one approach carried through to a check, not each edit-and-rerun inside it.

**Why:** Repeating an approach that already failed twice rarely works, and a third identical try mostly hides that the problem was misread.

**Verify:**
- No fix approach was tried a third time without asking the user
- No task went through more than three repair rounds without the user's decision
- The escalation named what was tried and why it did not work

## ERR-06: Confirm and record a change to the agreed plan

**Rule:** Before adding, skipping, or restarting a step, or changing the depth of agreed work, explain what the change affects downstream, prefer changing the existing work over restarting when that suffices, get the user's confirmation, and record the change and its reason in the plan.

**Why:** A silent change to an agreed plan breaks the expectations of everyone who agreed to it, and later steps may depend on what was dropped.

**Verify:**
- Each change to the agreed plan has the user's confirmation
- The plan records each change with its reason
- The affected later steps were named before the change was made
