# Security notes (implemented so far)

Status: Phase 5. This describes what the code does today, what it does not do, and what is
still open. Nothing here has had an independent security review yet (planned for Phase 12).

## Sessions

- **Login token:** a signed token (HS256, algorithm fixed in code) with the user ID, a
  token version and an expiry (`JWT_EXPIRY_MINUTES`, default 60). It lives in an `HttpOnly`
  cookie, so page scripts cannot steal it. `SameSite=Lax`. `Secure` is required in production
  (`COOKIE_SECURE`; the app refuses to start in production without it).
- **Checked on every request against the database.** The user must exist, be active, and the
  token version must match. Changing a role, deactivating, or changing a password raises the
  version, so older logins stop working immediately instead of at expiry.
- **No refresh.** A session ends after the expiry. The frontend shows "Your session ended".
- **Signed-in check.** The CSRF cookie is set and cleared together with the login cookie, with
  the same lifetime. When it is missing, the frontend treats the visitor as signed out and
  does not call `GET /auth/me`, so public pages make no failing request. This is only a
  shortcut for the page: the server still checks the login cookie on every request.
- **Logout** clears the cookies. The token itself is not blacklisted, so a copy taken
  earlier stays valid until it expires or the user's version changes. Keep the expiry short.

## Cross-site request forgery

Defences stack:

1. `SameSite=Lax` login cookie.
2. A signed CSRF token. It is random, signed with the server secret for one user, and must
   appear both in a cookie and in the `X-CSRF-Token` header. A token from another user fails.
3. A browser request carrying an `Origin` header from a site not in `ALLOWED_ORIGINS` is
   refused, including on login.
4. CORS only allows the configured origins.

## Passwords

- Hashed with argon2id (library defaults), salted, never logged or returned.
- Accounts made by an Admin have **no password** until the person uses a one-time code, so
  Admins never know or choose anyone's password.
- Login does the same amount of work whether or not the email exists, and returns the same
  answer for an unknown email, a wrong password and a deactivated account.
- Reset codes: 60 bits of randomness, single use, 60 minute expiry, stored only as a SHA-256
  hash, rate limited. Using one ends all the user's existing logins.

## Permissions

- One matrix in `app/core/permissions.py`. Unknown roles and unlisted actions get nothing.
- Routes declare the permission they need. The check returns the scope (own, department, all)
  that data queries must apply.
- **Scoped queries.** Complaints, their files and timeline, work orders and notifications are
  read only through `app/repositories/`, which turn the scope into database conditions. A record
  outside the scope behaves exactly like one that does not exist (the caller answers "not found"),
  so existence is never revealed. Citizens see only public timeline events. Departments see a
  complaint that has, or ever had, a work order with them. This is covered by tests that compare
  every role against another citizen's and another department's records. The API routes that use
  them arrive in later phases.
- Denied requests are logged (`access_denied`, with user, role, permission and path).
- Admin protections: the last active Admin cannot be deactivated or demoted, and an Admin
  cannot remove their own Admin role.

## Audit trail

`audit_logs` records who did what, with before and after values and the request ID. A database
trigger rejects every update, delete and truncate, for every database account. Passwords,
tokens and reset codes are never written to it.

**Production note:** the application should connect with a database account that does not own
the tables, so it cannot drop the trigger. Setting that up is part of deployment (decision AD-10).

## Uploads

Files are judged by their real content, never by name or claimed type, and limited in count, size,
length and pages (see `docs/multimodal-processing.md`). They are stored under random names the
system makes up, in a folder the web server does not publish; the original name is only shown back.
Downloads go through the API, check the complaint's scope, use our stored content type with
`nosniff`, and are never cached. Photos are re-encoded, which removes hidden metadata such as GPS.
Dangerous PDFs (JavaScript, launch actions, embedded files) and Word files with macros are refused.
**Limits of this:** the PDF check looks for the markers in the raw file, so a determined attacker
could hide them in compressed data; real malware scanning is still an open decision (AD-14) and
matters because staff open files sent by the public. Text read from files is untrusted: the photo
prompt tells the model to ignore instructions inside images, and the Phase 8 agents must do the same.

## Production start-up checks

In production the application refuses to start if no scoring configuration is active, or if the
active one is flagged as sample data (BR-16). The sample seed script refuses to run in production.

## Logging

JSON lines to standard output, each with a request ID. Request bodies and query strings are
never logged. Keys such as `password`, `token`, `secret`, `authorization`, `cookie` and `code`
are masked, and secrets written into message text are masked too. Phone numbers and emails typed
into a complaint are also masked before they enter the workflow checkpoints. Error responses never contain
stack traces; the full error is logged on the server.

