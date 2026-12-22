---
summary: What counts as evidence, how to report checks, and how to grade results
level: must
status: active
---

# Verification and Evidence

## EVID-01: Back every claim of success with evidence

**Rule:** A claim that something works, passes, or complies cites its evidence: a `file:line`, a command and its output, a test name and its result, or a link.

**Why:** A claim without evidence cannot be checked, and a reviewer has to redo the work to trust it.

**Verify:**
- Each claim of success or compliance points at evidence a reader can follow
- Quoted command output is the actual output, not a paraphrase of what it should be

## EVID-02: Never present an unrun check as passed

**Rule:** Report only checks that actually ran as passed. Name every check that did not run and why, and label a manual walkthrough as manual.

**Why:** "Should pass" reported as "passes" is the most expensive kind of wrong status.

**Verify:**
- Every check reported as passed has a recorded run
- The report lists the checks that were not run, each with its reason
- Manual reviews are labeled as manual

## EVID-03: Run the available checks and record what happened

**Rule:** Run the builds, tests, and linters that apply to the change and are available. The checks that apply are the ones the project's own rules name for this kind of change, or, where the project names none, those that cover the changed files. Record the commands, the actual outcomes, the failures, and the blockers. Investigate failures the change may have caused. Give manual steps only for checks that cannot be run here.

**Why:** Instructions for checks are not results, and a failure the change caused is part of the change.

**Verify:**
- The checks the project names for this change, or those covering the changed files, ran with their commands and outcomes recorded
- Each failure was investigated or reported as a blocker
- Manual steps appear only for checks that could not run

## EVID-04: Grade against criteria with evidence

**Rule:** When judging a result against criteria, grade each criterion as PASS, PARTIAL, or FAIL with its evidence, and mark a criterion that does not apply as N/A with the reason.

**Why:** "Looks good" hides which criteria were checked. A per-criterion grade shows what is done and what is missing.

**Verify:**
- Each criterion has a grade and evidence
- Each N/A has a reason
- No criterion was graded PASS without evidence

**Level:** should

## EVID-05: Keep working files apart from deliverables

**Rule:** Keep scratch notes, intermediate reports, and other working files out of the deliverable's location, and never put a deliverable only in a scratch location.

**Why:** Working files mixed into deliverables get shipped by accident, and deliverables in scratch locations get lost.

**Verify:**
- The deliverable's location holds no working files
- Every deliverable is in its intended location
