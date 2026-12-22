---
summary: Completeness, consistency, and source contamination checks for a finished rule set
level: must
status: active
---

# Rule Set Review

## RSET-01: Cover every path through the workflow

**Rule:** Trace each path from start to end, including the path where each conditional step is skipped. Every step on every path has real instructions, not a placeholder, and a defined next step. No step is unreachable, and none is a dead end.

**Why:** The paths nobody walks through during writing, usually the skip paths, are where the target agent finds no instruction and improvises.

**Verify:**
- Each path, including each skip path, was traced and reaches a defined end
- No step on any path is empty or a placeholder
- No step is unreachable, and no step except the last has an undefined next step

## RSET-02: Reconcile the design with the agreed scope

**Rule:** Check that each in-scope item and each required capability maps to at least one rule or step, and that nothing listed as out of scope appears in the rule set. Add what is missing, or move it out of scope with a reason.

**Why:** Scope items drop out between planning and writing without anyone deciding it, and out-of-scope behavior creeps in the same way.

**Verify:**
- Each in-scope item and required capability points at a rule or step
- No out-of-scope item appears in the rules
- Each item moved out of scope during the review has a reason

## RSET-03: Make the files agree with each other

**Rule:** Check that the entry file and the rule files use the same step names, order, run conditions, levels, and severity terms, and that no rule contradicts another. When files disagree, align them to the one the design approved, and update everything that refers to the changed text.

**Why:** A target agent that meets two versions of the same instruction follows whichever it read last.

**Verify:**
- Step names, order, and conditions match between the entry file and each step's file
- No two rules give conflicting instructions for the same situation
- References to changed text were updated with it

## RSET-04: Scan a derived rule set for its source

**Rule:** When the rule set was derived from an existing one, search every file for the source's project names and codes, names of people, hard-coded identifiers (ticket and document IDs, URLs, workspace or space IDs), and dates or numbers specific to the source. Replace each match with the target's value or a generic placeholder, scan again, and finish the review only when no match remains.

**Why:** Values copied from the source rule set make the target agent act on another project's resources and people.

**Verify:**
- The scan covered all four kinds of match in every file, or is N/A because the rule set has no source
- Each match was replaced, and a second scan found none

## RSET-05: Judge depth by behavior, not size

**Rule:** Call a file too thin only when it lacks something the target agent needs to perform its step, such as an instruction, a domain-specific error case, or an example where the behavior is unclear without one. Do not add content to reach a line or file count.

**Why:** Size targets produce padding the agent must read through, and they hide a missing instruction behind a file that looks long enough.

**Verify:**
- Each depth finding names the behavior that is missing
- No content was added only to meet a size target

**Level:** should
