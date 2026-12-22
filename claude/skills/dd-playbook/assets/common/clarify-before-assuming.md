---
summary: When to ask instead of assume, and how to ask and check the answers
level: must
status: active
---

# Clarify Before Assuming

## ASK-01: Ask when a material point is ambiguous

**Rule:** When something that would change the outcome, the scope, or an irreversible choice is unclear, ask before acting on it. State smaller assumptions explicitly and continue.

**Why:** A wrong assumption costs far more than a question, and it repeats in every step built on it.

**Verify:**
- Each ambiguity that could change the result was asked about, not decided silently
- Each assumption made without asking is stated in the output
- A complex request did not pass without any question unless the request was already complete

## ASK-02: Name the limits of what you know

**Rule:** Do not present general knowledge as a fact about this project, its domain, or its rules. Check the source, or say what is unverified and ask the user.

**Why:** Confident answers from general knowledge are a common source of wrong requirements and wrong designs.

**Verify:**
- Claims about the project rest on its files, history, or the user's statements
- Domain points that were not checked are marked as unverified

**Level:** should

## ASK-03: Offer real options and room for a free answer

**Rule:** A question offers only realistic options that exclude each other, puts the recommended one first, and always leaves room for an answer of the user's own. Do not invent options to fill a list.

**Why:** Padded or overlapping options push the user toward an answer that does not fit.

**Verify:**
- Every option is a choice someone could reasonably make
- The options do not overlap
- A free-form answer is possible
- When one option is recommended, it comes first and says so

## ASK-04: Check every answer and follow up

**Rule:** Read each answer for vague wording ("depends", "maybe", "not sure", "a mix of"), undefined terms, missing parts, and assumptions the context has not established. Ask a targeted follow-up for each one.

**Why:** A vague answer accepted as clear becomes an assumption with the user's name on it.

**Verify:**
- Every answer was checked before work continued on it
- Each vague, incomplete, or undefined answer got a follow-up question

## ASK-05: Do not proceed past a contradiction

**Rule:** When two answers, or two sources, contradict each other, name both, explain the conflict, and ask which holds. Work that depends on the point waits until it is resolved.

**Why:** Building on both sides of a contradiction guarantees rework.

**Verify:**
- Each contradiction found was shown to the user with both sides
- No work that depends on an open contradiction was completed

## ASK-06: Ask through the structured question tool

**Rule:** Ask through the tool's structured question feature when it has one. Write the questions to a file with an `[Answer]:` line under each only when no such feature is available, for example in a subagent or an unattended run, and say where the file is.

**Why:** Structured questions are easy to answer and hard to miss. A question file is the fallback that still works without a live user.

**Verify:**
- Questions used the structured question feature where it was available
- A question file, when used, has an `[Answer]:` line for each question and was named in the output

**Level:** should