## Brute force

Login, registration and reset are rate limited per address and, for login, per account (see
`docs/api.md`). Counters are keyed by a hash of the email, so the table holds no addresses.

## Known limitations and open decisions

- **Registration reveals whether an email is registered** (`email_taken`). This is a usability
  choice. Rate limiting reduces harvesting. An email confirmation step would remove it, but needs
  an approved delivery channel (PC-13).
- **No email verification or password recovery by email.** Recovery is Admin-issued codes only.
- **The password rules are minimal** (length only). Final rules are not decided.
- **Behind a proxy, every request looks like it comes from the proxy's address**, which would
  make the per-address limit shared. Trusted forwarding must be configured at deployment (AD-10).
- **Expired rate limit rows are not cleaned up yet.** They are tiny; a scheduled job is planned.
- **No account lockout other than rate limiting**, by design.
- **Tests use a throwaway database; nothing here was tested over HTTPS.** `Secure` cookie
  behaviour is covered by a unit-level test only.
- **Not yet reviewed:** file upload safety (Phase 5), prompt injection (Phase 8).

## Agent guardrails

| Guardrail | What it does |
|---|---|
| Output schemas | All five agents answer in a Pydantic schema: unexpected fields are rejected, text is at most 4,000 characters and lists at most 25 items |
| Domain checks | Category, department, duplicate and citation IDs must be ones the system supplied; coordinates in output are rejected |
| Retries and fallback | At most 2 retries, then human review |
| Prompt injection | Complaint text, files and policy passages are fenced as untrusted data; the model cannot call tools |
| Privacy | Email addresses, phone, Aadhaar, PAN and Indian vehicle numbers are masked before text reaches the agents' model. Names, faces, addresses and the original files sent to Sarvam are **not** masked |
| Deterministic decisions | Python computes the priority score and level; departments come from the database and must be active |
| Uploads | Type judged by content, with size, count, duration and page limits; active content and macros refused |
| Abuse limits | 10 complaints per citizen per 15 minutes (`COMPLAINT_RATE_LIMIT_PER_USER`); sign-in and registration are also limited |
| Human control | Low confidence, hazards, gaps and every work order (pilot) go to a person |
| Policy sources | Only active, indexed versions are searched and cited; a citation must be a passage that was retrieved; a policy withdrawn before approval is left off the work order |
| Tool permissions | A test fails if agent code imports status, work order, account or file services, runs code or programs, or gives the model tools. This checks the source code; it is not a runtime sandbox |
| Output | Coordinates and web links are refused |

Not in place: malware scanning of uploads, and any check that the wording of a generated work order is factually supported.

## Emergencies, privacy, retention and ChromaDB (2026-12-17)

- **Urgent hazards:** words describing danger to life (live or fallen wires, sparking, gas leak, fire, open manhole, collapse, drowning) in the description or in the Complaint Agent's English summary mark the review `urgent_hazard`, put it first in the queue and alert all staff and Admins in the application. This happens when the worker opens the review, not at submission. The word list is a sample (`PC-07` is still open). No emergency number is shown to citizens, by the owner's choice.
- **Consent:** the report form shows a privacy notice; the API refuses a complaint without `privacy_consent`, and the audit trail records the notice version. The notice wording is not legally reviewed (`PC-16`).
- **Retention:** `uv run python scripts/apply_retention.py` lists citizen files of finished complaints older than `FILE_RETENTION_DAYS` (180); `--apply` deletes them and the text read from them, including in the agents' activity record. It does not run by itself. Descriptions, completion photos and workflow checkpoints are kept.
- **ChromaDB:** the application only accepts a server on this machine (`CHROMA_HOST`). Also start the server with `--host 127.0.0.1`; the application cannot check that.
- **Malware scanning:** not implemented, by the owner's choice.

## Hallucination controls

| Technique | What enforces it |
|---|---|
| Structured output validation | Strict Pydantic schema for all five agents; rejected answers are retried with the error, then go to staff |
| Evidence grounding | Categories, departments, duplicates and citations must be ones the system supplied; coordinates and web links are refused; measurements and time limits must appear in the complaint or a cited passage (complaint, department and resolution agents) |
| Confidence thresholds | Below 0.7 goes to staff. The value is reported by the model itself and is not calibrated |
| Poor evidence | Blurred, dark or unrelated photos, unclear recordings and unreadable documents go to staff |
| Human review | Every work order is approved by staff during the pilot |

The figure check covers numbers with common units. It does not check other claims, such as a stated cause or material, so staff review is still required.
