# Verify the Selected Approach

Report an approach as selected only when evidence supports its feasibility, its decisive advantages, and the guarantees the brief requires. Verify the approach as it now stands, including any contribution folded in and anything added after the judgment, not the reputation of the candidate it came from or the agreement it gathered.

## Walk a Counterexample

Ask what concrete case would break a required guarantee or overturn the choice, then work through that case at the brief's fidelity and check the result:

- For anything with state (an algorithm, a protocol, a migration, a cache), trace the actual states and values through a consequential sequence of events, such as a failure in the middle, a retry, or two actors at once.
- For anything else, pick a concrete case that exercises the claimed behavior, such as the largest input, the oldest caller, or the configuration the brief singles out.

Write down the case, the walk-through, and its result. A statement that verification passed is not a check, and failing to find a counterexample is not proof.

## Back Each Decision-Critical Premise

A premise is decision-critical when its failure could invalidate a required guarantee, feasibility, or the decisive advantage. Apply that test to premises from the brief and from the judge as well as to your own.

For each one, name the implementation or authoritative source you read during this run that supports it. Code can show that a service is called or that a guarantee is assumed; it cannot establish that service's external contract, which needs that service's own documentation or source. A citation label, remembered documentation, a candidate's claim, or the judge's unverified assertion supplies no evidence. When support is missing, use the access you have to find it before settling for unknown.

## Settle the Outcome

- **Selected** only when the counterexample walk holds and every decision-critical premise has a source read in this run.
- **Unresolved** when decision-critical support is still missing or contradicted: name the dependency and its effect on the choice. A provisional preference may accompany it, but not as a winner.
- An experiment or a human evaluation may be left for later only when its result cannot overturn the selection at the brief's fidelity.

Disclosing a weaker guarantee does not satisfy the original brief, and a caveat does not rescue a verdict whose reasoning failed. When evidence changes a premise, correct the brief and reassess what it affects before settling.

Keep the outcome, the guarantees claimed, and the evidence status consistent: never claim every premise verified while one decision-critical dependency is not. Record the checks performed and their sources for the decision record.
