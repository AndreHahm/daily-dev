# Spec Review Reference

## Review Instructions

Read project context (AGENTS.md and any existing codebase) to understand constraints. For any concrete codebase claim the spec makes (named functions, file locations, API shapes, data-flow assertions), open the cited file and verify it. Wrong factual claims about current code pass text-only review and surface later as unimplementable plans.

## What to Review

- **Structural completeness** — Spec has the mandatory sections `## Overview`, `## Requirements`, and `## Design`. Requirements uses unique `R<N>` IDs, numbered from `R1` when first drafted, with no duplicates, including across subheadings when requirements are grouped. IDs are never renumbered, so gaps left by removed requirements are expected and are not a finding. Every Design element traces to at least one requirement.
- **Completeness** — Missing requirements, undefined behavior, TODOs, placeholder text, or "TBD" markers that would block planning
- **Consistency** — Internal contradictions between sections (e.g., data model conflicts with API design, feature list conflicts with MVP scope)
- **Clarity** — Ambiguous requirements that could lead to misinterpretation during implementation
- **Codebase accuracy** — Concrete claims the spec makes about current code (named functions, file paths, type shapes, module boundaries, existing API surfaces) must match what is in the repo. Spot-check by opening the cited files. Flag wrong citations, misdescribed seams, and nonexistent-but-assumed APIs — these mislead planning the most. A claim that something does not exist, or that nothing does Y, needs the search behind it: run that search, and treat a text search alone as incomplete where reflection, string-keyed routes or config, generated code, or callers outside the repository could hide a use. Flag an absence claim the search cannot support.
- **Scope** — Spec focuses on a coherent system. No unconnected components or features that serve no specified consumer. Check the other direction too, judging what the user asked from the spec's Overview and the user's request when the prompt quotes it: a requirement or safeguard that delays, gates, caps, or skips part of what the user asked is a finding unless the spec records the conflict as an open question, and so is an omitted safeguard whose absence causes harm before anyone notices (lost or corrupted data, a silently wrong result); when unsure whether the omission lets such harm through, flag it
- **YAGNI** — Unrequested features, over-engineering, or premature abstractions that add complexity without clear value
- **Design Direction** — Whether the proposed system design is the simplest safe option. Before judging it, check whether existing code, a library, a framework feature, or existing infrastructure already solves the problem or part of it: a spec that builds what exists, or prefers a custom solution over an existing one without a specific technical reason, is a finding, and so is planned work that has already shipped. For each major decision, ask what evidence would prove it wrong and whether anyone looked, how costly it is to reverse (a high reversal cost on weak evidence makes it risky), which other decisions depend on it (foundational ones get the most scrutiny), and whether it is proportional to the problem. Challenge assumptions about users, environment, or dependencies and flag when a different approach would be safer or simpler. For a decision marked *Settled by the user*, the rule under What to Ignore applies instead
- **Failure Modes** — Failures the system will actually meet in use that the spec leaves unaddressed: who depends on it, what they see when it fails, and who notices. What the change itself does to existing data, callers, or public contracts is always in scope, so a migration that can lose data is a finding. Any other failure nothing in the spec's use makes likely is not a finding, and neither is a failure the spec names as out of scope with a reason
- **Data Integrity** — When the design changes persistent data, the spec states the stances planning needs: which existing data must survive and in what shape, whether the change must be reversible, how existing records get new required values, the consistency invariants that must hold, and privacy constraints (PII, retention, deletion). When it grows data or touches a hot path, it states the expected volume. Flag a missing stance only where the design changes data that already exists or will grow
- **Security** — Whether the spec commits to the security stances its design needs, not how to implement them: it names the attack surface it adds (endpoints, commands, data stores, integrations, new inputs), states who may use each feature, identifies the sensitive data it handles and requires protecting it, says what it trusts third parties with and what happens when one fails or is compromised, and requires secrets to be kept out of code, logs, and version control. Name the top exploits the design would allow as written (the most likely, the most damaging, and the least obvious), each with the requirement that would prevent it. Report only a gap you can trace from an input the design accepts to the harm
- **Premise** — Whether the problem the spec solves is the real one: a different framing that leads to a simpler or more effective system, requirements that solve a stand-in for the outcome users want, goals no requirement serves or requirements that serve no goal, success criteria that could all pass while the problem remains, or a need that is hypothetical rather than shown by evidence such as reported pain, incidents, or measurements. Also read `STRATEGY.md` at the repository root, or `PRODUCT.md` or `VISION.md` when it is absent or lacks what is needed, taking its purpose, positioning, active tracks, and boundaries or non-goals by meaning, since heading names vary. Flag a spec decision that pulls away from the active tracks or the positioning, or that lands inside a stated boundary or non-goal. When `CONCEPTS.md` exists at the root, flag a synonym used in place of one of its canonical terms.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. It would cause problems during implementation planning or lead to building the wrong thing
2. The issue is discrete and actionable (not a vague concern or general suggestion)
3. The author would likely fix the issue if made aware of it
4. The issue is clearly not an intentional design choice, OR it challenges a design choice with evidence of concrete failure modes or a simpler alternative

## Priority Levels

- **P0** — Spec is fundamentally flawed. Missing core requirement or internal contradiction that blocks planning
- **P1** — Significant gap that will likely cause planning or implementation problems
- **P2** — Moderate issue that should be addressed before planning
- **P3** — Minor improvement

A P0 or P1 finding names a concrete consequence someone will hit if the spec is planned as written. A critique of how strong the argument is ("motivation is thin") is P2 or P3. Grade by that consequence, not by how confident you are.

## What to Ignore

- Alternatives to a decision marked *Settled by the user*. Challenge a settled decision only with evidence that it cannot work: a conflicting constraint or a missing capability, not a disadvantage
- Wording, stylistic, or cosmetic preferences that don't affect clarity
- A visual aid (ASCII diagram, mermaid block, illustrative table) that repeats the prose. Never recommend deleting one; when it disagrees with the prose (drifted counts, stale labels, wrong order), the fix updates the visual aid
- An omission that another section addresses. Search the whole document before flagging one
- A choice that deliberately differs from a precedent: it is a decision, not an error. Flag it only when the document seems unaware of the precedent
- Alternative architectural approaches without evidence of concrete advantages over the chosen one
- Theoretical attack surface with no exploit path under the design the spec describes
- Suggestions that add complexity without clear planning value
