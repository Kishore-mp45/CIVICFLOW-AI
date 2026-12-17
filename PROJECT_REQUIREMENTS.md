# CivicFlow AI: Project Requirements

| | |
|---|---|
| **Version** | 0.3 (draft for review) |
| **Date** | 2026-12-16 |
| **Implementation status** | Not started. Everything here describes planned behavior. |
| **Related document** | `CLAUDE.md` (approved architecture, stack and engineering standards) |

## How to read this document

- **IDs** are stable references for design, tests and tasks: `FR` functional, `AI` AI, `NFR` non-functional, `BR` business rule, `EC` edge case, `AC` acceptance criterion.
- **MVP / Future** shows when a requirement is in scope. Future items must not be built during the MVP without approval.
- **[Proposed]** marks a value or rule suggested by this document. It is a starting point that stakeholders must approve.
- **[PC-nn]** marks something only the municipality or project owner can decide. All such items are listed in [Appendix A](#appendix-a-pending-confirmation). Until one is confirmed, the related value must be configurable and must not be presented to users as municipal policy.

---

## 1. Project Overview and Problem Statement

### 1.1 Overview

CivicFlow AI turns citizen complaints about municipal issues into actionable, trackable work orders. Citizens describe a problem using text, photos, audio or documents, and mark where it is. Five specialized AI agents interpret the complaint, verify it, assess its priority, identify the responsible department and draft a work order. People stay in control: uncertain cases go to municipal staff, and every decision is recorded.

### 1.2 Problem statement

| Problem | Effect | How CivicFlow AI responds |
|---|---|---|
| Complaints arrive in inconsistent formats, often incomplete | Staff spend time interpreting and chasing details | Structured extraction from text, image, audio, PDF and DOCX, plus requests for missing information |
| The same issue is reported many times | Duplicated effort and inflated backlogs | Duplicate detection by location, category and description |
| Priority is judged inconsistently | Serious issues can wait behind minor ones | Deterministic, explainable scoring |
| Complaints reach the wrong department | Delays and repeated handovers | Routing validated against municipal records and cited policy |
| Citizens cannot see progress | Repeat enquiries and low trust | Status timeline from submission to closure |
| Managers lack a consolidated view | Hard to find hotspots and bottlenecks | Monitoring dashboard with map and trends |

These problems come from the project brief. No baseline figures have been supplied, so improvement targets are pending **[PC-17]**.

### 1.3 Out of scope

- Emergency dispatch. CivicFlow AI does not replace emergency services.
- Payments, procurement, contractor billing and inventory.
- Field crew scheduling and route optimization.
- Services unrelated to reported municipal issues, such as permits or certificates.

---

## 2. Project Objectives and Goals

| ID | Objective | Measure | Target |
|---|---|---|---|
| OBJ-1 | Make complaints easy to submit | Share of started submissions that are completed | Set after pilot baseline [PC-17] |
| OBJ-2 | Convert complaints into structured records | Category accuracy on a labelled test set | [PC-20] |
| OBJ-3 | Route complaints correctly | Share of work orders not returned as "wrong department" | [PC-20] |
| OBJ-4 | Prioritize consistently | Identical inputs and configuration give an identical score | 100% |
| OBJ-5 | Keep AI output grounded | Work orders with a non-existent department, uncited policy or LLM-generated coordinates | 0 |
| OBJ-6 | Provide end-to-end traceability | Status changes and overrides that have an audit record | 100% |
| OBJ-7 | Reduce manual triage | Median time from submission to assignment | Set after pilot baseline [PC-17] |

---

## 3. Target Users and User Roles

| Role | Who they are | Main needs |
|---|---|---|
| **Citizen** | Member of the public reporting an issue | Submit quickly, track progress, respond to questions, give feedback |
| **Municipal Staff** | Central triage team | Review uncertain cases, correct AI output, confirm duplicates, reassign |
| **Department Officer** | Officer in the department that does the work | See the department's work orders, update progress, record resolution |
| **Admin** | System administrator | Manage users, reference data, configuration and policy documents; view the audit trail |

**Role rules**

- Each user has exactly one role. [Proposed]
- Each Department Officer belongs to exactly one department. [Proposed]
- Citizens register themselves. Only an Admin creates the other three account types.
- Field workers do not have accounts in the MVP. Department Officers record progress for them.

---

## 4. Functional Requirements

### 4.1 Accounts and access

| ID | Requirement | Scope |
|---|---|---|
| FR-01 | Citizens can register and log in. An account is required to submit a complaint. [Proposed, PC-12] | MVP |
| FR-02 | Login issues a time-limited JWT. Protected endpoints reject missing, invalid and expired tokens. | MVP |
| FR-03 | Admins can create, edit, deactivate and assign roles to staff accounts. A deactivated user loses access immediately, even with an unexpired token. | MVP |
| FR-04 | Users can recover a forgotten password. The method depends on an approved delivery channel. [PC-12, PC-13] | MVP |

### 4.2 Complaint submission

| ID | Requirement | Scope |
|---|---|---|
| FR-05 | A complaint requires a location and at least one of: text description, image, audio or document. | MVP |
| FR-06 | Location can be set by map pin, device location (with permission) or address search. The citizen confirms the final pin on the map. | MVP |
| FR-07 | The citizen may suggest a category. The suggestion is an input to the AI, not the final category. | MVP |
| FR-08 | On success, the system saves the complaint, returns a unique reference number and starts processing in the background. The citizen does not wait for AI processing. | MVP |
| FR-09 | Invalid submissions return field-level errors, and the form keeps the data already entered. | MVP |
| FR-10 | Repeating the same submission request, for example through a double click or network retry, creates only one complaint. | MVP |
| FR-11 | Anonymous complaint submission. [PC-12] | Future |

### 4.3 Multimodal uploads

| ID | Requirement | Scope |
|---|---|---|
| FR-12 | Accept the file types below. All limits are configurable. | MVP |
| FR-13 | Validate each file by actual content type, extension and size before storing it. Reject invalid files with a clear reason. | MVP |
| FR-14 | Store files in separate file storage under system-generated names. PostgreSQL holds only metadata and references. | MVP |
| FR-15 | Keep the original file unchanged. Store extracted text, transcripts and image findings separately and link them to the source file. | MVP |
| FR-16 | Serve files only through authorized API access, never through public links. | MVP |
| FR-17 | Video upload and processing. | Future |

| Input | Formats [Proposed] | Limit [Proposed, PC-14] | Processing |
|---|---|---|---|
| Image | JPEG, PNG, WebP | 5 files, 10 MB each | Local preparation (resize, remove location metadata), then an image-capable model on the Sarvam API |
| Audio | MP3, WAV, M4A | 1 file, 25 MB, 5 minutes | Sarvam Speech to Text |
| Document | PDF, DOCX (no macro-enabled files) | 2 files, 20 MB each | Sarvam Document AI Parse, including OCR for scanned pages. Requests are limited to 20 pages, so longer files are split |
| Text | Plain text | 5,000 characters | Normalization |

### 4.4 Classification

| ID | Requirement | Scope |
|---|---|---|
| FR-18 | Assign one primary category from a configured list. Initial values: pothole, garbage, drainage, streetlight, water leakage, other. The final list is pending. [PC-01] | MVP |
| FR-19 | Produce a short neutral summary, key details and a confidence value. | MVP |
| FR-20 | Send complaints classified as "other", or containing several unrelated issues, to staff review. | MVP |
| FR-21 | Staff can correct the category. The original AI value and the correction are both kept. | MVP |
| FR-22 | Automatically split a multi-issue complaint into separate complaints. | Future |

### 4.5 Verification

| ID | Requirement | Scope |
|---|---|---|
| FR-23 | Check that the details needed to act on the complaint are present. If not, ask the citizen a specific question. | MVP |
| FR-24 | Compare the description with the uploaded evidence and flag contradictions. | MVP |
| FR-25 | Check that the location is valid and inside the municipal boundary using PostGIS. [PC-03] | MVP |
| FR-26 | Find possible duplicates among open complaints using distance, category and time window, then compare descriptions. [PC-09] | MVP |
| FR-27 | Staff confirm or dismiss possible duplicates. A confirmed duplicate is linked to its primary complaint, and its reporter can follow the primary's status without seeing the other citizen's details. | MVP |
| FR-28 | The system never rejects a complaint automatically. Only staff can reject, and a reason is required. | MVP |

### 4.6 Prioritization

| ID | Requirement | Scope |
|---|---|---|
| FR-29 | Calculate a priority score and level as described in [Section 9](#9-business-rules-and-priority-scoring). | MVP |
| FR-30 | Show staff and officers each factor's contribution to the score. | MVP |
| FR-31 | Staff can override the priority level with a mandatory reason. The calculated score is kept. | MVP |

### 4.7 Department routing

| ID | Requirement | Scope |
|---|---|---|
| FR-32 | Assign each complaint to one department that exists and is active in the database. [PC-02] | MVP |
| FR-33 | Show the routing reason, with citations when policy documents were used. | MVP |
| FR-34 | Staff can change the department with a mandatory reason. | MVP |
| FR-35 | A Department Officer can return a work order that does not belong to their department, with a reason. It goes back to staff review. | MVP |
| FR-36 | One complaint handled by several departments at once. | Future |

### 4.8 Work orders

| ID | Requirement | Scope |
|---|---|---|
| FR-37 | Generate a work order containing: reference number, linked complaint, category, summary, recommended actions, location, evidence links, priority, department, policy citations (if any) and creation time. | MVP |
| FR-38 | A complaint has at most one active work order at a time. | MVP |
| FR-39 | Officers can view, filter and sort their department's work orders, start work, add notes and mark work complete. | MVP |
| FR-40 | Completing a work order requires a resolution note. A completion photo is optional. [Proposed] | MVP |
| FR-41 | Show a target completion date only when confirmed SLA rules exist. Until then, the field stays empty. [PC-06] | MVP |
| FR-42 | Assign work orders to individual field workers. | Future |

### 4.9 Tracking and notifications

| ID | Requirement | Scope |
|---|---|---|
| FR-43 | Citizens can list their complaints and see each one's status, timeline, assigned department and public notes. | MVP |
| FR-44 | Citizens can answer information requests and add files while the complaint is in "Needs Information". | MVP |
| FR-45 | Citizens can withdraw a complaint before a work order is assigned. | MVP |
| FR-46 | Show in-app notifications for status changes and information requests. [Proposed] | MVP |
| FR-47 | Send email, SMS or push notifications. [PC-13] | Future |

### 4.10 Feedback

| ID | Requirement | Scope |
|---|---|---|
| FR-48 | After resolution, the citizen can confirm the fix and submit one rating (1 to 5) with an optional comment. | MVP |
| FR-49 | The citizen can ask to reopen a resolved complaint with a reason. Staff decide the outcome. Time and count limits are pending. [PC-10] | MVP |

### 4.11 Monitoring dashboard and analytics

| ID | Requirement | Scope |
|---|---|---|
| FR-50 | Show complaint counts by status, category, department and priority level. | MVP |
| FR-51 | Show a map of complaints with status, category and priority filters. | MVP |
| FR-52 | Show complaint volume over time, open backlog, median time to assignment and median time to resolution. | MVP |
| FR-53 | Show AI oversight measures: review rate, override rate by agent and returned work orders. | MVP |
| FR-54 | Apply a date range filter to every dashboard view. Officers see only their own department's data. | MVP |
| FR-55 | SLA compliance reporting. Depends on confirmed SLA rules. [PC-06] | Future |
| FR-56 | Data export, and predictive or hotspot analysis. | Future |

### 4.12 Administration

| ID | Requirement | Scope |
|---|---|---|
| FR-57 | Admins can manage categories, departments and category-to-department mappings. Items in use are deactivated, not deleted. | MVP |
| FR-58 | Admins can upload, version and deactivate policy documents, and see their indexing status. | MVP |
| FR-59 | Admins can change scoring weights, thresholds and limits. Each change is validated, audited and applied only to later calculations. | MVP |
| FR-60 | Admins can search the audit trail by complaint, user, action and date. Nobody can edit or delete entries through the application. | MVP |

---

## 5. AI Requirements

### 5.1 Processing flow

```
Upload → Multimodal processing → Complaint → Verification → Prioritization
       → Department → Resolution → Work order
```

Agents run in this order. Conditional routing can pause the flow for citizen input or staff review. RAG, GIS, HITL and file storage are shared services, not agents.

### 5.2 Agent requirements

| | Input | Structured output | Tools and services | Must not |
|---|---|---|---|---|
| **AI-01 Complaint** | Normalized text, transcripts, image findings, suggested category | Category, summary, key details, location clues, confidence | Category list | Invent details the citizen did not supply |
| **AI-02 Verification** | Complaint output, evidence findings, confirmed location | Missing details, contradictions, location result, possible duplicates, confidence | GIS, duplicate search | Reject or close a complaint |
| **AI-03 Prioritization** | Verified complaint | Rating and justification for each assessed factor, then the score calculated by Python | GIS, scoring function | Set or alter the final score through the LLM |
| **AI-04 Department** | Verified complaint, category, jurisdiction | Department ID, reason, citations, confidence | Department lookup, RAG, GIS | Return a department that is not in the database |
| **AI-05 Resolution** | All earlier outputs | Work order draft: title, summary, recommended actions, citations | RAG, work order service | Cite a policy that was not retrieved, or promise a completion date |

All five are MVP. Each agent has its own prompt, tools, Pydantic output schema and tests.

### 5.3 Orchestration and shared state

| ID | Requirement | Scope |
|---|---|---|
| AI-06 | Run the agents sequentially in one LangGraph graph with a shared typed state. | MVP |
| AI-07 | State contains: complaint ID, processed inputs, confirmed location, one output section per agent, review decisions, error and retry counters, and the current step. Each agent writes only its own section. | MVP |
| AI-08 | State stores file IDs and references, never file contents. | MVP |
| AI-09 | Save checkpoints in PostgreSQL. After a restart, processing continues from the last checkpoint. | MVP |
| AI-10 | Validate each agent output against its schema. Retry invalid output or temporary failures up to 2 times [Proposed], then send the complaint to staff review. | MVP |
| AI-11 | Resuming or retrying never creates a second work order, notification or status change. | MVP |
| AI-12 | Record the agent, model, prompt version, duration, outcome and token usage of each run. | MVP |
| AI-13 | Parallel agent execution. | Future |

### 5.4 RAG hybrid retrieval

| ID | Requirement | Scope |
|---|---|---|
| AI-14 | Index only municipal documents approved and uploaded by an Admin. [PC-04] | MVP |
| AI-15 | Search with both BM25 and BGE-M3 vectors (ChromaDB), then combine the rankings using RRF. Initial settings: 20 results per retriever, RRF constant 60, top 5 returned. [Proposed] | MVP |
| AI-16 | Each chunk carries its document title, version and section or page. Each citation shown to users links to that source. | MVP |
| AI-17 | Inactive or replaced document versions do not appear in new results. Both indexes always cover the same active documents. | MVP |
| AI-18 | If nothing relevant is found, state "no supporting policy found". Never fill the gap from model knowledge. | MVP |
| AI-19 | Compare hybrid retrieval with BM25 alone and vector alone on a labelled question set, and report Recall@5 for each. [PC-20] | MVP |

### 5.5 GIS

| ID | Requirement | Scope |
|---|---|---|
| AI-20 | Store locations in PostGIS (SRID 4326) and exchange map data as GeoJSON. | MVP |
| AI-21 | Geocode addresses and reverse-geocode pins. Record whether the location came from a pin, the device or geocoding. | MVP |
| AI-22 | Find the jurisdiction, nearby complaints and distances with PostGIS queries. | MVP |
| AI-23 | Reject coordinates produced by an LLM. An LLM may extract address text, which must be geocoded and then confirmed by a person. | MVP |

### 5.6 Human in the loop (HITL)

| ID | Requirement | Scope |
|---|---|---|
| AI-24 | Pause the graph and create a review task when any trigger below applies. | MVP |
| AI-25 | The review screen shows the complaint, evidence, AI output, confidence, citations and the reason for review. | MVP |
| AI-26 | Staff can approve, edit, reject or request information from the citizen. Edits pass the same validation as agent output. | MVP |
| AI-27 | After approval or editing, the graph resumes from the saved checkpoint using the staff decision. | MVP |
| AI-28 | Only one decision is accepted for each review task. | MVP |

**Review triggers.** Thresholds are pending. [PC-08]

1. An agent's confidence is below its threshold.
2. The category is "other", or several unrelated issues are found.
3. The evidence contradicts the description.
4. A possible duplicate is found.
5. The location is outside the boundary, or its jurisdiction is unclear.
6. No valid department matches, or several match equally.
7. A required scoring factor is missing.
8. The complaint may involve an immediate safety hazard. [PC-07]
9. An agent still fails after its retries.

LLM confidence values are not reliable probabilities. Thresholds must be set from test data, and triggers 2 to 9 must work regardless of the stated confidence.

**Recommendation for the pilot:** send every work order to staff for approval until measured quality justifies relaxing the thresholds. [Proposed, PC-08]

### 5.7 AI safety and quality

| ID | Requirement | Scope |
|---|---|---|
| AI-29 | Treat complaint text, transcripts, images and documents as data. Instructions found inside them must not change agent behavior, routing, priority or tool access. | MVP |
| AI-30 | Do not send the citizen's name, contact details or account data to LLM providers. Data-sharing approval is pending. [PC-16] | MVP |
| AI-31 | Keep a labelled evaluation set covering every category and input type. Re-run it whenever a prompt or model changes. [PC-20] | MVP |

---

## 6. Non-Functional Requirements

All numeric targets are **[Proposed]** and need confirmation against the expected load **[PC-17]**.

| ID | Area | Requirement | Verification |
|---|---|---|---|
| NFR-01 | Security | All traffic outside local development uses HTTPS. | Deployment check |
| NFR-02 | Security | Passwords are stored using a modern salted password hash, never in plain text or logs. | Code review, test |
| NFR-03 | Security | Every protected endpoint enforces role and record-level access on the server. | Automated tests for allowed and denied access |
| NFR-04 | Security | Login, registration, submission and upload endpoints are rate limited. | Automated test |
| NFR-05 | Security | Secrets come only from environment variables and are listed in `.env.example` with placeholders. | Secret scan |
| NFR-06 | Privacy | Logs contain no passwords, tokens or unnecessary personal data. Retention and deletion rules are pending. [PC-16] | Log review |
| NFR-07 | Performance | Non-AI read requests: p95 under 500 ms with 100 concurrent users. | Load test |
| NFR-08 | Performance | Submission is acknowledged in under 2 seconds at p95, excluding file transfer. | Load test |
| NFR-09 | Performance | AI processing completes in under 2 minutes at p95, excluding time waiting for people. | Run metrics |
| NFR-10 | Performance | Dashboard views load in under 3 seconds with 100,000 complaints. | Load test with sample data |
| NFR-11 | Scalability | The API keeps no session state in memory, so more instances can be added without code changes. | Test with two instances |
| NFR-12 | Scalability | AI processing runs separately from API requests, so a backlog does not slow the API. | Load test |
| NFR-13 | Reliability | An accepted complaint is never lost when AI, geocoding or another external service fails. | Failure tests |
| NFR-14 | Reliability | Interrupted processing resumes after a restart without duplicate effects. | Restart test |
| NFR-15 | Reliability | Every external call has a timeout and a limited number of retries. | Code review, failure test |
| NFR-16 | Reliability | Pilot availability is 99% per month. The database and file storage are backed up daily, and a restore has been tested. | Monitoring, restore test |
| NFR-17 | Usability | The citizen interface works on screens from 360 px wide. | Device test |
| NFR-18 | Usability | The interface meets WCAG 2.1 AA. Map-based input has an address alternative. | Accessibility audit |
| NFR-19 | Usability | Status names and errors use plain language. Supported languages are pending. [PC-15] | User review |
| NFR-20 | Maintainability | API, business logic, agents, services and data access are separate modules. | Code review |
| NFR-21 | Maintainability | Business rules, scoring, routing and permissions have at least 80% automated test coverage. | Coverage report |
| NFR-22 | Observability | Logs are structured and carry a request or complaint ID. A health endpoint reports service status. | Test |

---

## 7. Role-Based Access Control and Permissions

The four roles are defined. The detailed matrix is **[Proposed, PC-19]**.

**Key:** Yes = all records; Own = the user's own records; Dept = the officer's department; No = denied.

| Action | Citizen | Municipal Staff | Department Officer | Admin |
|---|---|---|---|---|
| Submit a complaint | Yes | No | No | No |
| View complaints and their files | Own | Yes | Dept | Yes |
| Answer information requests | Own | No | No | No |
| Withdraw a complaint | Own | No | No | No |
| Give feedback or request reopening | Own | No | No | No |
| View AI output, confidence and score details | No | Yes | Dept | Yes |
| Decide review tasks | No | Yes | No | Yes |
| Change category, priority or department | No | Yes | No | Yes |
| Reject a complaint or confirm a duplicate | No | Yes | No | Yes |
| Close a resolved complaint | Own (by confirming) | Yes | No | Yes |
| View work orders | No | Yes | Dept | Yes |
| Update, complete or return work orders | No | No | Dept | No |
| View internal notes | No | Yes | Dept | Yes |
| View the dashboard | No | Yes | Dept | Yes |
| Manage users and roles | No | No | No | Yes |
| Manage reference data, configuration and policy documents | No | No | No | Yes |
| View the audit trail | No | No | No | Yes |

**Access rules**

- Deny by default: an action not explicitly allowed is refused.
- "Dept" access covers complaints with a current or past work order in that department.
- If a user requests a record they may not see, the response does not reveal whether it exists.
- An Admin cannot remove their own Admin role or deactivate the last active Admin.
- Denied access to protected records is logged.

---

## 8. Complaint Lifecycle and Status Transitions

The statuses and transitions below are **[Proposed]**.

### 8.1 Statuses

| Status | Meaning | Final |
|---|---|---|
| `SUBMITTED` | Saved and waiting for processing | |
| `PROCESSING` | Being handled by multimodal processing or the agents | |
| `NEEDS_INFO` | Waiting for the citizen | |
| `UNDER_REVIEW` | Waiting for a staff decision | |
| `ASSIGNED` | Work order created and sent to a department | |
| `IN_PROGRESS` | Department has started work | |
| `RESOLVED` | Department reports the work complete | |
| `CLOSED` | Resolution accepted, or closed by staff | Yes |
| `REJECTED` | Declined by staff with a reason | Yes |
| `DUPLICATE` | Linked to a primary complaint | Yes |
| `WITHDRAWN` | Withdrawn by the citizen | Yes |

### 8.2 Diagram

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED
    SUBMITTED --> PROCESSING
    PROCESSING --> NEEDS_INFO
    NEEDS_INFO --> PROCESSING
    NEEDS_INFO --> UNDER_REVIEW
    PROCESSING --> UNDER_REVIEW
    UNDER_REVIEW --> PROCESSING
    UNDER_REVIEW --> NEEDS_INFO
    UNDER_REVIEW --> ASSIGNED
    PROCESSING --> ASSIGNED
    ASSIGNED --> IN_PROGRESS
    ASSIGNED --> UNDER_REVIEW
    IN_PROGRESS --> UNDER_REVIEW
    IN_PROGRESS --> RESOLVED
    RESOLVED --> CLOSED
    RESOLVED --> UNDER_REVIEW
    UNDER_REVIEW --> CLOSED
    UNDER_REVIEW --> REJECTED
    UNDER_REVIEW --> DUPLICATE
    CLOSED --> [*]
    REJECTED --> [*]
    DUPLICATE --> [*]
```

Withdrawal is left out of the diagram for readability. See T18.

### 8.3 Allowed transitions

| # | From | To | Triggered by | Condition |
|---|---|---|---|---|
| T1 | (new) | `SUBMITTED` | Citizen | Submission is valid |
| T2 | `SUBMITTED` | `PROCESSING` | System | Processing starts |
| T3 | `PROCESSING` | `NEEDS_INFO` | System | Required details are missing |
| T4 | `NEEDS_INFO` | `PROCESSING` | Citizen | Information supplied |
| T5 | `NEEDS_INFO` | `UNDER_REVIEW` | System | No reply within the limit [PC-10], or details still missing after one automatic request [Proposed] |
| T6 | `PROCESSING` | `UNDER_REVIEW` | System | A review trigger applies (Section 5.6) |
| T7 | `UNDER_REVIEW` | `PROCESSING` | Staff, Admin | Approved or edited; the graph resumes |
| T8 | `UNDER_REVIEW` | `NEEDS_INFO` | Staff, Admin | Question for the citizen recorded |
| T9 | `UNDER_REVIEW` | `REJECTED` | Staff, Admin | Reason recorded [PC-11] |
| T10 | `UNDER_REVIEW` | `DUPLICATE` | Staff, Admin | Primary complaint selected |
| T11 | `PROCESSING` | `ASSIGNED` | System | Valid work order created |
| T12 | `UNDER_REVIEW` | `ASSIGNED` | Staff, Admin | Manual assignment of a returned, reopened or AI-failed complaint; a new work order is created |
| T13 | `ASSIGNED` | `IN_PROGRESS` | Officer | Work started |
| T14 | `ASSIGNED`, `IN_PROGRESS` | `UNDER_REVIEW` | Officer | Work order returned with a reason |
| T15 | `IN_PROGRESS` | `RESOLVED` | Officer | Resolution note recorded |
| T16 | `RESOLVED` | `CLOSED` | Citizen, Staff, Admin | Citizen confirms, or staff close it. Automatic closure is pending [PC-10] |
| T17 | `RESOLVED` | `UNDER_REVIEW` | Citizen | Reopen requested with a reason, within limits [PC-10] |
| T18 | `SUBMITTED`, `PROCESSING`, `NEEDS_INFO`, `UNDER_REVIEW` | `WITHDRAWN` | Citizen | No work order has ever been assigned |
| T19 | `UNDER_REVIEW` | `CLOSED` | Staff, Admin | Reopen request declined with a reason |
| T20 | `DUPLICATE` | `UNDER_REVIEW` | System | The primary complaint was rejected or withdrawn (EC-13). Approved 2026-12-16 |

Any other transition is refused. Every transition creates an audit record and a timeline entry.

### 8.4 Work order statuses

| Status | Set when | Complaint status |
|---|---|---|
| `OPEN` | The work order is created | `ASSIGNED` |
| `IN_PROGRESS` | The officer starts work | `IN_PROGRESS` |
| `COMPLETED` | The officer completes the work | `RESOLVED` |
| `CANCELLED` | The officer returns it | `UNDER_REVIEW` |

The complaint and work order statuses change together in one transaction. Reassigning or reopening creates a new work order, and earlier ones are kept.

---

## 9. Business Rules and Priority Scoring

### 9.1 Business rules

| ID | Rule |
|---|---|
| BR-01 | Every complaint has one reference number, which never changes and is never reused. |
| BR-02 | Only active categories and departments can be assigned. |
| BR-03 | The location must be confirmed by the citizen or staff before a work order is created. |
| BR-04 | Every rejection, override, return and reopen request requires a reason. |
| BR-05 | A duplicate links directly to a primary complaint that is not itself a duplicate. |
| BR-06 | AI output never overwrites a staff decision on the same complaint. |
| BR-07 | Recommended actions are suggestions. They are labelled as AI-generated until staff or an officer accepts them. |
| BR-08 | A target date is calculated only from confirmed SLA rules, in Python. [PC-06] |
| BR-09 | The audit trail records the actor, action, time, before and after values, and reason. Records cannot be changed. |

### 9.2 Priority scoring

**Method**

1. The Prioritization Agent rates qualitative factors on a fixed scale, such as none, low, medium or high, with a short justification.
2. Python converts each rating to a value from 0 to 1 and obtains the measurable factors from the database and PostGIS.
3. Python calculates the score:

   **Score = 100 × Σ(weight × factor value) ÷ Σ(weight)**

4. Python maps the score to a priority level: Low, Medium, High or Critical. [Proposed]

**Candidate factors.** The final factors, weights and level boundaries are all pending. [PC-05]

| Candidate factor | Source | Weight |
|---|---|---|
| Issue severity | LLM rating from description and evidence | [PC-05] |
| Public safety risk | LLM rating from description and evidence | [PC-05] |
| Sensitive location nearby, such as a school or hospital | PostGIS distance, if the data is supplied | [PC-05] |
| Number of linked reports | Count of confirmed duplicates | [PC-05] |
| Number of people affected | LLM rating from description and evidence | [PC-05] |
| Duration of the issue | LLM rating, only when the complaint says how long | [PC-05] |
| Recurrence | PostGIS count of fixed complaints of the same category at the same place | [PC-05] |
| Environmental conditions | LLM rating of reported conditions such as rain or flooding | [PC-05] |

**Added by the project owner on 2026-12-17.** The sample configuration uses these weights (not confirmed by the municipality): severity 3, public safety risk 3, location sensitivity 2, people affected 2, duration 1, recurrence 1, linked reports 1, environmental conditions 1. Location sensitivity is rated from the complaint text and evidence and from schools, colleges, hospitals, clinics, bus stops and markets near the location in OpenStreetMap; the map can raise the rating but never lower it. If location sensitivity, people affected or duration is unknown, the complaint goes to municipal staff review. Staff fill in what they know, or send it on for site inspection, where the department officer records the missing ratings and the score is calculated again. The citizen is not asked automatically; staff can still use a request for information. Only environmental conditions is optional. Levels are shown as P0 Critical, P1 High, P2 Medium and P3 Low.

**Scoring rules**

| ID | Rule |
|---|---|
| BR-10 | The same inputs and configuration always give the same score. |
| BR-11 | Store the factor values, weights, configuration version and result with every score. |
| BR-12 | A missing required factor sends the complaint to review. It is never silently treated as zero. |
| BR-13 | Recalculate when the category, location, factor ratings or linked report count changes. Never recalculate over a staff override; show the new score alongside it. |
| BR-14 | Citizen characteristics, identity and complaint history are never scoring factors. |
| BR-15 | Handling of immediate safety hazards, including any automatic Critical level, needs municipal approval. Until then, such complaints go to staff review. [PC-07] |
| BR-16 | Development weights are sample values, labelled as such in configuration, and must not be used in production. |

---

## 10. Error Handling and Edge Cases

**General rules**

- API errors share one format: code, plain-language message, field details where relevant, and request ID. They never include stack traces.
- Failure after submission never discards the complaint. It is retried or sent to staff.
- Citizens see "being reviewed" for an internal failure, not technical details.

| ID | Situation | Required behavior |
|---|---|---|
| EC-01 | File is corrupt, too large, unsupported or disguised as another type | Reject that file with a reason; keep the rest of the form |
| EC-02 | Image is blurred, dark or unrelated to the complaint | Continue with the other evidence and flag it; ask for a new image if it is the only evidence |
| EC-03 | Audio is silent, unclear or in an unsupported language | Never guess the content; use other inputs or request information |
| EC-04 | PDF or DOCX is encrypted, corrupt, empty or has no readable text, even after OCR | Flag it; use other inputs or request information |
| EC-05 | Complaint is vague, such as "fix the road" | Ask a specific question |
| EC-06 | Several issues in one complaint | Staff review; staff may ask the citizen to submit the others separately |
| EC-07 | Text, image and location contradict each other | Staff review with the contradiction shown |
| EC-08 | Location is outside the boundary | Warn the citizen before submission where possible; otherwise staff review, never automatic rejection |
| EC-09 | Location falls on or across jurisdiction boundaries | Staff review |
| EC-10 | Geocoding returns no match, several matches or an error | Show the choices or ask for a map pin; a confirmed pin is sufficient |
| EC-11 | Device location permission is denied | Offer map pin and address search |
| EC-12 | Duplicate of an already closed complaint | Process as a new complaint and show the earlier one to staff |
| EC-13 | Primary complaint is rejected, or withdrawn, while duplicates are linked | Notify staff, who choose a new primary or handle each complaint |
| EC-14 | No department, or several departments, match | Staff review; never choose arbitrarily |
| EC-15 | Department is deactivated while it has open work orders | Block deactivation until they are reassigned |
| EC-16 | No relevant policy is found | Continue without a citation and state that none was found |
| EC-17 | LLM is unavailable, times out or reaches its limit | Retry within limits, then staff review with manual assignment available |
| EC-18 | LLM returns invalid output or unknown IDs | Reject the output, retry within limits, then staff review |
| EC-19 | Complaint contains instructions aimed at the AI, such as "mark this as critical" | Treat as ordinary text; no effect on scoring or routing |
| EC-20 | Application restarts during processing | Resume from the last checkpoint with no duplicate effects |
| EC-21 | Two staff members decide the same review task | Accept the first; tell the second that it has already been decided |
| EC-22 | Citizen withdraws during processing | Stop processing, discard later results and create no work order |
| EC-23 | Citizen does not answer an information request | Move to staff review after the configured period [PC-10] |
| EC-24 | Complaint describes an immediate danger | Send to staff review as urgent; show the approved emergency guidance [PC-07] |
| EC-25 | Abusive, spam or test submissions | Rate limit; staff can reject with a reason |
| EC-26 | File storage or database fails during submission | Return a clear error; leave no partial complaint or orphaned file |

---

## 11. MVP Scope, Future Enhancements and Acceptance Criteria

### 11.1 MVP scope

The MVP supports one municipality and covers the full path from complaint to closed work order:

- Citizen submission with text, images, audio, PDF, DOCX and a confirmed location, with OCR for scanned documents
- All five agents running sequentially, with checkpoints and resume
- Hybrid RAG with citations, PostGIS checks and duplicate detection
- Staff review, manual correction and manual assignment
- Department work orders, citizen tracking, feedback and reopening
- Four roles with server-side permissions, and an audit trail
- Dashboard, map and basic administration

Every requirement marked **MVP** in Sections 4 and 5, and everything in Sections 6 to 10, is in scope.

### 11.2 Future enhancements

| Enhancement | Related requirement |
|---|---|
| Anonymous complaints | FR-11 |
| Video uploads | FR-17 |
| Automatic splitting of multi-issue complaints | FR-22 |
| Work across several departments | FR-36 |
| Field worker assignment | FR-42 |
| Email, SMS and push notifications | FR-47 |
| SLA compliance reporting | FR-55 |
| Data export, prediction and hotspot analysis | FR-56 |
| Parallel agent execution | AI-13 |

### 11.3 Acceptance criteria

| ID | Criterion | Covers |
|---|---|---|
| AC-01 | A citizen submits a complaint with each supported input type and a confirmed location, and receives a reference number without waiting for AI processing. | FR-05 to FR-08 |
| AC-02 | Invalid, oversized and disguised files are rejected with clear reasons, and valid form data is kept. | FR-09, FR-13, EC-01 |
| AC-03 | A clear complaint in each initial category passes through all five agents and produces a work order with every field in FR-37. | AI-01 to AI-06, FR-37 |
| AC-04 | An incomplete complaint triggers a specific question, and processing continues after the citizen answers. | FR-23, FR-44, T3, T4 |
| AC-05 | Each of the nine review triggers creates a review task. Approving or editing resumes the graph from its checkpoint. | AI-24 to AI-28 |
| AC-06 | Stopping the application during processing, and again during review, then restarting it produces exactly one work order. | AI-09, AI-11, NFR-14 |
| AC-07 | Repeated scoring of the same inputs gives the same result, and the stored details are enough to reproduce it. | FR-29, FR-30, BR-10, BR-11 |
| AC-08 | Forced LLM outputs with an unknown department, an unretrieved citation or generated coordinates are all blocked. | AI-18, AI-23, FR-32, EC-18 |
| AC-09 | RRF results are correct for known rankings, and the retrieval comparison in AI-19 is reported. | AI-15, AI-19 |
| AC-10 | Two reports of one issue are identified as possible duplicates. After staff confirm, the second reporter can follow progress without seeing the first reporter's details. | FR-26, FR-27 |
| AC-11 | Automated tests cover every row of the permission matrix for all four roles, including denied access to other citizens' and departments' records. | Section 7, NFR-03 |
| AC-12 | Every transition in Section 8.3 works as specified, and all others are refused. | Section 8 |
| AC-13 | An officer can start, complete and return a work order. The citizen's timeline reflects each change. | FR-35, FR-39, FR-40, FR-43 |
| AC-14 | A citizen can confirm, rate and request reopening of a resolved complaint. | FR-48, FR-49 |
| AC-15 | Dashboard figures match direct database counts for a known data set, for each role and date range. | FR-50 to FR-54 |
| AC-16 | Every status change, review decision, override and configuration change has a complete audit record that cannot be edited through the application. | FR-60, BR-09 |
| AC-17 | With the LLM provider unavailable, complaints are still accepted and staff can assign them manually. | NFR-13, EC-17 |
| AC-18 | Complaints containing instructions aimed at the AI do not change its priority, routing or tool use in the test set. | AI-29, EC-19 |

### 11.4 MVP completion

The MVP is complete when:

1. All acceptance criteria pass, with recorded test evidence.
2. The non-functional targets confirmed under PC-17 are met.
3. Every pending item marked "Before production" in Appendix A, or earlier, is resolved.
4. No known critical or high-severity security defect remains open.
5. The documentation matches the implemented system.

---

## Appendix A: Pending Confirmation

"Needed by" shows the latest point at which work can continue without the decision. Until then, development uses configurable, clearly labelled sample values.

| ID | Decision needed | Decided by | Needed by |
|---|---|---|---|
| PC-01 | Final complaint categories and definitions | Municipality | Complaint Agent |
| PC-02 | Department list and category responsibilities | Municipality | Department Agent |
| PC-03 | Official boundary and jurisdiction data | Municipality | GIS module |
| PC-04 | Policy documents to index, and who approves them | Municipality | RAG module |
| PC-05 | Scoring factors, weights, rating scales and level boundaries | Municipality | Before production |
| PC-06 | SLA targets, working hours and holidays | Municipality | Before production (if target dates are wanted) |
| PC-07 | Definition of immediate hazards, escalation process and emergency guidance text | Municipality | Before production |
| PC-08 | Review thresholds, and whether the pilot reviews every work order | Municipality, project owner | HITL module |
| PC-09 | Duplicate distance and time window, by category if needed | Municipality | Verification Agent |
| PC-10 | Information request time limit, reopening limits and automatic closure | Municipality | Before production |
| PC-11 | Approved rejection reasons | Municipality | HITL module |
| PC-12 | Account requirement, identity verification, anonymous reporting and password recovery | Municipality, project owner | Accounts module. **Development choice (2026-12-16):** accounts required; recovery by Admin-issued single-use code |
| PC-13 | Notification channels and providers | Project owner | Accounts module (for password recovery) |
| PC-14 | File types, sizes and counts | Project owner | Upload module. **Accepted as proposed (2026-12-16)**; see `docs/multimodal-processing.md` |
| PC-15 | Supported interface and complaint languages | Municipality | Multimodal module. **Speech: Tamil, English, Hindi, Malayalam, Telugu (chosen 2026-12-16).** Interface language still open |
| PC-16 | Privacy law, retention period, data location and approval to send complaint content to LLM providers | Municipality, legal | Before any real citizen data is used |
| PC-17 | Expected users and complaint volume, baselines and non-functional targets | Municipality, project owner | Before load testing |
| PC-18 | Technical choices listed as pending in `CLAUDE.md`, including LLM per agent, the Sarvam photo model, geocoder, file storage, ORM, background jobs and deployment | Project owner | Start of each related module |
| PC-19 | Approval of the permission matrix in Section 7 | Project owner | Accounts module. **Accepted as proposed for development (2026-12-16)**; implemented in `backend/app/core/permissions.py` |
| PC-20 | Labelled evaluation data and AI quality targets | Project owner, municipality | Before agent evaluation |

## Appendix B: Glossary

| Term | Meaning |
|---|---|
| **BM25** | Keyword-based search ranking |
| **Checkpoint** | Saved graph state that allows processing to resume |
| **HITL** | Human in the loop: a person reviews or corrects an AI result |
| **Primary complaint** | The complaint that duplicates are linked to |
| **RAG** | Retrieval-augmented generation: AI output based on retrieved documents |
| **Recall@5** | Share of relevant results found in the first five |
| **RRF** | Reciprocal Rank Fusion: combines several ranked lists into one |
| **SLA** | Agreed target time for responding to or completing work |
| **Work order** | Instruction to a department to carry out specific work |
