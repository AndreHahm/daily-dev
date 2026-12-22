---
summary: Which test levels a change needs and what a test summary states
level: should
status: active
---

# Build and Test

Running the checks that apply, recording their outcomes, and naming what did not run are common rules (EVID-02, EVID-03). These rules add which kinds of test a change calls for and what the summary of a test run contains.

## TEST-01: Choose the test levels by what the change touches

**Rule:** Add or run tests at each level the change calls for:

- unit tests for logic the change adds or alters
- integration tests when it crosses a boundary between components, processes, or a data store
- contract tests when it changes an interface that another component or consumer depends on
- end-to-end tests when it changes a user-visible workflow
- performance tests when it touches a path with a stated performance target
- security tests when it touches authentication, authorization, input handling, or dependencies

Skip a level the change does not call for.

**Why:** Each level catches a different kind of failure, and testing every change at every level wastes time without catching more.

**Verify:**
- Each level the change's touch points call for has tests, or a stated reason why not
- No level was added that nothing in the change calls for

## TEST-02: Measure performance against the stated targets

**Rule:** A performance test states its load, such as duration, concurrent users, or request rate, and reports the actual response time, throughput, and error rate next to each target, with the bottleneck when a target is missed.

**Why:** A performance number without its load and its target cannot tell anyone whether the system is fast enough.

**Verify:**
- The load of each performance test is stated
- Each measured value appears next to its target
- Each missed target names the bottleneck found, or says that none was found

## TEST-03: Make the test summary complete per level

**Rule:** The summary of a test run gives the build result and, for each test level that ran, the counts of tests run, passed, failed, and skipped, plus coverage where the project measures it. Its overall verdict is a pass only when every check the change called for ran and passed.

**Why:** One overall "pass" hides which levels ran, and a reader cannot tell a full run from a partial one.

**Verify:**
- The build result is stated
- Each level that ran has its counts
- The overall verdict is not a pass while a called-for check failed or did not run

## TEST-04: Leave the environment as the tests found it

**Rule:** Integration and end-to-end tests state the setup they need and clean up what they start: services, processes, test data, and temporary files.

**Why:** Leftover services and data make the next run fail or pass for the wrong reason.

**Verify:**
- Each integration or end-to-end suite states its setup
- No service, process, or test data the tests started remains after the run
