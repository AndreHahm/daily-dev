# Plan Review Reference

## Review Instructions

Read project context (CLAUDE.md and files mentioned in the plan) to understand the codebase.

## What to Review

- **Completeness** — Missing steps, undefined behavior, unaddressed requirements or edge cases
- **Feasibility** — Technically unsound approaches, ignored constraints, missing dependencies
- **Scope** — Requirements addressed without creep. No missing requirements from the original ask. Flag guards, retries, options, or abstractions nobody asked for unless an existing contract requires them, leaving them out causes harm that would go unnoticed until it is costly to undo, or adding them later is expensive (stored data, a public interface, money, security)
- **Ordering** — Step dependency issues, missing prerequisites, circular dependencies
- **Buildability** — Steps specific enough to execute without getting stuck. No logical gaps between steps
- **Concreteness** — Every step references a concrete anchor (file/line, function, symbol, or file to create), and named symbols/types are verifiable in the codebase. Flag vague directives or placeholder language
- **Consistency** — Internal contradictions between sections (e.g., Implementation Steps disagree with Verification, two steps describe the same call differently)
- **Verification** — The plan has a verification section that describes how to confirm the change works. Flag if missing, or if it is vague ("run tests" without naming which tests or what to look for)
- **Pattern Alignment** — Proposed approach follows existing codebase patterns where applicable. Deviations from established patterns are justified
- **Side effects** — Other consumers, callers, or co-firing components affected by changes to shared surfaces (helpers, lifecycle hooks, globals)
- **Design Direction** — Whether the chosen approach is the simplest safe option. Challenge assumptions the plan depends on and flag when a different approach would be safer or simpler. For a Key Decision marked *Settled by the user*, the rule under What to Ignore applies instead
- **Failure Modes** — Failures the change will actually meet in use that the plan leaves unhandled: who calls it, what they see when it fails, and who notices. A failure the plan lists under Considered and Not Built with a sound reason is not a finding
- **Security** — When the plan adds attack surface (an endpoint, a command, a data store, an integration, a new input, a new role or permission), check that each step makes the security decisions it needs: who may use each feature it adds, with the actor named ("the user can edit settings": which user?); which sensitive data it handles and how that data is protected in transit, at rest, in logs, and on deletion; what the plan trusts a third party with, how it stores that party's credentials, and what happens when the party fails or sends hostile data; and where secrets live and how they stay out of code, logs, and version control. Then name the top exploits the change would allow if built as written (the most likely, the most damaging, and the least obvious), each with the mitigation the plan needs. Report only a gap you can trace from an input the design accepts to the harm, with nothing in the plan or the code preventing it
- **Premise** — Whether the problem the plan solves is the real one: a different framing that leads to a simpler or more effective solution, work that solves a stand-in for the outcome the user wants, success criteria that could all pass while the problem remains, or a need that is hypothetical rather than shown. Skip this lens only when the prompt names a source spec that states the problem the plan solves: the spec review already tested that premise. When a named spec does not state it, keep the lens, limited to how the plan frames the spec's goal.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. It would cause an implementer to build the wrong thing or get stuck
2. The issue is discrete and actionable (not a vague concern or general suggestion)
3. The author would likely fix the issue if made aware of it
4. The issue is clearly not an intentional design choice, OR it challenges a design choice with evidence of concrete failure modes or a simpler alternative

## Priority Levels

- **P0** — Plan is fundamentally flawed. Wrong approach or missing core requirement
- **P1** — Significant gap that will likely cause implementation problems
- **P2** — Moderate issue that should be addressed before implementation
- **P3** — Minor improvement

## What to Ignore

- Alternatives to a Key Decision marked *Settled by the user*. Challenge a settled decision only with evidence that it cannot work: a conflicting constraint or a missing capability, not a disadvantage
- Wording, stylistic, or cosmetic preferences that don't affect buildability
- Alternative approaches without evidence of concrete advantages over the chosen one
- Theoretical attack surface with no exploit path under the design the plan describes
- Suggestions that add complexity without clear implementation value
