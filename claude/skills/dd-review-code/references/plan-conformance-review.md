# Plan Conformance Review Reference

## Review Instructions

1. Read the plan file named in your prompt in full. Collect its implementation steps, requirements, Key Decisions, and anything it defers or lists as not built.
2. Read the change in scope, then check it against the plan in both directions.

## What to Review

- **Unaddressed plan item** — an implementation step or requirement the change does not carry out, or carries out only in part
- **Divergence from a Key Decision** — the change does something differently from what the plan's Key Decisions record
- **Unrequested behavior rule** — the change adds a decision about what users or callers observe that the plan never made, such as silently dropping a repeated request. Internal structure, refactors, and handling of inputs a requirement already covers are not behavior rules.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. The finding quotes both the plan text it concerns and the code line it concerns
2. For an unaddressed item, neither the change nor the existing code carries it out
3. The plan item is in scope for this change: items the plan defers, marks out of scope, or lists as considered and not built are not unaddressed

## Priority Levels

- **P1** — An unaddressed plan item or a divergence from a Key Decision marked settled by the user, when the plan was passed in or named
- **P2** — Any other divergence from a Key Decision, or an unaddressed plan item when the plan was matched from the branch name, which makes it a hint rather than a contract
- **P3** — An unrequested behavior rule. Whether the rule is wanted is the user's decision, and a correct change is no evidence either way.

## What to Ignore

- Wording, ordering, or formatting differences that leave the plan's intent intact
- Steps the plan assigns to a different change

**Extra metadata:** `**Plan:** <plan path>:<line> — <quoted plan text>`

**Verdict label:** `Plan Conformance: <conforms | gaps found>`. Report `gaps found` only when an unaddressed plan item or a Key Decision divergence clears the criteria; otherwise report `conforms`, even when unrequested behavior rules are listed.
