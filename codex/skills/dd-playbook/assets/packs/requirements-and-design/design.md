---
summary: What a design states about impact, components, units of work, and business rules
level: must
status: active
---

# Design

## DESIGN-01: Assess the impact before designing a cross-boundary change

**Rule:** When a change crosses a component boundary, or touches a data model, a public interface, or a non-functional quality, state for each impact area whether it is affected and how: user-facing behavior, structure, data model, interfaces and contracts, and non-functional qualities. State the risk level (low, medium, high, or critical) and how the change would be rolled back.

**Why:** Impact found during implementation costs a redesign, and a change without a rollback path turns a failed release into an outage.

**Verify:**
- Each of the five impact areas is marked affected or not, with a description when affected
- The risk level and the rollback path are stated

## DESIGN-02: Give each new or changed component a responsibility and an interface

**Rule:** When a design adds a component or changes a component's boundary, name the component, state its purpose and responsibilities, and define its interface: the operations it offers with their inputs and outputs. Leave detailed business logic to the business rules (DESIGN-05).

**Why:** A component with an unstated responsibility collects unrelated work, and an undefined interface is renegotiated by every caller.

**Verify:**
- Each new or changed component has a purpose, responsibilities, and an interface
- Each operation in an interface names its inputs and outputs
- No two components claim the same responsibility

## DESIGN-03: Map the dependencies between components

**Rule:** State which components depend on which, and how they communicate, for example a direct call, an event, or shared data. Name the reason for any dependency cycle.

**Why:** Hidden dependencies decide the order of work and the blast radius of a failure, and they surface late when nobody wrote them down.

**Verify:**
- Each dependency between new or changed components is listed with its communication pattern
- Each cycle has a stated reason

**Level:** should

## DESIGN-04: Split work into units with clear boundaries and an order

**Rule:** When work is split into more than one unit, draw the unit boundaries along business capabilities or domains, list each unit's responsibilities and dependencies, assign every story or requirement to exactly one unit, and state the order in which units must land, including the shared interfaces they coordinate on and how to recover when one fails midway.

**Why:** Overlapping units duplicate work, unassigned requirements are never built, and units landed in the wrong order break each other.

**Verify:**
- Each unit lists its responsibilities and dependencies
- Each story or requirement belongs to exactly one unit
- The order of units follows their dependencies, and the shared interfaces are named
- A recovery path exists for a failure partway through the sequence

## DESIGN-05: State business rules explicitly and without technology

**Rule:** For logic with decisions, validation, or constraints, write each business rule as its condition, its outcome, and what happens when it is violated, and describe the domain entities and their relationships. Keep frameworks, storage, and infrastructure out of the rules.

**Why:** Business rules left implicit end up scattered through the code, and rules tied to a technology must be rewritten when the technology changes.

**Verify:**
- Each business rule states its condition, outcome, and violation behavior
- Error scenarios, edge cases, and alternative flows have rules
- Domain entities and their relationships are described
- The rules name no framework, storage product, or infrastructure

## DESIGN-06: Describe user interface components when the work has them

**Rule:** When the work includes a user interface, describe the component hierarchy, each component's inputs and state, the user interactions, the form validation rules, and which backend operation each component calls.

**Why:** Interface behavior left undesigned is decided ad hoc in code and diverges from the backend it depends on.

**Verify:**
- The component hierarchy, inputs, and state are described
- Each form has its validation rules
- Each component that calls the backend names the operation it calls

**Level:** should
