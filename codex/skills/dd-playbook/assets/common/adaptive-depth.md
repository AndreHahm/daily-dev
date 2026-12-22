---
summary: Which steps to run and how much detail each one needs
level: must
status: active
---

# Adaptive Depth

## DEPTH-01: Run only the steps that add value, and say what was skipped

**Rule:** Decide for each optional step whether it adds value for this task. Report every step that was skipped and why.

**Why:** A fixed sequence wastes effort on simple work, and a silent skip hides a gap that someone may need to know about.

**Verify:**
- Every skipped step is named with its reason
- No step was skipped only because it is slow when the task's risk called for it

**Level:** should

## DEPTH-02: Scale the detail to the task

**Rule:** Set the detail of each output by the clarity of the request, the complexity of the problem, the scope (one file, one component, or the whole system), the risk of a mistake, the context already available, and any preference the user stated. Do not inflate simple work, and do not cut short complex work.

**Why:** The same template at the same depth is too heavy for a small fix and too thin for a migration.

**Verify:**
- A simple change has short outputs with the essential points
- A complex or risky change covers alternatives, edge cases, and traceability where they matter
- A preference the user stated for brevity or detail was followed

**Level:** should

## DEPTH-03: A step that runs produces all of its outputs

**Rule:** When a step runs, it produces every output it is defined to produce. Depth changes only how detailed those outputs are, never whether they exist.

**Why:** Later steps and people rely on an output existing once its step ran. A missing output looks the same as a forgotten one.

**Verify:**
- Each step that ran has all of its defined outputs
- An output kept short says so instead of being left out
