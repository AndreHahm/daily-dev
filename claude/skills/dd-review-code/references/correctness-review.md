# Correctness Review Reference

## What to Review

Bugs, logic errors, and correctness problems: incorrect control flow, off-by-one errors, null/undefined access, type mismatches, broken error handling, race conditions, resource leaks, and state lifecycle bugs.

Also audit removed behavior: when the change deletes a line or block, identify the invariant, guard, validation, or cleanup it enforced and confirm the change re-establishes it elsewhere or proves it is no longer needed.

When the change adds a guard that protects a resource (a file, a directory, a record, user-owned content) from one operation that deletes, moves, or overwrites it, find every other code path that deletes, moves, or overwrites the same resource and confirm each one is guarded too, ideally in a shared function they all pass through. Confirm the guard runs before any step that acts on the resource or inspects it in a way that can give a wrong answer, such as an existence check that follows a symbolic link. When the change fixes a reported case, trace that case through the code: if it reaches the resource by an unguarded path, the fix is unverified.

When the change adds an early return, a catch, or a wider fallback, name what the new path now skips or swallows (a later validation, a cleanup, an error the caller relied on) and confirm that is intended.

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
