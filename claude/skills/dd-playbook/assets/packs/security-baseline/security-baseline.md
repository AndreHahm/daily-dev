---
summary: Baseline security controls for data stores, networks, access, code, dependencies, and operations
level: must
status: active
---

# Security Baseline

A plan's design meets these rules, and so do the code and configuration that implement and review it. A rule with nothing to apply to, such as SECURITY-01 in a project without a data store, is N/A.

## SECURITY-01: Encrypt data at rest and in transit

**Rule:** Every data store (database, object storage, file system, cache, or equivalent) encrypts data at rest with a managed key service or customer-managed keys, and enforces TLS 1.2 or later for all data moving in and out.

**Why:** Unencrypted storage or connections expose every record to whoever reaches the disk or the wire.

**Verify:**
- No storage resource is defined without an encryption configuration
- No connection string uses an unencrypted protocol
- Object storage encrypts at rest and rejects requests without TLS through its policy
- Database instances have storage encryption on and require TLS connections

## SECURITY-02: Log access on every network intermediary

**Rule:** Every network-facing intermediary that handles external traffic, such as a load balancer, an API gateway, or a CDN distribution, has access logging enabled and writes it to a persistent or centralized store.

**Why:** Without access logs at the edge, an attack or an outage leaves no trace of who called what.

**Verify:**
- No load balancer is defined without access logging
- No API gateway stage is defined without access logging
- No CDN distribution is defined without logging

## SECURITY-03: Use structured, centralized application logging

**Rule:** Every deployed component configures a logging framework that sends structured entries to a centralized log service. Each entry carries a timestamp, a correlation or request ID, a level, and a message, and never a password, token, or personal data.

**Why:** Scattered or unstructured logs cannot be correlated in an incident, and logged secrets turn the log into a leak.

**Verify:**
- Every service or function entry point has a configured logger
- Production code does not use ad-hoc print statements as its main logging
- The log configuration routes output to a centralized service
- No secrets, tokens, or personal data are logged

## SECURITY-04: Set HTTP security headers on HTML responses

**Rule:** Every endpoint that serves HTML sets these headers: `Content-Security-Policy` with a restrictive policy (at least `default-src 'self'`), `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` (or `SAMEORIGIN` when framing is required), and `Referrer-Policy: strict-origin-when-cross-origin`. Rely on the CSP, not the deprecated `X-XSS-Protection`.

**Why:** These headers close whole classes of browser attacks, such as script injection, clickjacking, and protocol downgrade, at almost no cost.

**Verify:**
- Middleware or a response interceptor sets every listed header
- The CSP uses neither `unsafe-inline` nor `unsafe-eval` without a documented reason
- The HSTS `max-age` is at least 31536000

## SECURITY-05: Validate every API input

**Rule:** Every API endpoint (REST, GraphQL, gRPC, WebSocket) validates all input before processing it: types, maximum lengths and sizes, formats checked against an allowlist or schema, and escaping or rejection of HTML and script in user strings. Database and OS calls use parameterized queries or argument lists, never string concatenation.

**Why:** Unvalidated input is the entry point for injection, cross-site scripting, and resource exhaustion.

**Verify:**
- Every API handler validates through a schema or validation library
- No raw user input is concatenated into SQL, NoSQL, or OS commands
- String inputs have explicit maximum lengths
- A request body size limit is set at the framework or gateway

## SECURITY-06: Grant least privilege in access policies

**Rule:** Every access policy, role, or permission boundary names specific actions and specific resources, with conditions where the platform supports them, and keeps read and write permissions in separate statements. Use a wildcard resource only when the API has no resource-level permissions, and document that exception.

**Why:** A broad grant turns one compromised identity into a compromise of everything it can reach.

**Verify:**
- No policy contains wildcard actions, or wildcard resources without a documented exception
- No service role holds permissions beyond the calls the service makes
- Reusable, named policies are preferred over grants attached ad hoc to one identity, where the platform supports both
- Every role restricts who may assume it to the specific service or account

## SECURITY-07: Deny network traffic by default

**Rule:** Firewall rules, network access lists, and routes open only the ports the application needs. Allow inbound traffic from anywhere (`0.0.0.0/0`) only to a public load balancer on ports 80 and 443, and outbound traffic to anywhere on all ports only with a stated reason. Private networks reach the internet only through an egress gateway, never by a direct route, and use private endpoints for cloud services where available.

**Why:** Every open port and route is attack surface, and a private network with a direct internet route is not private.

**Verify:**
- No rule allows inbound traffic from anywhere except ports 80 and 443 on a public load balancer
- Database and application rules restrict sources to specific address ranges or named groups
- Private subnets route outbound traffic through an egress (NAT) gateway, not a direct internet route
- High-traffic cloud service calls use private endpoints where available

## SECURITY-08: Enforce authorization in the application

**Rule:** Every endpoint that reads or changes a resource requires authentication unless it is explicitly marked public, checks that the caller may access the specific object it names, and checks roles for privileged operations on the server. Restrict CORS to listed origins, never `*` on authenticated endpoints, and validate tokens on the server on every request (signature, expiry, audience, issuer).

**Why:** Broken access control, such as reading another user's record by changing an ID, is the most common serious web vulnerability.

**Verify:**
- Every handler has an authorization middleware or guard
- No endpoint returns a resource by ID without checking the caller's ownership or permission
- Privileged routes check roles on the server
- CORS allows no wildcard origin on authenticated endpoints
- Tokens are validated on the server on every request, not only at login

## SECURITY-09: Harden deployments against misconfiguration

