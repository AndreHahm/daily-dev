---
summary: The adversarial review a rule set passes before it ships, with its accept thresholds
level: must
status: active
---

# Red Team Review

Severity levels used in these rules:

- **Critical:** the rule set is unusable, contradicts itself, or is unsafe, for example a required safety check is missing.
- **Major:** a problem that significantly degrades the target agent's behavior, for example domain rules that are still generic templates.
- **Minor:** an improvement that does not block release, for example examples written at uneven levels of detail.

## RED-01: Have the rule set reviewed adversarially before it ships

**Rule:** Before the rule set ships, have it reviewed by a reviewer that did not write it, preferably two independent reviewers with different angles, such as a strict critic and a reviewer who proposes concrete rewrites. When no independent reviewer is available, review the same scope manually and label the review as manual.

**Why:** The author's completeness and consistency checks confirm what the author meant to write, and an outside reader finds what the author cannot see.

**Verify:**
- The review was done by someone other than the author, or is labeled manual
- The report names the review method and the files reviewed

## RED-02: Cover the fixed review aspects

**Rule:** The review checks whether the rules are consistent and actionable by an agent, whether the domain rules are tailored rather than generic, whether the safety guards (allowlists, dry runs, approval points) are defined correctly, whether the entry file contradicts the rule files, whether the quality criteria can be measured as written, and whether the source project's procedures leaked into content meant to be domain-specific.

**Why:** An open-ended request for a review returns the reviewer's favorite topics, and the safety and contamination questions are the ones skipped most.

**Verify:**
- The report addresses each of the six aspects, with findings or a reason for none

## RED-03: Classify each finding with its location

**Rule:** Give each finding a severity of Critical, Major, or Minor, the file and line it concerns, the problem, and the correction it needs. When several reviewers report, merge their findings and remove duplicates before counting.

**Why:** The accept decision rests on the counts, so an unclassified or double-counted finding changes the outcome.

**Verify:**
- Each finding has a severity, a file and line, and a correction
- Duplicate findings from different reviewers were merged before counting

## RED-04: Apply the accept thresholds

**Rule:** Reject when there is at least one Critical finding: apply the fixes, then repeat the rule set review and this review. Otherwise accept once every Major finding is applied or answered with a reason it does not apply. When reviewers disagree, the stricter verdict holds.

**Why:** Fixed thresholds keep the decision from bending toward whoever wants to ship.

**Verify:**
- The verdict is a reject whenever a Critical finding exists
- Before an accept, every Major finding was applied or answered with a reason
- After a reject, the rule set review and the red team review ran again
- A disagreement between reviewers was settled by the stricter verdict

## RED-05: Back a review with no findings with its method

**Rule:** A review that reports no findings states which files it covered, which aspects it checked, and why it concluded each was sound. A bare "no problems found" does not count as a review.

**Why:** An empty review is indistinguishable from a review that never happened.

**Verify:**
- A report with no findings lists the files, the aspects checked, and the reason for each conclusion
