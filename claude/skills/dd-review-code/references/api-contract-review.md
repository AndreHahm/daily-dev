# API Contract Review Reference

## Review Instructions

1. Identify each public interface the change touches: anything code outside the changed module, another service, or a user depends on, such as exported functions and types, endpoints, command-line flags and output, configuration keys, events, and file or message formats. Treat an interface as public when callers outside the change use it or the project documents it; private helpers are out of scope.
2. For each one, compare the contract before and after the change: what a caller sends, what it gets back, and the observable behavior it can rely on. Search for its callers and consumers in the repository and read how they use it.
3. Find the project's versioning policy (a changelog, release notes, a declared version scheme, or deprecation conventions) to judge whether a breaking change is announced.

## What to Review

- **Breaking changes** — a removed or renamed field, endpoint, flag, or export; a changed response or return shape; a narrowed accepted input; a new required parameter; or a changed status or exit code that existing callers depend on. Additive changes are safe; subtractive and mutating ones break someone.
- **Silent semantic changes** — the shape stays the same but the meaning shifts: a count that now excludes some items, a changed default, a different sort order, a unit or time zone change, or a different error for the same input. Every observable behavior of an interface ends up depended on by somebody (Hyrum's Law), documented or not, so judge the change by what callers can observe.
- **Overloaded empty values** — a new state signaled by reusing `null`, an empty collection, zero, an empty string, or an existing enum value that already meant something else. Check whether consumers can still tell the states apart; if they cannot, the contract needs an explicit field or discriminator.
- **Type compatibility** — a return type widened (a value can now be absent) without updating consumers, an input type narrowed, or a field moved between required and optional.
- **Inconsistent contracts** — a new endpoint or command that reports errors or structures output differently from its siblings, so callers need special handling for it.
- **Unannounced breaks** — a breaking change shipped without the version bump, deprecation period, changelog entry, or migration path the project's versioning policy asks for.

## Determination Criteria

Flag an issue only when ALL of these hold:

1. The interface is public: a caller outside the change uses it, or the project documents it
2. You can point to the line where the contract changes and state what a caller observed before and observes after
3. A caller that worked before the change would now fail, get wrong data, or misread a state, and either you can name that caller or the interface is published for callers you cannot see. An **Inconsistent contracts** finding is exempt from this criterion, because a new interface has no caller that worked before
4. The project's versioning policy does not already announce and cover the change in this scope

## Priority Levels

- **P0** — Existing callers crash, lose data, or act on wrong data with no signal
- **P1** — A breaking change or a silent semantic change that known callers depend on
- **P2** — A break that only affects uncommon usage, or a breaking change shipped without the announcement the versioning policy requires
- **P3** — An inconsistency between sibling interfaces that callers can work around

## What to Ignore

- Internal refactors behind an unchanged contract
- Naming style, unless it is inconsistent within the same interface
- Performance characteristics, unless the contract documents them
- Additive changes that follow the conventions of their sibling interfaces, such as new optional fields, new endpoints, or new parameters with defaults
- Breaking changes to third-party APIs the code consumes (the API usage review covers those)

**Extra metadata:** `**Interface:** <the public interface whose contract changes>`

**Verdict label:** `API Contract: <compatible | breaking>`
