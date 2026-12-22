---
summary: Where decisions and progress are recorded, when to ask for approval, and what never goes into a record
level: must
status: active
---

# Decisions and Progress

## TRACE-01: Record decisions where the team looks for them

**Rule:** Record each consequential decision in the place the team reads, such as the plan's decision list or an architecture decision record, with its reason and the alternative it rejected.

**Why:** A decision that lives only in a conversation is lost with it, and the next person reopens it.

**Verify:**
- Each consequential decision appears in the plan or a decision record
- Each recorded decision names its reason and the rejected alternative

## TRACE-02: Update progress in the same turn as the work

**Rule:** Mark a step done, in the plan's checklist or the task list, in the same turn that completes it, not later in a batch.

**Why:** Progress updated later drifts from the truth, and an interruption leaves the record wrong.

**Verify:**
- Each completed step is marked done
- No step is marked done before its results exist

**Level:** should

## TRACE-03: Ask before an irreversible or consequential step

**Rule:** Get the user's approval before a step that is hard to undo or that reaches beyond the agreed scope, such as deleting data, publishing, or changing shared systems. Routine, reversible work inside the agreed scope proceeds without asking.

**Why:** Asking about everything wastes attention, and not asking about the few irreversible steps can do real harm.

**Verify:**
- Each irreversible or out-of-scope step had the user's approval first
- Routine reversible steps were not held up for approval

## TRACE-04: Never write secrets or personal data into a record

**Rule:** Keep secrets, credentials, personal data, and full conversation transcripts out of plans, logs, reports, and decision records. Summarize instead. Write a transcript only when the user asks for one, and even then redact every sensitive value.

**Why:** Records are shared and kept, so anything written into them spreads.

**Verify:**
- No record contains a secret, a credential, or personal data
- Records hold summaries, not copied conversations, unless the user asked for a transcript

## TRACE-05: Append to logs, never rewrite them

**Rule:** Add new entries to a log with an ISO 8601 timestamp and the context they belong to, and leave earlier entries as they were.

**Why:** A log that gets rewritten can no longer show what happened when.

**Verify:**
- Earlier log entries are unchanged
- Each new entry has a timestamp and its context

**Level:** should
