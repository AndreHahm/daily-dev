---
summary: What to establish about an existing codebase before planning a change to it
level: must
status: active
---

# Brownfield Analysis

These rules apply when a plan changes existing code beyond a local edit: a change that crosses a component boundary or alters a shared interface or data model.

## BROWN-01: Know the structure of the area being changed

**Rule:** Before planning the change, establish for the area it touches: the components and their responsibilities, the languages and frameworks with their versions, the build system and the build dependencies between packages, and the integration points (external interfaces, data stores, outside services).

**Why:** A plan built on an assumed structure proposes changes the system cannot take and misses the parts that have to move with it.

**Verify:**
- The components in the affected area are named with their responsibilities
- Languages, frameworks, and their versions are stated
- The build system and the build dependencies between affected packages are stated
- The integration points of the affected area are listed

## BROWN-02: Find everything that depends on what changes

**Rule:** Survey the whole workspace, not only the packages the request names. Find every consumer of each interface, model, or component the change touches, including infrastructure definitions, deployment scripts, shared models, client libraries, and tests.

**Why:** The parts that break are usually the ones the request did not mention.

**Verify:**
- Each changed interface, model, or component has its consumers listed
- Infrastructure, deployment, client, and test code were included in the search
- The plan covers or explicitly excludes each consumer

## BROWN-03: Reuse an earlier analysis only while it matches the code

**Rule:** Before relying on an existing analysis of the codebase, check that it still describes the current code. A date is only a hint. Redo the stale parts, or the whole analysis when the user asks, and record the commit or date the analysis describes.

**Why:** A stale analysis is worse than none, because it is trusted.

**Verify:**
- The analysis was checked against the current code before use
- Stale parts were redone or marked stale
- The analysis names the commit or date it describes

## BROWN-04: Establish the safety net before changing the code

**Rule:** State what tests cover the affected area, which checks run automatically, and where coverage is missing, so the plan adds tests where the change has none.

**Why:** Changing code without knowing its safety net turns an unnoticed regression into a production defect.

**Verify:**
- The tests covering the affected area are named, or their absence is stated
- The automated checks that run on the change are named
- The plan adds coverage where the affected area has none

**Level:** should

## BROWN-05: Record the patterns to follow and the debt not to copy

**Rule:** Note the design patterns and conventions the affected area uses, with where they are used, and the anti-patterns and known technical debt there, so the change follows the first and does not spread the second.

**Why:** New code copies whatever it sits next to, good or bad.

**Verify:**
- The patterns the change should follow are named with a location
- Known anti-patterns or debt in the area are named

**Level:** should

## BROWN-06: Understand the business purpose of the affected area

**Rule:** State what the affected components do in business terms and which business transactions they carry out.

**Why:** A change that is correct in code can still break a business transaction nobody knew ran through it.

**Verify:**
- The business purpose of each affected component is stated
- The business transactions that pass through the affected area are listed

**Level:** should
