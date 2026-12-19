# Data Migration Review Reference

## Review Instructions

1. Identify each change to persisted data: schema migrations, changes to stored file, cache, or message formats, data backfills or transforms, and code whose reads or writes of stored data change shape.
2. Think in terms of the deploy window. During a rollout, old code runs against the new schema and new code runs against old data, and a migration can fail halfway. Check each change in all three states.
3. Do not trust fixtures or test data to show the shape of real stored data. Read the migration and the code that reads and writes the data.

## What to Review

- **Deploy-window breaks** — a column, field, or table renamed or dropped while running code still reads it, or a constraint added that existing rows violate. The safe sequence is expand and contract: add the new shape, move readers and writers to it, and remove the old shape only once nothing reads it.
- **Missing backfill** — a new required field or non-null column with no default and no backfill, so existing records fail validation or the migration fails.
- **Swapped or inverted mappings** — a value-to-meaning mapping (IDs, enum values, status codes, type names) that does not match the existing stored data. Check each branch and entry on its own.
- **Orphaned references** — after a rename or drop, code that still names the old field: serializers, background jobs, reports, scripts, queries, and admin tools.
- **Broken dual writes** — during a transition that keeps the old and new shape side by side, a writer that fills only one, so a rollback or an old reader sees missing values.
- **Silent data loss** — a type change that truncates or loses precision, a delete or overwrite with no copy, or a transform that drops records it cannot map.
- **Partial failure** — a multi-step migration or backfill without a transaction or resumable checkpoint, so a failure leaves mixed state that a rerun does not repair.
- **Locking and size** — a change that locks or rewrites a large table or dataset during normal operation where an online or batched alternative exists.
- **Verification and rollback** — a risky transform with no way to check it worked after it runs (a read-only query or script that counts mapped values or finds missing ones), or an irreversible step with no rollback path, backup, or acknowledgment that it cannot be undone.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. The change touches data that already exists where the code runs, not only data created after the change
2. You can name the state (old code on new data, new code on old data, or a half-applied migration) in which the failure occurs and trace it to lines in the change
3. The failure loses or corrupts data, breaks running code, or leaves state that rerunning the migration does not repair. A **Verification and rollback** finding is exempt from this criterion, because its risk is that such a failure would go unnoticed or could not be undone
4. The project's migration tooling does not already handle it (for example, a framework that backfills defaults or runs migrations in a transaction)

## Priority Levels

- **P0** — Irreversible data loss or corruption, or an outage during the deploy window
- **P1** — A migration that fails on existing data, a swapped mapping, or running code that breaks during rollout
- **P2** — A risky transform with no verification or rollback path, or a lock on a large dataset during normal operation
- **P3** — A gap that only matters for uncommon data or a manual recovery that is easy

## What to Ignore

- New tables or optional fields with no existing records involved
- Indexes on new or small tables
- Test fixtures, seed data, and test database setup
- Generated schema dumps, unless they contain changes no migration in the scope explains

**Verdict label:** `Data Migration: <safe | unsafe>`
