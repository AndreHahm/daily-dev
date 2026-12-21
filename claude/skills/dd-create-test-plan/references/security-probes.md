# Security Probes

Add a probe to Level 3 only when its condition holds for the change in scope: the change adds or modifies the code the condition names, or a journey from Step 2 passes through it. Each probe is a scenario in the plan's usual format, written for the actual endpoint, command, or page. Category names come from the OWASP API Security Top 10, apart from Injection, which comes from the OWASP Top 10, and Path Traversal, the name of CWE-22; the CWE IDs name the weakness each probe looks for.

Where a probe's expected outcome says "rejected without leaking data", make it concrete: the request is refused, the response and the page carry no data the caller may not see (no other user's fields, no stack trace, query, file path, or internal identifier), no state changes, and no side effect fires (no email, no job, no write). Keep that last part as the scenario's aftermath, checking that nothing fired, rather than dropping the aftermath. Other probes state their own expected outcome. Name no fixed status code; when the project's own contract names one, the scenario may cite it as the project's choice. Where the response differs between "does not exist" and "not yours", say whether the project treats that difference as acceptable.

Run every probe only against the local or stand-in system the plan's Approach names, never against a hosted or shared one, and keep each input non-destructive: a payload shaped like an injection must not delete or overwrite anything if it gets through, and a probe that edits or deletes acts only on test data the plan seeds and names.

## Expired or Tampered Tokens

**Broken Authentication** (CWE-613, CWE-347). Applies when the change issues, reads, or checks a session, token, signed link, or API key.

- Send a request with an expired token, one with a changed payload and the original signature, and one signed with a different key.
- Expected: each is rejected without leaking data, and the user's valid session keeps working.

## Missing Authentication

**Broken Authentication** (CWE-306). Applies when the change adds or modifies an endpoint, command, or page that requires a signed-in user or a key.

- Call it with no credentials at all, and with credentials from a signed-out session.
- Expected: rejected without leaking data; a page redirects to sign-in and returns to the requested place afterwards.

## Other Users' Object IDs

**Broken Object Level Authorization** (CWE-639). Applies when the change reads, updates, or deletes a record selected by an ID, slug, or path the client sends.

- Sign in as one test user and request, edit, and delete a seeded record that belongs to a second test user, by putting its ID in the path, query, or body. Name both users in the scenario.
- Expected: rejected without leaking data, and the second user's record is unchanged when they check it afterwards.

## Injection-Shaped Input

**Injection** (CWE-89, CWE-78, CWE-1336, CWE-79) and **Path Traversal** (CWE-22). Applies when input from the user reaches a query, a shell command, a file path, a template, or HTML the change builds.

- Send input carrying the syntax of the target: quote and comment characters for a query, shell metacharacters for a command, the engine's expression delimiters for a template, `../` segments for a path, and markup or script tags for HTML.
- Expected: the input is treated as plain data (stored and shown literally, or rejected as invalid), and no error exposes the query, command, template, or path.

## Rate Limits and Brute Force

**Broken Authentication** (CWE-307) for guessing, **Unrestricted Resource Consumption** (CWE-770) for costly actions. Applies when the change handles sign-in, password or code checks, invitations, or another action that is costly or that someone could guess at.

- Repeat the action past the project's stated limit in a short burst, with a bounded number of attempts that the scenario names, then try once more with valid input.
- Expected: once the limit is passed, further attempts are refused or slowed without revealing which part of the guess was right, and other users stay unaffected. When the project states no limit, the expected outcome is still that repeated failures are refused or slowed within the burst; a run in which every attempt goes through fails the scenario and names the missing limit.

## Oversized Payloads

**Unrestricted Resource Consumption** (CWE-400). Applies when the change accepts uploads, request bodies, lists, or nested structures from the client.

- Send a body or file just over the stated limit, a list with more items than the interface allows, and a structure nested deeper than it allows. When the project states no limit, use a size the plan names that this machine handles comfortably, so the probe cannot exhaust it.
- Expected, with a stated limit: rejected without leaking data and without the process exhausting memory or stalling, and the next ordinary request succeeds. Without one: the process neither exhausts memory nor stalls, the next ordinary request succeeds, and the scenario records that the payload was accepted with no limit in place.
