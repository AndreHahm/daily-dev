---
summary: What to establish about a target agent before writing its rules
level: must
status: active
---

# Purpose and Scope

These rules apply when the work is a rule set, workflow, or instruction set that another AI agent will follow (the target agent).

## SCOPE-01: State the target agent's purpose before designing its rules

**Rule:** Before designing any rule, write down what the target agent fundamentally does, who interacts with it, the domain it works in, how broad its responsibility is, and what goes wrong if it behaves incorrectly.

**Why:** Rules written before the purpose is pinned down encode a guess, and the risk profile decides how strict every later rule must be.

**Verify:**
- The plan states the core function, the users, the domain, and the breadth of responsibility
- The plan names the main ways incorrect behavior would cause harm, and how serious each is

## SCOPE-02: List the capabilities the agent needs, by priority

**Rule:** List what the target agent must do, what it should do in support, how it checks its own work, how it communicates with its users, and how it handles problems.

**Why:** A rule set organized only around the main task tends to forget self-checking and error handling, which are where agents fail in practice.

**Verify:**
- Required and supporting capabilities are listed separately
- Self-checking, communication, and error handling each have at least one listed capability or a stated reason they are not needed

**Level:** should

## SCOPE-03: Write the scope as explicit in and out lists

**Rule:** State what the rule set covers and what it does not, across the workflow, the users, the domain, the error scenarios, and the integrations. Give each exclusion a reason, and name the items deferred to later.

**Why:** An unstated boundary gets redrawn by whoever writes the next rule, and the rule set grows or develops gaps without anyone deciding it.

**Verify:**
- Both an in-scope list and an out-of-scope list exist
- Each exclusion has a reason
- Deferred items are marked as deferred, not silently missing

## SCOPE-04: Map the stakeholders when there is more than one kind

**Rule:** When more than one kind of person uses, reviews, maintains, or depends on the target agent's output, list each kind with its goals, what it decides or approves, and the outputs it needs. Present conflicting needs with their trade-off and let the user decide which wins.

**Why:** A rule set shaped around one kind of user quietly fails the reviewer who approves its output or the maintainer who configures it.

**Verify:**
- Each kind of stakeholder is listed with its goals and what it may approve
- Each conflict between stakeholders' needs was presented to the user and the decision recorded
- N/A when a single kind of user is confirmed

**Level:** should

## SCOPE-05: Size the rule set to the agent, and measure before improving

**Rule:** Base the size of the rule set on what drives complexity: the number of steps, the conditional logic, the kinds of users, the domain risk, and the error scenarios. When scope exceeds what can be done well, deliver the core first and add the rest in later rounds. When improving an existing rule set, measure its current files instead of estimating them.

**Why:** Rule sets sized by habit end up padded for simple agents and thin for risky ones, and an improvement measured against a guess cannot show what changed.

**Verify:**
- The planned size is justified by named complexity drivers
- An oversized scope was split into a core and later rounds
- An improvement of an existing rule set starts from measured file sizes

**Level:** should
