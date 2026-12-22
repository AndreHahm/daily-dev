---
summary: When and how code with identifiable properties gets property-based tests alongside example-based ones
level: must
status: active
---

# Property-Based Testing

A property-based test states an invariant that must hold for all valid inputs, lets a framework generate inputs to find a counterexample, and shrinks a failure to a minimal case. It complements example-based tests and never replaces them.

**Partial mode:** when the team enabled this section in partial mode, the rules cover only pure functions and round-trip pairs, and only PBT-02, PBT-03, PBT-07, PBT-08, and PBT-09 are `must`. The other rules are `should`.

The property categories follow Scott Wlaschin's "Choosing properties for property-based testing".

## PBT-01: Identify testable properties while planning

**Rule:** While planning a unit with business logic, data transformations, or algorithms, list its testable properties by category, and carry that list into the implementation plan as test requirements. The categories are: round trip (`decode(encode(x)) == x`), invariant (`measure(f(x)) == measure(x)`), idempotence (`f(f(x)) == f(x)`), commutativity (`f(g(x)) == g(f(x))`), oracle (`f(x) == reference(x)`), induction (a property on `x` implies it on `x` plus one element), and easy verification (`verify(solve(x))`).

**Why:** Properties found during design shape the tests and often the interface. Found afterward, they rarely get tested.

**Verify:**
- The plan or design lists the testable properties per component
- Each property names one of the categories
- A component without properties is marked "no testable properties" with a short reason
- The implementation plan's test steps cite the listed properties

## PBT-02: Test every round trip

**Rule:** Give every operation with a logical inverse, such as serialization, encoding, parsing and formatting, encryption with an available key, or the data-mapping layer of a database write and read, a property-based test that generates valid inputs (PBT-07) and asserts the round trip returns the original value.

**Why:** Round trips are the cheapest property to state, and they catch the escaping, encoding, and precision bugs that examples miss.

**Verify:**
- Every serialize/deserialize, encode/decode, and parse/format pair has a round-trip property test, or documents why the transformation is lossy
- Round-trip tests use generated inputs, not hardcoded examples
- A lossy transformation documents its acceptable deviation and is tested within that tolerance

## PBT-03: Test documented invariants

**Rule:** Give each documented invariant of a function, such as size or element preservation, an ordering guarantee, a range constraint, type preservation, or a business rule ("a balance never goes negative after a valid transaction"), a property-based test over generated inputs that include boundary values.

**Why:** An invariant checked on a few examples is an example, not an invariant.

**Verify:**
- Each documented invariant has a property-based test
- The generated inputs include boundary values
- Business-rule invariants found during planning are covered
- Invariant tests state the general rule instead of repeating the exact assertions of example-based tests

## PBT-04: Prove claimed idempotence

**Rule:** Give every operation that claims or requires idempotence, such as idempotent API methods, normalization, cache population, deduplication, applying configuration, or message handling under at-least-once delivery, a property-based test that asserts `f(f(x)) == f(x)`.

**Why:** Retries and redelivery rely on idempotence, and a violation shows up only under the duplicate traffic that tests rarely produce.

**Verify:**
- Every operation documented as idempotent has a test asserting `f(f(x)) == f(x)`
- The tests use domain generators, not only primitives
- For stateful operations, the test compares the observable state after one and after repeated application

## PBT-05: Compare against an oracle when one exists

**Rule:** When a reference implementation, a simplified model, or a known-correct algorithm exists or is easy to write, for example for an optimized algorithm, refactored legacy code, or a parallel version of sequential code, add a property-based test that asserts the system under test matches it on generated inputs.

**Why:** An oracle checks the whole output on every input, which no hand-picked example set can do.

**Verify:**
- Where a reference implementation exists or is trivial to write, an oracle test is present
- The generated inputs cover normal, boundary, and adversarial cases
- Equivalence is defined precisely: exact, structural, or within a documented tolerance
- Where no oracle exists, the rule is marked N/A with the reason

## PBT-06: Test stateful components with command sequences

**Rule:** Evaluate every component whose results depend on earlier operations, such as caches, state machines, queues, sessions, or order pipelines, for stateful property testing. Such a test runs generated sequences of valid commands, of varying length and including the empty sequence, against both the component and a simplified model, and compares their observable state after each command.

**Why:** Bugs in stateful code hide in particular orders of operations that nobody thinks to write down.

**Verify:**
- Each stateful component found during planning has a stateful property test, or documents why it does not need one
- A simplified model is defined for the comparison
- The command generators produce valid sequences with realistic parameters
- Invariants are checked after each command, not only at the end

## PBT-07: Use domain generators

**Rule:** Generate inputs with domain-specific generators that respect business constraints, such as valid email formats, positive amounts, and valid date ranges, constrain numbers to realistic ranges, and keep nested data structurally valid. Include boundary values such as empty collections, zero, maximum values, and Unicode text, and define shared generators once as test utilities.

**Why:** Random strings for an email field or unbounded integers for an age produce meaningless cases and miss real bugs.

**Verify:**
- No property test uses only a bare primitive generator for a domain-typed parameter
- Domain objects used in property tests have custom generators
- The generators respect the documented business constraints
- Tests that share a domain type share its generator definition

## PBT-08: Keep shrinking on and failures reproducible

**Rule:** Leave the framework's shrinking enabled unless a documented technical reason prevents it. Make every run reproducible from a seed that is logged on failure, run the property tests in CI with a fixed or logged seed, and investigate a failure that passes on retry instead of suppressing it.

**Why:** An unshrunk or unreproducible failure is a bug report nobody can act on.

**Verify:**
- Shrinking is enabled and not overridden
- Failure output includes the seed and the shrunk minimal input
- CI uses a fixed seed or logs the seed of every run
- No property test is excluded from CI without a documented reason
- Flaky property-test failures are tracked and investigated, not silently retried

## PBT-09: Choose a capable framework for each language

**Rule:** Choose a property-based testing framework for each language with code these rules cover. It supports custom generators, automatic shrinking, seed-based reproducibility, and the project's test runner. Record the choice in the project's technology decisions and add the framework as a project dependency.

**Why:** Without a framework that shrinks and replays, property tests produce failures nobody can reproduce.

**Verify:**
- The framework choice is recorded with the project's technology decisions
- The framework is a declared project dependency
- The framework supports custom generators, shrinking, and seeds
- Each language with code these rules cover has a framework

## PBT-10: Keep example-based tests alongside property tests

**Rule:** Pin each business-critical scenario from the requirements with an explicit example-based test, even when a property test covers it. Add the shrunk counterexample of each property-test failure as a permanent example-based regression test, and keep the two kinds of tests clearly apart by file, class, or name.

**Why:** Examples document concrete expected behavior and regressions, while properties search the input space. Each misses what the other catches.

**Verify:**
- Business-critical paths have both example-based and property-based tests
- No critical feature is covered by property tests alone
- Property tests and example-based tests are separated or labeled
- Counterexamples found by property tests are kept as example-based regression tests
