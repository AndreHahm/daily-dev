# Property-Based Testing: Opt-In

This section adds property-based testing rules, PBT-01 to PBT-10, to planning, implementation, testing, and review.

Recommend one answer when asking, based on the project, and put it first.

**Question:** Should the property-based testing rules be enforced for this project?

1. **Yes:** enforce every PBT rule as a blocking rule. Suits projects with business logic, data transformations, serialization, or stateful components.
2. **Partial:** enforce PBT rules only for pure functions and round trips; PBT-02, PBT-03, PBT-07, PBT-08, and PBT-09 are `must` and the rest are `should`. Suits projects with little algorithmic complexity.
3. **No:** skip the PBT rules. Suits simple CRUD applications, UI-only projects, and thin integration layers.
