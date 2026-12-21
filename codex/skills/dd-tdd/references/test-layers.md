# Test Layers

Choose the layer for each behavior before writing its test. What may be substituted at any layer follows [mocking.md](mocking.md); this file decides only which layer a test belongs to.

## What Each Layer Proves

- **Unit** — the project's own code, given inputs, produces the right result, with its own collaborators real. It runs in milliseconds and needs no outside process. It proves nothing about how the module talks to a database, a file format, a queue, or another process.
- **Integration** — the project's code works against a real dependency it does not own: the queries return what the code expects from the real database engine, the file round-trips through the real format, the message reaches the real broker. It proves the contract between the code and that dependency.
- **End-to-end** — a user journey works through the real entry point of the assembled system (a command, a request, a page), from the first input to the last side effect. It proves the parts are connected; it is slow and says little about which part broke.

## Pick the Lowest Layer That Proves the Behavior

Write the test at the lowest layer where it fails when the behavior breaks:

- The behavior lives in the code's own logic (a calculation, a validation, a state transition): unit.
- The behavior depends on what a dependency does (query semantics, transactions and locking, constraints, serialization, encoding, a file system's ordering, a framework's middleware order): integration. A unit test with a substitute there proves only that the code agrees with the substitute.
- The behavior is the connection itself in the assembled system (the command is registered, a request reaches its handler through the running application, the job is scheduled): one end-to-end test for the journey, with the variations below it at the lower layers.

Push edge cases down. When an end-to-end test would cover a variation that a unit or integration test can reach through the same public interface, test the variation there and keep the end-to-end test for the main path.

## Real Dependencies in Integration Tests

An integration test runs against a real instance of the dependency; [mocking.md](mocking.md) says where to find one and when a substitute is allowed instead. An in-memory fake that reimplements the dependency, or a different engine standing in for the production one, is a substitute, and a test against it is a unit test whatever its name.

Each integration test owns its data: it creates what it reads and leaves nothing behind that changes another test's result, so tests pass in any order and in parallel.