**Rule:** Deployed components have no default credentials, no unused features, sample applications, or documentation endpoints, no directory listing, and runtimes, frameworks, and OS images on current supported versions. Production error responses never expose stack traces, internal paths, framework versions, or database details. Object storage blocks public access unless an exception is documented.

**Why:** Defaults and leftovers are the first thing an attacker tries, and detailed errors map the system for them.

**Verify:**
- No default credentials appear in configuration files, environment variables, or infrastructure templates
- Production error responses are generic
- Object storage blocks public access unless a documented exception exists
- No sample or demo applications or default pages are deployed
- Framework and runtime versions are current and supported

## SECURITY-10: Secure the software supply chain

**Rule:** Pin every dependency through exact versions or a committed lock file, pull dependencies only from official or verified registries, remove unused ones, and run a dependency vulnerability scanner. Pin tool versions and base images in build pipelines and production container images, never `latest`, and generate a software bill of materials (SBOM) for production deployments.

**Why:** A compromised or drifting dependency runs with the application's full privileges.

**Verify:**
- A lock file exists and is committed
- A dependency vulnerability scan runs in CI or is documented in the build instructions
- No unused or abandoned dependencies are included
- Production container images and CI configuration use no `latest` or unpinned tags
- Dependencies come from official or verified registries
- Production deployments produce an SBOM

## SECURITY-11: Design security in from the start

**Rule:** Isolate security-critical logic (authentication, authorization, payments) in dedicated modules, layer controls so that no single one is the only defense, rate-limit public endpoints, and consider misuse cases alongside the happy path.

**Why:** Security added after the design is scattered, thin, and easy to bypass.

**Verify:**
- Security-critical logic lives in dedicated modules or services
- Public-facing APIs have rate limiting or throttling
- The design addresses at least one misuse or abuse scenario

## SECURITY-12: Manage authentication and credentials safely

**Rule:** An application with user authentication requires passwords of at least 8 characters checked against breached-password lists, stores them with an adaptive hashing algorithm, supports MFA for administrative accounts (and should offer it to all users), expires sessions on the server and invalidates them on logout, sets `Secure`, `HttpOnly`, and `SameSite` on session cookies, and protects login against brute force. Keep passwords, API keys, and secrets out of source code and infrastructure templates by using a secrets manager.

**Why:** Weak credential handling lets attackers walk in through the front door.

**Verify:**
- Password hashing uses an adaptive algorithm
- Session cookies set `Secure`, `HttpOnly`, and `SameSite`
- Login has brute-force protection (lockout, delay, or CAPTCHA)
- No credentials are hardcoded in source or configuration files
- Administrative accounts support MFA
- Sessions expire and are invalidated on logout

## SECURITY-13: Verify software and data integrity

**Rule:** Never deserialize untrusted data without validation; use safe libraries or an allowlist of types. Verify downloaded dependencies, plugins, and updates by checksum or signature, load external scripts with Subresource Integrity hashes, restrict who can change pipeline definitions and separate code authors from deployment approvers, and make changes to critical data auditable.

**Why:** Tampered artifacts, scripts, or data run with the trust of the system that accepts them.

**Verify:**
- No untrusted input is deserialized unsafely
- Scripts loaded from external CDNs carry integrity attributes
- Pipeline definitions are access-controlled and their changes are auditable
- Changes to critical data are logged with actor, timestamp, and before and after values

## SECURITY-14: Alert on security events and protect logs

**Rule:** Beyond the logging of SECURITY-02 and SECURITY-03, configure alerts for repeated authentication failures, authorization failures, privilege escalation attempts, and access from unusual locations. Store logs in append-only or tamper-evident storage that the application cannot delete or modify, keep them as long as compliance requires (at least 90 days by default), and define a dashboard or alarms for key operational and security metrics.

**Why:** Logs nobody watches catch nothing, and logs an attacker can delete prove nothing.

**Verify:**
- Alerts exist for authentication failures and authorization violations
- Log retention is set to at least 90 days, or the documented compliance period
- Application roles cannot delete or modify their own logs
- Security events (failed logins, denied access, privilege changes) raise alerts
- A dashboard or alarm configuration covers key operational and security metrics

## SECURITY-15: Handle exceptions safely and fail closed

**Rule:** Give every external call (database, HTTP, file I/O) explicit error handling, deny access or halt the operation on error, release resources on every error path, and show users only generic error messages. Install a global error handler that catches unhandled exceptions, logs them per SECURITY-03, and returns a safe response.

**Why:** An unhandled error that fails open, leaks details, or leaks resources is a vulnerability in its own right.

**Verify:**
- Every external call has explicit error handling
- A global error handler is configured at the entry point
- No error path bypasses authorization or validation
- Error paths close connections, roll back transactions, and release locks
- The code leaves no promise rejection or exception unhandled

## Appendix: OWASP Top 10 mapping

For reviewers, the rules map to the OWASP Top 10:2025 categories as published at https://top10.owasp.org/2025/ (checked 2026-12-22).

| Rule | OWASP Top 10:2025 category |
|---|---|
| SECURITY-08 | A01:2025 - Broken Access Control |
| SECURITY-09 | A02:2025 - Security Misconfiguration |
| SECURITY-10 | A03:2025 - Software Supply Chain Failures |
| SECURITY-01 | A04:2025 - Cryptographic Failures |
| SECURITY-05 | A05:2025 - Injection |
| SECURITY-11 | A06:2025 - Insecure Design |
| SECURITY-12 | A07:2025 - Authentication Failures |
| SECURITY-13 | A08:2025 - Software or Data Integrity Failures |
| SECURITY-14 | A09:2025 - Security Logging and Alerting Failures |
| SECURITY-15 | A10:2025 - Mishandling of Exceptional Conditions |
