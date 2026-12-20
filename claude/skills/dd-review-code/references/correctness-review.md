# Correctness Review Reference

## What to Review

Bugs, logic errors, and correctness problems: incorrect control flow, off-by-one errors, null/undefined access, type mismatches, broken error handling, race conditions, resource leaks, and state lifecycle bugs.

Also audit removed behavior: when the change deletes a line or block, identify the invariant, guard, validation, or cleanup it enforced and confirm the change re-establishes it elsewhere or proves it is no longer needed.

When the change adds a guard that protects a resource (a file, a directory, a record, user-owned content) from one operation that deletes, moves, or overwrites it, find every other code path that deletes, moves, or overwrites the same resource and confirm each one is guarded too, ideally in a shared function they all pass through. Confirm the guard runs before any step that acts on the resource or inspects it in a way that can give a wrong answer, such as an existence check that follows a symbolic link. When the change fixes a reported case, trace that case through the code: if it reaches the resource by an unguarded path, the fix is unverified.

When the change lets code allow an action it used to refuse (landing, merging, deleting, skipping a check) because a pattern matched text such as a path, a file's content, or a commit message, flag it. A pattern may add a refusal, because the checks behind it still catch what it misses, but lifting a refusal needs a fact the code fetches or computes itself, such as a tree comparison or a field the API returns; the ways to write a harmful change outnumber any list of patterns.

When the change loosens anything that decides what a check accepts (linter or type-checker settings, a suppression or ignore entry, a guard test's expected values or exclusions, a threshold), flag it, even when the loosening is intentional, unless the change shows that the guard was wrong and narrows the exception to exactly what it got wrong. Fixing the code is the expected answer, because a loosened guard also accepts every later violation of the kind it relaxed. An exception is shown to be narrow when a reviewer other than its author planted a violation next to it and the check still failed; say whether the change or its description reports that.

When the change adds an early return, a catch, or a wider fallback, name what the new path now skips or swallows (a later validation, a cleanup, an error the caller relied on) and confirm that is intended.

At each I/O boundary the change adds or changes (network calls, database queries, file operations, subprocesses, queues), check that a slow or failed dependency cannot wedge or mislead the code: the call has a timeout, explicit or set by the client the project configures; a retry has a maximum number of attempts and backs off between them; an error is not caught and ignored, logged and dropped, or turned into a default that the caller reads as success; and every connection, handle, lock, or subscription acquired is released on the error path as well as on success. Flag a gap only when the failure it allows costs something where the code runs, such as a hung process, a wrong result acted on, or work left half-done that a rerun does not repair.

For code with a lifecycle (a UI component, a controller, a connection, a long-running worker), check that listeners, timers, observers, and pending async work started by it are cancelled or ignored once it is torn down, and that two overlapping runs of the same async action (a repeated click, a refetch while the first is in flight) cannot apply results out of order or both proceed when they should exclude each other.

When the change touches state that more than one writer updates (a status field, a claim or lease, a timestamp, a counter), find every writer, including SQL statements, triggers, and background workers, not only the code in the change. Check each one against a duplicate delivery of the same event, a late writer acting on a stale read, and a concurrent change by another writer. Flag a write whose condition checks less than the decision behind it read, such as an update decided from status and owner that filters only by id, because another writer can change the unchecked part in between. Every early return after taking a claim must finish the work or release the claim; otherwise the item stays claimed and nothing picks it up. A claim that expires on its own (a lease or visibility timeout) is exempt, though the item still waits out that timeout, so flag the return when that delay matters. Two named code paths that write the same state with nothing serializing them (a lock, a transaction, a conditional write) are a real race, not speculation.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. It meaningfully impacts the accuracy, performance, security, or maintainability of the code
2. The bug is discrete and actionable (not a general codebase issue or combination of multiple issues)
3. Fixing it does not demand rigor beyond what exists in the rest of the codebase
4. The author would likely fix the issue if aware of it
5. The bug does not rely on unstated assumptions about the codebase or author's intent
6. Speculation is insufficient — identify the parts of the code that are provably affected
7. The issue is clearly not an intentional change by the original author

## Priority Levels

- **P0** — Drop everything. Blocking release or operations. Only for universal issues that do not depend on assumptions about inputs
- **P1** — Urgent. Should be addressed in the next cycle
- **P2** — Normal. To be fixed eventually
- **P3** — Low. Nice to have

## What to Ignore

- Trivial style unless it obscures meaning or violates documented standards

**Verdict label:** `Correctness: <correct | incorrect>`
