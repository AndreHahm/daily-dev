---
summary: When user stories pay off, and what personas, stories, and acceptance criteria must hold
level: must
status: active
---

# User Stories

## STORY-01: Write stories when they pay off

**Rule:** Write user stories for new functionality users interact with, changes to existing user workflows or interfaces, systems with several types of users, interfaces that outside users or systems consume, business logic with several scenarios, and work that several teams must understand alike. Skip them for refactoring with no user impact, isolated bug fixes with a clear scope, infrastructure-only changes, developer tooling, and documentation. When user-facing work sits on the line, write them.

**Why:** Stories cost effort that pays back in shared understanding and testable criteria, and that payback is small when nothing user-facing changes.

**Verify:**
- User-facing work that meets one of the criteria has stories
- The decision to write or skip stories names the criterion it rests on

**Level:** should

## STORY-02: Define the personas the stories serve

**Rule:** When the work serves more than one type of user, describe each type as a persona with its role, goals, and relevant characteristics. Each story names its persona, and each persona appears in at least one story.

**Why:** A story without a clear user hides whose need it meets, and a persona no story uses is noise.

**Verify:**
- Each story names a defined persona
- Each persona is used by at least one story

**Level:** should

## STORY-03: Give every story testable acceptance criteria

**Rule:** Each story has acceptance criteria that describe an observable outcome someone can check. Include the error or edge cases that the story's scenario has.

**Why:** Acceptance criteria are what turns a story into something implementation and testing can be held to.

**Verify:**
- Every story has acceptance criteria
- Each criterion describes an outcome that can be checked as met or not met
- Stories with an error or edge case have a criterion for it

## STORY-04: Cover every user-facing requirement

**Rule:** When requirements exist, every user-facing requirement is covered by at least one story, and every story traces back to a requirement.

**Why:** A requirement with no story is not built, and a story with no requirement is scope nobody asked for.

**Verify:**
- Each user-facing requirement maps to at least one story
- Each story maps to a requirement

**Level:** should

## STORY-05: Keep stories small, independent, and free of implementation

**Rule:** Write each story so it delivers value on its own, can be estimated, is small enough to finish in one piece of work, and can be built without waiting on another story where possible. Describe the user's need and outcome, not technical tasks, timelines, or sprint plans.

**Why:** Large or entangled stories cannot be planned or tested on their own, and implementation detail in a story closes off choices that belong to design.

**Verify:**
- No story bundles several separate outcomes
- Dependencies between stories are named where they exist
- Stories contain no technical tasks, schedules, or sprint assignments

**Level:** should

## STORY-06: Organize stories by one stated approach

**Rule:** Choose how the stories are organized, for example by user journey, feature, persona, business domain, or epics with sub-stories, and state the choice. A mix states which approach applies where.

**Why:** Stories grouped without a stated approach overlap and leave gaps that are hard to see.

**Verify:**
- The organizing approach is stated
- A mixed approach says when each part applies

**Level:** should
