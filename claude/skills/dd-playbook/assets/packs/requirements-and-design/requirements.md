---
summary: What a requirements document establishes before design starts, and how complete and testable it must be
level: must
status: active
---

# Requirements

## REQ-01: Open with the intent of the request

**Rule:** Start a requirements document with the request in one or two sentences, its type (new feature, bug fix, refactoring, upgrade, migration, enhancement, or new project), its scope (one file, one component, several components, the whole system, or several systems), and its complexity.

**Why:** The type, scope, and complexity decide how much the rest of the document needs, and a reader who disagrees with them should see that first.

**Verify:**
- The document opens with the request, its type, its scope, and its complexity
- The depth of the rest of the document fits that scope and complexity

**Level:** should

## REQ-02: Trace requirements when the risk calls for it

**Rule:** When the change is high-risk, critical to the system, or has several stakeholders, give each requirement an ID, name its source (a person, a document, or an answer), and name the check that will show it is met.

**Why:** In risky work a requirement that cannot be traced to a source or to a check is the one that gets dropped or disputed.

**Verify:**
- In high-risk or multi-stakeholder work, each requirement has an ID, a source, and a check
- Work below that bar is not loaded with traceability it does not need

**Level:** should

## REQ-03: Cover every completeness category

**Rule:** Before calling requirements complete, go through each category: functional behavior, non-functional qualities, user scenarios including edge and error cases, business context (goals, constraints, success criteria), technical context (integration points, data, system boundaries), and quality attributes (reliability, maintainability, testability, accessibility). Each category is covered, marked not applicable with a reason, or listed as an open question.

**Why:** Gaps in requirements surface later as design rework or as defects, and the missing category is usually the one nobody thought about.

**Verify:**
- Each of the six categories is covered, marked not applicable with a reason, or listed as open
- The success criteria say how the result will be judged
- Error and edge cases appear among the user scenarios

## REQ-04: Make every requirement checkable

**Rule:** Write a functional requirement as behavior someone can observe. Write a non-functional requirement as a measurable target, such as a response time, an error rate, or a supported load, never as an adjective like "fast" or "secure". A target that is not known yet is listed as an open question.

**Why:** A requirement that cannot be checked cannot be met or failed, so it gives neither design nor testing anything to work toward.

**Verify:**
- Functional and non-functional requirements are listed apart
- Each functional requirement describes observable behavior
- Each non-functional requirement has a measurable target or is listed as open

## REQ-05: Carry every resolved answer into the requirements

**Rule:** When questions were asked about the request, put each answer that settles a requirement into the document, and keep open the questions that remain open.

**Why:** An answer that lives only in a conversation is lost the moment design starts.

**Verify:**
- Each answer that settled a requirement appears in the document
- Unresolved questions are listed as open, not silently decided

**Level:** should
