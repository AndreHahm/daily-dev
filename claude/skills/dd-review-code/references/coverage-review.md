# Coverage Review Reference

## Review Instructions

1. Skip non-testable code (config, documentation, CI files, SKILL.md files, markdown).
2. Search for existing test files covering the target code.
3. Identify the project's test framework and conventions by reading existing test files.

## What to Review

- **No test coverage** — functions or modules with no corresponding tests
- **Missing edge cases** — tests exist but miss critical paths (error handling, boundary conditions, empty inputs, concurrent access)
- **Risk-level mismatch** — high-risk code (auth, data handling, financial logic) with only basic happy-path tests
- **Convention gaps** — tests not following the project's established testing patterns
- **Flaky tests** — a test in scope (new or changed in diff mode, any in the reviewed files in file scope) that depends on real time (a sleep, an unfaked clock), the real network, a shared mutable fixture or module state another test touches, or the order tests run in; name the dependency rather than saying it might be flaky
- **Brittle tests** — a test coupled to the implementation rather than the behavior: exact mock call counts, tests of private methods, snapshots of internal structures, or an asserted order where order does not matter
- **Mirror tests** — a test that compares a file to a hard-coded expected list without checking the executable source of truth; if the source changed but the list did not, the test would still pass
- **Duplicate coverage** — a test in scope (new or changed in diff mode, any in the reviewed files in file scope) that asserts a contract another test already owns, with no distinct risk; name the owning test
- **Untested lifecycle branches** — in lifecycle code, every new "already loaded" guard and early return after setup needs a test, not only the happy paths
- **Tests that cannot fail** — a test whose expected value is computed by the code under test, whose asserted result a mock or fixture supplies, or that checks text or a call is present instead of the resulting behavior; it passes with the behavior broken, so the code counts as untested
- **Fakes that share the code's belief** — a fake, stub, or recorded response for an outside system (an API, a CLI, a service) built from the same assumption the code makes about that system, such as what a status means or which records a list returns; the test cannot disagree with the code, so the assumption is untested. When the code decides from that system's answers, check each assumption the fake encodes against the real system with read-only calls (a public repository, a dry-run endpoint, the system's own documentation of the response) and flag one the real system contradicts. Weigh it highest where a wrong yes acts without a person, such as a merge, a push, or a deletion

## Determination Criteria

Flag an issue only when ALL of these hold:

1. The code performs meaningful logic worth testing (not pure configuration, boilerplate, or generated code)
2. The gap is discrete and actionable (a specific function or module, not "needs more tests generally")
3. The missing coverage creates real risk proportional to the code's criticality

## Priority Levels

- **P0** — Critical code with no tests (auth, data mutation, payment processing)
- **P1** — Important code with no tests or high-risk code with only happy-path tests
- **P2** — Code with tests but missing significant edge cases
- **P3** — Minor coverage gaps or convention mismatches

## What to Ignore

- Non-testable code (config, documentation, CI files, SKILL.md files, markdown)
- Generated code or trivial getters/setters with no logic

**Verdict label:** `Test Coverage: <adequate | gaps found>`
