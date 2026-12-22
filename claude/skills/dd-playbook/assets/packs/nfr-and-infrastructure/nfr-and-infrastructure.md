---
summary: Quality targets, resilience, and deployment design for changes that add or reshape a running component
level: should
status: active
---

# Non-Functional Requirements and Infrastructure

These rules apply when a change adds or reshapes a component that runs on its own, serves traffic, stores data, or is deployed: a service, a public endpoint, a data store, a queue, or a scheduled job. Routine changes inside an existing component skip them.

## NFR-01: State measurable targets for the qualities the change affects

**Rule:** For each quality the change affects, state a target that can be measured: response time, throughput, expected load and growth, availability and recovery time, data protection, and maintainability. Name each quality that does not apply, with the reason.

**Why:** "Fast" and "highly available" cannot be designed for or tested, and a quality nobody considered shows up first as an incident.

**Verify:**
- Each affected quality has a target with a number and a unit, or a stated reason why it has none
- Performance, scalability, availability, reliability, and security were each considered, and each one ruled out has its reason

## NFR-02: Tie each pattern and component to a requirement

**Rule:** Add a resilience, scaling, or performance pattern, or a supporting component such as a cache, a queue, or a circuit breaker, only for a requirement that calls for it, and name that requirement beside it.

**Why:** A component no requirement asks for adds cost, failure modes, and upkeep without a reason anyone can check.

**Verify:**
- Each pattern and supporting component names the requirement it serves
- No supporting component lacks a requirement

## NFR-03: Define what happens when a remote dependency fails

**Rule:** Give every call to a remote dependency the change adds or alters a timeout, a bounded retry with backoff only where the operation is safe to repeat, and a defined behavior when the dependency stays unavailable.

**Why:** A call without a timeout or with unbounded retries turns one slow dependency into an outage of everything that calls it.

**Verify:**
- Each new or changed remote call has a timeout
- Retries are bounded, back off, and apply only to operations that are safe to repeat
- The behavior when the dependency stays unavailable is defined: an error to the caller, a fallback, or a deferred retry

**Level:** must

## NFR-04: Design components by role before choosing where they run

**Rule:** Describe each component by its role first, such as a relational store, an object store, a message queue, or a cache. Then map each one to a concrete service or product, prefer what the project already runs, and give the reason for anything new.

**Why:** A design written in one provider's service names hides the actual requirement and locks the project in before anyone decided to be locked in.

**Verify:**
- Each component is described by its role apart from the service that hosts it
- Each concrete choice that the project does not already run has a reason

## NFR-05: Cover the whole deployment, not only the code

**Rule:** The deployment design states the environments, how each component is sized and scales, the network boundaries and entry points, how each component is observed (logs, metrics, and alerts tied to its targets), and what it shares with other components or tenants and how they are isolated.

**Why:** Gaps in deployment design surface in production, where they cost the most to close.

**Verify:**
- Environments, sizing and scaling, network boundaries, and entry points are stated
- Each component has logs, metrics, and an alert on its stated targets
- Shared resources name what shares them and how they are isolated
