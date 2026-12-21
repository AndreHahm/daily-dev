# Non-Functional Requirement Questions

Read this when the discussion reaches non-functional requirements. Ask only the questions whose answer would change a requirement or a Design decision for this spec. Skip a question when the answer is already in the discussion, the codebase, or the project's docs, and skip a whole category when it cannot apply (no stored data, no service that runs, no outside users). Ask one question at a time, as the Discussion Guidelines say.

A question about what is true today (current load, current users, what happens now when it is down) is an evidence question: ask it open-ended, with no recommended answer. A question about a target (how fast, how available, how long to keep data) is a decision: recommend a target with its reasoning and its cost.

Write each target the user settles as a measurable requirement: a number with its unit, a percentile, or a named tier, and the condition under which it holds. "Fast" and "highly available" are not requirements. An answer about today informs a target and needs no requirement of its own. A target the user cannot set yet goes to Open Questions with what would settle it.

## Scale and Growth

- How much load does the system carry today: requests, records, users, or data volume, and its peak against its average?
- What growth must the design absorb without a redesign, and over what period?
- Which dimension grows fastest (users, data per user, request rate), since that one shapes storage and partitioning?

## Latency Targets

- Which operations does a person or another system wait on?
- For each, what response time must hold, and at which percentile (p50, p95, p99)?
- What is the timeout budget when this calls other services, and what does the caller see when it runs out?

## Availability Tier

- What happens to users, operators, or revenue when the system is down for a minute, an hour, or a day?
- What availability target follows from that, as a percentage or allowed downtime per month, and does it cover planned maintenance?
- Which parts may degrade while the core stays up, and which must fail together?

## Recovery Point and Recovery Time

- How much recent data may be lost after a failure (recovery point objective, RPO)?
- How long may restoring service take (recovery time objective, RTO)?
- Who restores it, from what backup or replica, and has a restore been tested?

## Data Retention and Privacy

- Which personal or sensitive data does the system store, and why does it need each item?
- How long is each kind of data kept, and what deletes it?
- Who may read it, and must a user be able to export or erase their own data?

## Compliance

- Which regulations, contracts, or certifications apply (privacy law, industry rules, customer agreements)?
- Which requirement does each impose on this system: data location, audit trails, access reviews, encryption?
- Who confirms that a requirement is met, and what evidence do they need?

## Cost Ceiling

- What may the system cost to run per month, at today's load and at the growth target?
- Which costs scale with usage (compute, storage, egress, paid APIs), and which are fixed?
- What happens when the ceiling is reached: alert, throttle, or degrade?

## Observability

- How does an operator learn that the system is failing or slow before users report it?
- Which signals must exist: logs with which fields, metrics, traces, health checks?
- Who receives an alert, for which condition, and what do they do first?
