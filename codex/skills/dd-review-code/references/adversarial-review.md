# Adversarial Review Reference

## Review Instructions

1. Construct specific scenarios that make the changed code fail rather than checking it against quality criteria. Think in sequences: this happens, then that, which breaks this.
2. Size the effort to the change. On a small change with no risky surface, check its assumptions only. On a large change, or one that touches authentication, payments, data mutation, migrations, or external APIs, use every technique below and trace chains across several steps.

## What to Review

- **Assumption violation** — the changed code assumes something about another component, the runtime environment, or external data that can break: timing (an operation finishes before a timeout), ordering (setup completes before the first request), or the shape or range of data from upstream. For a deleted file, the assumption is that nothing reads it anymore; look for readers beyond static imports, such as string references, routes resolved from file names, and registrations made at import time.
- **Composition failures** — two parts that are each correct fail together: a caller and callee that read a value differently, two writers of the same state without coordination, an ordering across components that nothing enforces, or an error type thrown in one place and not caught where it lands.
- **Cascades** — one condition sets off a chain: a timeout causes retries that cause more timeouts, a partial write leads a reader to a wrong decision that a third part acts on, or the recovery path itself fails (a retry duplicates work, a rollback leaves orphaned state).
- **Abuse from normal use** — legitimate use that ends badly: the same action submitted many times, a request that lands mid-deploy or between cache invalidation and refill, two users or processes changing the same thing, or input at exactly the allowed maximum.
- **Checks that pass while production fails** — when the change is itself a guard (a CI gate, a merge check, a build or deploy step, a test harness or mock), construct the case where it goes green while the thing it guards breaks: it runs in a different context than production, mocks away the path that breaks, or asserts on a stand-in for the real output.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. You can state the trigger, each step, and the final failure, and each step traces to lines in the change or the code around it
2. The trigger is reachable in normal operation or under a plausible fault, not only by stacking several unlikely conditions
3. The failure crosses a component boundary, builds over several steps, or comes from a guard that passes falsely; a bug confined to one site belongs to the correctness review, a known vulnerability pattern to the security review, and a missing test to the coverage review

## Priority Levels

- **P0** — Data loss, data corruption, or an outage reachable in normal operation
- **P1** — A wrong result or failed operation that users or callers see under a plausible fault
- **P2** — A failure that needs uncommon but realistic conditions
- **P3** — A low-impact failure, or one that recovers on its own

## What to Ignore

- Style, naming, and structure
- Speculative chains whose steps cannot be traced to the code

Name the scenario in the imperative title (e.g., "Bound retries after a payment timeout"), and state the trigger, the steps, and the final failure in the paragraph.

**Verdict label:** `Adversarial: <resilient | breakable>`
