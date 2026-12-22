---
summary: How to structure the steps, paths, loops, and files of a workflow another agent follows
level: must
status: active
---

# Workflow Design

## FLOW-01: Define each step's contract

**Rule:** Give each step its purpose, its inputs, its outputs, and the condition for leaving it. Mark a step that runs only sometimes as conditional, with testable conditions for running and for skipping it and what to do when the conditions are unclear. Keep dependencies between steps acyclic and pointing forward where possible.

**Why:** A step without a defined output or exit cannot be checked, and a vague run condition lets the target agent skip the step whenever it likes.

**Verify:**
- Each step names its inputs, outputs, and exit condition
- Each conditional step has testable run and skip conditions, and a fallback for unclear cases
- The step dependencies contain no cycle

## FLOW-02: Route every output path through the same quality check

**Rule:** When the workflow has several modes or branches, make every path pass the same verification before it produces output. No path may reach the output without it.

**Why:** An unverified side path is where unsafe or unreviewed output, such as leaked personal data, gets out.

**Verify:**
- Each path from input to output passes the shared verification step
- N/A for a workflow with a single path

## FLOW-03: Give every loop an exit

**Rule:** Bound every repeating part of the workflow with a maximum number of rounds, and in a scheduled or unattended workflow also with a time limit. Say what happens when a limit is reached, and say what happens to new work that appears during a round, such as deferring it to the next one. In a scheduled or unattended workflow, a wait for a person's approval also has a time limit and says what happens when it runs out.

**Why:** A loop with no exit runs until something outside stops it, and an unattended wait without a limit blocks every later round on one absent person.

**Verify:**
- Each loop states its round limit and its behavior at the limit
- In a scheduled or unattended workflow, each loop also states its time limit
- Each loop says how new work found during a round is handled
- In a scheduled or unattended workflow, each wait for approval has a time limit and a stated outcome

## FLOW-04: Put approval points where the target agent decides or commits

**Rule:** Place the target agent's approval points after it makes a key decision, after it produces a significant artifact, and before it produces something hard to undo. For a large or hard-to-reverse artifact, have the agent present a plan for approval before generating it. Do not add approval points after routine, low-risk steps.

**Why:** Approval points everywhere train users to approve without reading, and approval points in the wrong places miss the decisions that matter.

**Verify:**
- Each key decision, significant artifact, and irreversible output has an approval point
- Large or hard-to-reverse artifacts are planned and approved before generation
- No approval point follows a routine, reversible step without a stated reason

**Level:** should

## FLOW-05: Keep the entry file thin and give each rule one home

**Rule:** Let the entry file sequence the steps and point to the rule files, and keep detailed instructions in the file for their step. Put a rule that applies to several steps once in the shared rules, not in each step's file.

**Why:** An entry file that carries every detail becomes too long to follow, and a rule copied into several files drifts until the copies disagree.

**Verify:**
- The entry file holds the sequence and pointers, not step details
- No rule is stated in more than one file

**Level:** should

## FLOW-06: Tailor each borrowed rule to the domain

**Rule:** Adapt each rule taken from a template or a shared set to the target agent's domain: its terms, its risks, and its examples. When a borrowed rule does not apply, look for the domain's equivalent need first, then drop it with a stated reason.

**Why:** Generic rules give the target agent nothing it would not have done anyway, and a rule dropped without a reason may have covered a real need.

**Verify:**
- Each borrowed rule uses the domain's terms and examples
- Each dropped rule has a stated reason

**Level:** should
