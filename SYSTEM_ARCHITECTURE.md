# CivicFlow AI: System Architecture

| | |
|---|---|
| **Version** | 0.2 (draft for review) |
| **Date** | 2026-12-16 |
| **Implementation status** | Not started. This document describes the planned design. |
| **Related documents** | `CLAUDE.md` (approved stack and rules), `PROJECT_REQUIREMENTS.md` (requirements) |

## How to read this document

- Requirement IDs (`FR`, `AI`, `NFR`, `BR`, `EC`, `T`, `PC`) refer to `PROJECT_REQUIREMENTS.md`.
- **[Proposed]** marks a design choice made here that needs approval.
- **[AD-nn]** marks an unresolved architecture decision, listed with a recommendation in [Appendix A](#appendix-a-architecture-decisions-pending-confirmation).
- Table, module and endpoint names are design names. They may be refined during implementation.

## Contents

1. [Architecture Overview and Design Principles](#1-architecture-overview-and-design-principles)
2. [Technology Stack and Component Responsibilities](#2-technology-stack-and-component-responsibilities)
3. [High-Level System Architecture and Data Flow](#3-high-level-system-architecture-and-data-flow)
4. [Frontend Architecture](#4-frontend-architecture)
5. [Backend Architecture](#5-backend-architecture)
6. [Multimodal Ingestion and Processing](#6-multimodal-ingestion-and-processing)
7. [LangGraph Workflow Orchestrator](#7-langgraph-workflow-orchestrator)
8. [Five Specialized Agents](#8-five-specialized-agents)
9. [RAG Architecture](#9-rag-architecture)
10. [GIS Architecture](#10-gis-architecture)
11. [HITL Architecture and Approval Workflows](#11-hitl-architecture-and-approval-workflows)
12. [Database Architecture](#12-database-architecture)
13. [File and Evidence Storage](#13-file-and-evidence-storage)
14. [API and Frontend-Backend Communication](#14-api-and-frontend-backend-communication)
15. [Security, RBAC, Logging and Error Handling](#15-security-rbac-logging-and-error-handling)
16. [Monitoring, Analytics and Deployment](#16-monitoring-analytics-and-deployment)

---

## 1. Architecture Overview and Design Principles

### 1.1 Overview

CivicFlow AI has a React frontend, a FastAPI backend and a background worker. The API accepts and saves complaints. The worker processes the uploaded content and runs a LangGraph workflow in which five agents, in sequence, turn a complaint into a validated work order. Four supporting services (RAG, GIS, HITL and file storage) are available to the workflow. PostgreSQL with PostGIS is the shared system of record for every part of the system.

The API and the worker are two processes built from **one backend codebase**, not separate microservices. This keeps the system simple while preventing slow AI work from affecting API response times (NFR-12).

### 1.2 Design principles

| # | Principle | What it means in practice |
|---|---|---|
| P1 | Save first, process later | A complaint is committed to the database before any AI call, so an AI failure cannot lose it. |
| P2 | LLMs interpret, Python decides | LLMs extract, compare, rate and draft. Python scores, routes, validates, authorizes and changes status. |
| P3 | Everything is grounded | Departments must exist in the database, policies must be retrieved, and coordinates must come from a person, device or geocoder. |
| P4 | People control uncertain outcomes | The workflow pauses for staff instead of guessing. Only staff can reject a complaint or confirm a duplicate. |
| P5 | One owner for each kind of data | PostgreSQL holds records, ChromaDB holds vectors, and file storage holds files. ChromaDB can always be rebuilt. |
| P6 | Safe to repeat | Any step may run twice after a crash or resume without creating duplicate effects. |
| P7 | One path for status changes | A single lifecycle service validates every transition, and writes its audit and timeline entries. |
| P8 | Simple until proven insufficient | Sequential agents, one codebase and direct database queries are used until measurements justify more. |

---

## 2. Technology Stack and Component Responsibilities

| Technology | Responsibility | Why it fits |
|---|---|---|
| **React + Vite** | Single-page application for all four roles | Component reuse across portals; fast builds |
| **Tailwind CSS** | Styling and responsive layout | Consistent design without a large custom stylesheet |
| **shadcn/ui** (Radix UI, Lucide icons) | Accessible building blocks: buttons, forms, dialogs, tables | Components are copied into the repository as source, so they can be adjusted and have no hidden runtime. Added at the owner's request |
| **React Router** | Page routing and role-aware navigation | Standard routing for React |
| **Axios** | All HTTP calls, through one shared client | Central place for authentication and error handling |
| **React Leaflet** | Location picker and complaint map | React integration for Leaflet and OpenStreetMap |
| **Recharts** | Dashboard charts | React-native chart components |
| **FastAPI + Pydantic** | REST API, validation and typed contracts | Validation and OpenAPI documentation from the same models |
| **JWT + RBAC** | Authentication and authorization | Keeps API instances free of session state (NFR-11) |
| **LangGraph** | Workflow state, routing, checkpoints and interrupts | Built-in support for durable pause and resume |
| **Gemini / Claude** | Language understanding, reasoning and drafting | Approved providers; assignment per agent is pending [AD-09] |
| **Sarvam API** | Speech to text, document parsing with OCR, and understanding complaint photos | One provider and key for every input type; supports 22 Indian languages and English. Photos use an image-capable model on its chat API, chosen by testing |
| **OpenCV** | Local photo preparation: resize and re-encode, which also drops location metadata | Deterministic; makes no judgment about content |
| **LangChain** | Retriever and model integrations | Common interfaces for RAG components |
| **BGE-M3** | Embeddings for policy chunks and queries | Multilingual; suits long passages |
| **BM25** | Keyword retrieval | Finds exact terms, codes and names that vectors can miss |
| **RRF** | Combines BM25 and vector rankings | Uses ranks, so the two incompatible score scales need no tuning |
| **ChromaDB** | Vector index | Simple vector store with metadata filtering |
| **PostgreSQL** | System of record, audit trail and checkpoints | Transactions across complaint, work order and audit data |
| **PostGIS** | Spatial storage and queries | Accurate boundary and distance queries beside the records |
| **Leaflet + OpenStreetMap** | Map display and base map | Open mapping stack; provider is pending [AD-07] |

---

## 3. High-Level System Architecture and Data Flow

### 3.1 System architecture

```mermaid
flowchart TB
    subgraph L1["Layer 1: Frontend (React + Vite)"]
        direction LR
        CP["Citizen Portal"]
        SP["Municipal Staff Portal"]
        OP["Department Officer Dashboard"]
        ADM["Admin Dashboard"]
    end

    subgraph L2["Layer 2: Backend (FastAPI + RBAC)"]
        direction LR
        AUTH["Authentication and RBAC"]
        REST["REST APIs"]
        UP["File upload management"]
        DOM["Domain services"]
    end

    subgraph WK["Background worker (same codebase)"]
        subgraph L3["Layer 3: Multimodal Processing"]
            direction LR
            MM["Text, image, audio, PDF, DOCX, OCR"] --> UCS["Unified complaint input"]
        end
        subgraph L4["Layer 4: LangGraph Orchestrator"]
            ORC["Shared state, routing, checkpoints, interrupts"]
        end
        subgraph L5["Layer 5: Five Agents"]
            direction LR
            A1["Complaint"] --> A2["Verification"] --> A3["Prioritization"] --> A4["Department"] --> A5["Resolution"]
        end
    end

    subgraph L6["Layer 6: Supporting Services (not agents)"]
        direction LR
        RAG["RAG hybrid retrieval"]
        GIS["GIS service"]
        HITL["HITL review service"]
        FS["File and evidence service"]
    end

    subgraph L7["Layer 7: Shared Data Infrastructure"]
        direction LR
        PG[("PostgreSQL + PostGIS")]
        CH[("ChromaDB vector index")]
        OBJ[("File storage")]
    end

    subgraph L8["Layer 8: Monitoring and Analytics"]
        MON["Dashboard metrics, map, AI oversight"]
    end

    LLM["LLM providers: Gemini, Claude"]
    SAR["Sarvam API: speech, documents, photos"]
    GEO["Geocoder and map tiles"]

    L1 -->|HTTPS| L2
    L2 -->|Start or resume job| WK
    UCS --> ORC
    ORC <-->|State| L5
    L5 --> RAG
    L5 --> GIS
    ORC <-->|Interrupt and resume| HITL
    MM --> FS
    L2 --> L6
    L2 <--> PG
    WK <--> PG
    RAG --> PG
    RAG --> CH
    GIS --> PG
    GIS --> GEO
    HITL --> PG
    FS --> OBJ
    FS --> PG
    MM --> SAR
    L5 --> LLM
    L1 -->|Map tiles only| GEO
    PG --> MON
    MON -->|Through the API| L2
```

PostgreSQL is used at every stage, from saving the submission to checkpointing, spatial lookup, review and reporting. The layer numbers show responsibility, not the order in which data is written.

### 3.2 End-to-end data flow

| Step | Component | Action | Data written |
|---|---|---|---|
| 1 | Frontend | Citizen submits content, files and a confirmed location | None |
| 2 | API | Authenticates, validates, stores files and saves the complaint | File storage; complaint, file metadata, job (`SUBMITTED`) |
| 3 | API | Returns the reference number | None |
| 4 | Worker | Claims the job and sets `PROCESSING` | Workflow run, audit entry |
| 5 | Multimodal processing | Converts each input to text and findings | File extractions |
| 6 | LangGraph | Runs the five agents, saving a checkpoint after each step | Checkpoints, agent runs |
| 7 | HITL (when triggered) | Pauses the run and opens a review or information request | Review task or information request |
| 8 | Work order step | Validates the draft and creates the work order | Work order, citations, `ASSIGNED` |
| 9 | Department Officer | Starts and completes the work | Work order, notes, `RESOLVED` |
| 10 | Citizen or staff | Confirms, closes or requests reopening | Feedback, `CLOSED` or `UNDER_REVIEW` |
| 11 | Dashboard | Reads aggregated data through the API | None |

The LangGraph run ends at step 8. Steps 9 to 11 are ordinary application logic and need no AI.

### 3.3 Submission sequence

```mermaid
sequenceDiagram
    actor C as Citizen
    participant UI as React app
    participant API as FastAPI
    participant FS as File storage
    participant DB as PostgreSQL
    participant W as Worker

    C->>UI: Enter details, add files, confirm pin
    UI->>API: POST /complaints with idempotency key
    API->>API: Authenticate and validate
    API->>FS: Store files under generated names
    API->>DB: Save complaint, metadata, audit entry and job
    Note over API,DB: One transaction. Stored files are removed if it fails.
    API-->>UI: 201 Created with reference number
    W->>DB: Claim job, set PROCESSING
    W->>FS: Read files
    W->>W: Multimodal processing, then LangGraph
    W->>DB: Save checkpoints, results and work order
    UI->>API: Check status
    API-->>UI: Status and timeline
```

### 3.4 Component dependencies

| Component | Depends on | If it is unavailable |
|---|---|---|
| API | PostgreSQL, file storage | Submission fails with a clear error and no partial record (EC-26) |
| Worker | PostgreSQL, file storage | Jobs wait; submission still works |
| Multimodal processing | Sarvam API | Complaint is saved and waits; retries, then staff review |
| Agents | LLM provider | Bounded retries, then staff review with manual assignment (EC-17) |
| Policy retrieval | PostgreSQL, ChromaDB, BGE-M3 | Retrieval error is treated as an agent failure, not as "no policy found" |
| Address search | Geocoding provider | Citizen places a map pin instead (EC-10) |
| Map display | Tile provider | Address search still works |
| Dashboard | API, PostgreSQL | Dashboard unavailable; processing is unaffected |

### 3.5 Differences from the reference diagram

The supplied architecture image was used as the reference for layers and grouping. Where it differs from the approved requirements, this document follows the requirements:

| Reference diagram | Treatment here |
|---|---|
| Numbering skips from Layer 5 to Layer 7 | Supporting services A to D are numbered Layer 6 |
| Social media, SMS, IVR and call center inputs | Not in the approved requirements; not designed for the MVP [AD-13] |
| DOCX and OCR | Included, in line with FR-12 |
| TXT file upload | Not included; citizens enter text directly [PC-14] |
| Historical complaint records in the RAG knowledge base | Excluded, because AI-14 allows only approved municipal documents and complaints contain personal data [AD-11] |
| Ward and zone information in RAG | Boundaries live in PostGIS, which is the authority for jurisdiction. Related policy text may still be indexed |
| Before/after evidence verification by the Resolution Agent | Officers can upload completion photos. AI comparison is not an approved requirement [AD-12] |
| Resolution tracking and citizen feedback in the Resolution Agent | Handled by deterministic backend services after the work order is created |
| HITL connected to the Department Officer Dashboard | Review decisions belong to Municipal Staff and Admin. Officers return work orders with a reason, which opens a staff review |
| SLA monitoring and heatmaps | Future, under FR-55 and FR-56. The MVP has a filterable complaint map |
| "High Availability" | The pilot target is 99% monthly availability (NFR-16). Redundant infrastructure is not assumed |

---

## 4. Frontend Architecture

### 4.1 Structure

One React application serves all four roles. Routes are grouped by portal and loaded on demand.

| Area | Main views | Roles |
|---|---|---|
| Public | Login, registration, password recovery | Everyone |
| Citizen Portal | Submit complaint, my complaints, complaint timeline, information requests, feedback | Citizen |
| Staff Portal | Review queue, review detail, complaint search, dashboard | Municipal Staff, Admin |
| Officer Dashboard | Department work orders, work order detail, department metrics | Department Officer |
| Admin Dashboard | Users, categories, departments, policy documents, configuration, audit trail | Admin |

### 4.2 Layers

| Layer | Responsibility | Rule |
|---|---|---|
| Pages | Compose a screen for a route | No direct HTTP calls |
| Feature components | Complaint form, review panel, work order list | Receive data through hooks |
| Shared components | Buttons, tables, status badges, map, charts, file upload | No business rules |
| Hooks | Load data and manage loading, empty and error states | Use API modules only |
| API modules | One module per backend resource, on a shared Axios client | Only place that knows endpoint paths |
| Auth context | Current user, role and logout | Display only; the server enforces access |

### 4.3 Key behaviors

- **State:** React state, context and custom hooks are sufficient for the MVP. No additional state library is planned.
- **Location picker:** offers a map pin, device location and address search. The citizen always confirms the final pin. Address search is the accessible alternative to the map (NFR-18).
- **Coordinates:** Leaflet uses `latitude, longitude`, while GeoJSON uses `longitude, latitude`. One shared map utility performs the conversion.
- **Uploads:** type and size are checked in the browser for quick feedback, then checked again by the server.
- **Duplicate submission:** each form attempt carries one idempotency key, which is reused on retry (FR-10).
- **Status updates:** the application polls while a complaint is processing or a relevant page is open. [Approved, AD-16]
- **AI content:** text from AI and citizens is rendered as plain text, never as raw HTML. AI suggestions are labelled (BR-07).

---

## 5. Backend Architecture

### 5.1 Layers

```mermaid
flowchart TB
    R["API routes"] --> D["Auth and permission dependencies"]
    R --> S["Domain services"]
    J["Worker jobs"] --> S
    J --> M["Multimodal processing"]
    J --> G["LangGraph workflow and agents"]
    G --> S
    G --> X["Supporting services: RAG, GIS, HITL, files"]
    M --> X
    S --> X
    S --> A["Data access"]
    X --> A
    A --> DB[("PostgreSQL + PostGIS")]
```

Dependencies point downward only. Agents never import route code, and domain services never import agents.

| Layer | Responsibility |
|---|---|
| **API routes** | Parse requests, apply permissions, call one service and return a response |
| **Worker jobs** | Claim work, run processing, resume workflows and run scheduled tasks |
| **Domain services** | Business rules and transactions |
| **Agents and workflow** | Prompts, structured outputs and graph routing |
| **Supporting services** | Interfaces to retrieval, spatial, review and file functions |
| **Data access** | Parameterized queries; no business rules. SQLAlchemy [AD-15] |

### 5.2 Domain services

| Service | Responsibility |
|---|---|
| Identity | Registration, login, users and roles |
| Complaint | Submission, retrieval, withdrawal and information replies |
| Lifecycle | The only code that changes complaint or work order status; enforces T1 to T20 |
| Scoring | Deterministic priority calculation |
| Work order | Creation, progress, completion and return |
| Configuration | Versioned weights, thresholds and limits |
| Notification | In-app notifications |
| Analytics | Aggregated dashboard queries |
| Audit | Writes append-only audit entries inside the caller's transaction |

### 5.3 Background processing

The API only saves a job. The worker performs the work, so API instances stay responsive and can restart safely.

**Mechanism: PostgreSQL job table [AD-01, approved].** It is a job table in PostgreSQL, claimed with row locking (`FOR UPDATE SKIP LOCKED`). The complaint and its job are then saved in the same transaction, with no additional technology. FastAPI's in-process background tasks are not suitable, because queued work would be lost on restart.

| Job | Started by |
|---|---|
| Process complaint | Complaint submission |
| Resume workflow | Staff decision, citizen reply or reply deadline |
| Index policy document | Admin upload or activation |
| Check deadlines | Schedule. Disabled until the limits in PC-10 are confirmed |
| Remove orphaned files | Schedule |

Each job has a limited number of attempts and a lock timeout, so that another worker can recover it after a crash. Only one job may run a given workflow at a time.

---

## 6. Multimodal Ingestion and Processing

Processing happens in the worker **before** the graph starts. It also runs again on any new files a citizen adds in reply to an information request, before the graph resumes.

### 6.1 Pipeline

```mermaid
flowchart LR
    T["Text"] --> T1["Clean and normalize"]
    I["Image"] --> I1["Local: resize, drop metadata"] --> I2["Sarvam image model: findings, visible text"]
    A["Audio"] --> A1["Check duration"] --> A2["Sarvam Speech to Text: transcript"]
    P["PDF"] --> P1["Check safety, split at 20 pages"] --> P3["Sarvam Document AI Parse: text, structure, OCR"]
    W["DOCX"] --> W0["Check safety"] --> W1["Sarvam Document AI Parse: text and structure"]
    V["Video (future)"] -.-> V1["Not in MVP"]

    T1 --> N["Normalize and tag source"]
    I2 --> N
    A2 --> N
    P3 --> N
    W1 --> N
    N --> VAL["Validate against schema"] --> U["Unified complaint input"]
```

### 6.2 Processing by input type

| Input | Processing | Quality signals |
|---|---|---|
| **Text** | Normalize Unicode and whitespace, enforce the length limit, detect language | Too short or empty |
| **Image** | A local step resizes and re-encodes the photo, which drops location metadata. The prepared copy goes to an image-capable model on Sarvam's chat API with a fixed JSON schema, which returns structured findings | Blurred, dark, unrelated (reported by the model) |
| **Audio** | Check duration locally, then transcribe with Sarvam Speech to Text, which detects the language. Direct requests are limited to 30 seconds, so longer recordings use its batch interface. Sarvam documents no confidence value, so an empty or unusually short transcript for the audio length is the quality signal | Empty or very short transcript, unsupported language |
| **PDF** | Check encryption and page count locally, then Sarvam Document AI Parse, which also performs OCR on scans. Requests are limited to 20 pages, so longer files are split first | Encrypted, empty, low text yield |
| **DOCX** | Macro-enabled files are refused and the decompressed size is limited locally, because DOCX is a ZIP archive. Sarvam Document AI Parse extracts text and structure | Corrupt, empty |
| **OCR** | Part of Sarvam Document AI Parse for scanned documents. The image model reads visible text in photos. Languages are the 22 Indian languages and English that Sarvam supports; the final list is pending [PC-15] | Low text yield |
| **Video** | Future (FR-17). It would add a processor for frames and audio without changing the agents | Not applicable |

### 6.3 Unified complaint input

Every processor returns the same structure, so agents do not depend on the original file type:

| Field | Content |
|---|---|
| Source | Citizen text, or the file ID |
| Kind | Text, image findings, transcript or document text |
| Content | Extracted text or structured findings, with length limits |
| Language | Detected language, if known |
| Quality flags | For example `blurred`, `silent` or `low_text` |
| Processor | Tool and version used |

The complete extraction is stored in PostgreSQL. The workflow state carries references and only the bounded text that agents need.

### 6.4 Rules

- One failed file does not stop the others. If no usable input remains, the workflow asks the citizen for more information.
- If multimodal processing itself fails repeatedly, the complaint goes to staff review without starting a graph run.
- Original files are never changed (FR-15).
- Image location metadata is not used as the complaint location. The confirmed pin is authoritative.
- Extracted content is untrusted data (AI-29).

---

## 7. LangGraph Workflow Orchestrator

### 7.1 Agent workflow

```mermaid
flowchart TB
    S([Start]) --> LC["Load complaint context"]
    LC --> A1["1. Complaint Agent"]
    A1 --> R1{"Route"}
    R1 -->|Continue| A2["2. Verification Agent"]
    A2 --> R2{"Route"}
    R2 -->|Continue| A3["3. Prioritization Agent + Python score"]
    A3 --> R3{"Route"}
    R3 -->|Continue| A4["4. Department Agent"]
    A4 --> R4{"Route"}
    R4 -->|Continue| A5["5. Resolution Agent"]
    A5 --> R5{"Route"}
    R5 -->|Continue| WO["Create work order (Python)"]
    WO --> E([End])

    R1 -->|Review| OR["Open review task"]
    R2 -->|Review| OR
    R3 -->|Review| OR
    R4 -->|Review| OR
    R5 -->|Review or pilot approval| OR
    OR --> IR["Interrupt: wait for staff"]
    IR --> RD{"Staff decision"}
    RD -->|Approve or edit| RP["Resume at the correct step"]
    RP -.-> A2
    RP -.-> A3
    RP -.-> A4
    RP -.-> A5
    RP -.-> WO
    RD -->|Reject or duplicate| E

    R2 -->|Details missing| OI["Open information request"]
    RD -->|Request information| OI
    OI --> II["Interrupt: wait for citizen"]
    II -->|Reply received| A1
    II -->|Deadline passed| OR

    ST[("Shared state, checkpointed in PostgreSQL")]
    A1 -.- ST
    A2 -.- ST
    A3 -.- ST
    A4 -.- ST
    A5 -.- ST
```

The graph contains exactly five agents. The other nodes are plain Python steps that load data, open tasks, wait or create the work order.

### 7.2 Shared state

State is typed, small and serializable. Each section has one owner.

| Section | Content | Written by |
|---|---|---|
| Identity | Complaint ID, run ID, graph version | Load step |
| Inputs | Bounded normalized content, file references, suggested category | Load step, citizen reply step |
| Location | Confirmed coordinates and source | Load step, staff decision |
| `complaint` | Category, summary, details, location clues, confidence | Complaint Agent |
| `verification` | Missing details, contradictions, jurisdiction, possible duplicates, confidence | Verification Agent |
| `prioritization` | Factor ratings, score, level, configuration version | Prioritization Agent and scoring function |
| `department` | Department ID, reason, citations, confidence | Department Agent |
| `resolution` | Work order draft and citations | Resolution Agent |
| Decisions | Staff decisions and edits, in order | Review step |
| Control | Current step, review reasons, retry and information-request counters, errors | Workflow steps |

**Staff edits never overwrite an agent's section.** They are stored under Decisions, and one shared function returns the effective value: the staff value if present, otherwise the agent value. This keeps both versions for audit and override statistics (FR-21, BR-06).

### 7.3 Sequential execution and routing

Agents run one at a time. After each agent, a pure Python function examines the state and returns the next step. An LLM never chooses the route.

| After | Continue when | Request information when | Review when (trigger in Section 5.6 of the requirements) |
|---|---|---|---|
| Complaint | One valid category | Not applicable | Low confidence (1), "other" or multiple issues (2), possible hazard (8), failure (9) |
| Verification | Complete and consistent | Required details missing, first time only | Low confidence (1), contradiction (3), possible duplicate (4), location problem (5), details still missing (T5), failure (9) |
| Prioritization | Score calculated | Not applicable | Missing factor (7), possible hazard (8), failure (9) |
| Department | One valid department | Not applicable | Low confidence (1), no match or several (6), failure (9) |
| Resolution | Draft valid and pilot approval is off | Not applicable | Pilot approval is on [PC-08], failure (9) |

Possible hazards are checked after the first agent, so a dangerous situation is not delayed by later steps. If several conditions apply, review takes precedence over an information request.

### 7.4 Checkpointing

- The PostgreSQL checkpointer saves state after each step. In-memory checkpointing is used only in tests.
- Each workflow run has one unique thread ID, stored in `workflow_runs` and linked to the complaint.
- Checkpoint tables are created and managed by the LangGraph library in their own schema [Proposed]. Application code does not query or modify them.
- Checkpoints exist to resume work. Business records and the audit trail are stored separately.
- Each run records its graph version. A release that changes state or nodes must remain compatible with paused runs, or move them to staff review.
- Checkpoints can contain complaint text, so they are included in the retention policy [PC-16].

### 7.5 Interrupts and resume

LangGraph restarts an interrupted node **from its beginning** on resume. The design therefore uses two nodes for every pause:

1. **Open** creates the review task or information request and updates the status. It is idempotent, using a unique key for the run and step.
2. **Wait** contains only the interrupt and validation of the returned value, with no side effects.

While paused, no worker or connection is held. The run can wait for days and resume after a restart.

### 7.6 Preventing duplicate effects

Business data and checkpoints are saved separately, so a crash between them can cause a step to run again. These controls make that safe:

| Effect | Protection |
|---|---|
| Work order | Unique link to the workflow run, and at most one active work order per complaint |
| Status change | The transition is checked against the current status under a row lock |
| Review task and information request | Unique key for the run, step and cycle |
| Notification | Unique key for the event and recipient |
| Withdrawal during processing | Each step, and the work order transaction, checks that the complaint is still active (EC-22) |

### 7.7 Failure handling

An agent step retries invalid output or temporary errors up to 2 times (AI-10). If it still fails, it records the error in state and the route leads to staff review. Infrastructure errors, such as a lost database connection, end the job, and a later attempt continues from the last checkpoint. One automatic information request is allowed per run.

---

## 8. Five Specialized Agents

### 8.1 Common structure

Every agent follows the same sequence:

1. Build a bounded context from state, with untrusted content clearly separated from instructions.
2. Call its permitted tools.
3. Call the LLM for structured output.
4. Validate against its Pydantic schema, then against real data such as IDs and citations.
5. Return only its own state section, and record the run (AI-12).

Models are called through one provider-neutral interface, so Gemini or Claude can be configured per agent. Agents never change complaint status or write business records directly.

### 8.2 Responsibilities

#### Complaint Agent

| | |
|---|---|
| **Purpose** | Understand the issue and classify it |
| **Input** | Unified complaint input, suggested category, active category list |
| **LLM work** | Summarize, classify, extract details and address clues, note any sign of danger |
| **Python work** | Confirm the category exists and is active |
| **Services** | Category lookup |
| **Output** | Category, summary, key details (including hazard indicators), location clues, confidence |

#### Verification Agent

| | |
|---|---|
| **Purpose** | Decide whether the complaint is complete, consistent and new |
| **Input** | Complaint output, evidence findings, confirmed location |
| **LLM work** | Compare description with evidence, compare possible duplicates, write a specific question for missing details |
| **Python work** | Apply required-detail rules, check boundary and distance results |
| **Services** | GIS for jurisdiction and nearby open complaints |
| **Output** | Missing details, contradictions, location result, possible duplicates, confidence |

Location clues in the text are only used to detect a mismatch with the confirmed pin. They never replace it.

#### Prioritization Agent

| | |
|---|---|
| **Purpose** | Assess impact and urgency, and produce an explainable priority |
| **Input** | Verified complaint, evidence findings, scoring configuration |
| **LLM work** | Rate qualitative factors on a fixed scale, with a justification for each |
| **Python work** | Gather measurable factors, calculate the score and level |
| **Services** | GIS for nearby sensitive locations, if data is supplied; scoring service |
| **Output** | Factor ratings and justifications, score, level, configuration version |

The LLM never sees or produces the final score. Factors and weights are pending [PC-05].

#### Department Agent

| | |
|---|---|
| **Purpose** | Identify the responsible department |
| **Input** | Verified complaint, category, jurisdiction |
| **LLM work** | Choose among supplied candidates when more than one is possible, and explain using retrieved policy |
| **Python work** | Build candidates from category and jurisdiction mappings, and confirm the result is one of them |
| **Services** | Department lookup, GIS, RAG |
| **Output** | Department ID, reason, citations, confidence |

When the mappings produce exactly one candidate, Python selects it and the LLM only explains the choice. With no candidate, the complaint goes to review.

#### Resolution Agent

| | |
|---|---|
| **Purpose** | Draft a clear, actionable work order |
| **Input** | All effective earlier results |
| **LLM work** | Write the title, summary and recommended actions |
| **Python work** | Check that citations were retrieved, and add reference number, priority, location, evidence links and any confirmed target date |
| **Services** | RAG for procedures; evidence references |
| **Output** | Work order draft with citations |

The draft becomes a work order only in the separate Python step. Progress, completion, feedback and closure are then handled by domain services.

### 8.3 Service access

| Agent | RAG | GIS | File evidence | LLM |
|---|---|---|---|---|
| Complaint | No | No | Processed findings | Yes |
| Verification | No | Yes | Processed findings | Yes |
| Prioritization | No | Yes | Processed findings | Yes |
| Department | Yes | Yes | No | Yes |
| Resolution | Yes | No | References only | Yes |

HITL is called by the orchestrator, not by individual agents.

---

## 9. RAG Architecture

RAG supplies approved municipal knowledge to the Department and Resolution Agents: policies and regulations, standard operating procedures, department responsibilities and SLA guidelines. SLA **calculations** use confirmed structured rules, never retrieved text (BR-08).

### 9.1 Retrieval diagram

```mermaid
flowchart TB
    subgraph ING["Document ingestion (Admin, background job)"]
        direction LR
        D["Approved PDF or DOCX"] --> X["Extract with Sarvam Document AI Parse"]
        X --> C["Split by structure"]
        C --> PC[("PostgreSQL: chunks and metadata")]
        C --> EM["BGE-M3 embeddings"] --> CV[("ChromaDB: vectors")]
        PC --> BI["BM25 index"]
        PC --> ACT["Activate version"]
        CV --> ACT
        BI --> ACT
    end

    subgraph QRY["Hybrid retrieval (Department and Resolution Agents)"]
        Q["Query from verified complaint"] --> K["BM25 search: top 20"]
        Q --> QE["BGE-M3 query embedding"] --> VS["Vector search: top 20"]
        K --> F["RRF fusion, k = 60"]
        VS --> F
        F --> H["Load text and confirm active version"]
        H --> G{"Relevant enough?"}
        G -->|Yes| T5["Top 5 chunks with citations"]
        G -->|No| NP["No supporting policy found"]
        T5 --> AG["Agent"]
        NP --> AG
        AG --> CK["Check that citations were retrieved"]
    end

    BI -.-> K
    CV -.-> VS
    PC -.-> H
```

### 9.2 Ingestion and chunking

1. An Admin uploads a document. The original goes to file storage, and a new version is recorded as inactive.
2. Text, headings, tables and page numbers are extracted.
3. Text is split along headings and paragraphs, up to about 512 tokens with a 64-token overlap [Proposed]. Tables stay whole where possible, and each chunk keeps its heading path.
4. Chunks and metadata are saved in PostgreSQL, and BGE-M3 vectors in ChromaDB under the same chunk IDs.
5. After all chunks are indexed, the version is activated and the previous one deactivated in one transaction. A failed document never becomes partly searchable.

### 9.3 Retrieval design

| Part | Design |
|---|---|
| **BM25** | Index built from active chunks in PostgreSQL and rebuilt when the active set changes. PostgreSQL's built-in text ranking is not BM25, so it is not used as a substitute. Library and tokenizer are pending [AD-04] |
| **Vector search** | BGE-M3 dense vectors with cosine distance, filtered to active document versions |
| **RRF** | Score = Σ 1 ÷ (60 + rank), summed over the lists in which a chunk appears. Implemented as a small, tested function |
| **Relevance check** | RRF scores show order, not relevance: even a poor result has a top rank. A separate check on the original similarity and BM25 results is therefore needed. Threshold pending [PC-20] |
| **Citations** | Document title, version, and section or page. Any cited ID that was not retrieved invalidates the output |

### 9.4 Consistency

- PostgreSQL is the source of truth for chunks and active versions. ChromaDB and the BM25 index can be rebuilt from it.
- Documents and queries use the same BGE-M3 model version, which is stored with the index. Changing it requires a full re-index.
- "No policy found" means a successful search with no relevant result. A search failure is handled as an error.
- ChromaDB runs as a server when more than one process needs it [AD-03].

---

## 10. GIS Architecture

### 10.1 Data flow

```mermaid
flowchart LR
    PIN["Map pin"] --> CONF
    GPS["Device GPS"] --> CONF
    ADDR["Address search"] --> GC["Geocoder, through the API"] --> CONF
    CONF["Citizen confirms pin"] --> API["API validates coordinates"]
    API --> PG[("PostGIS")]
    PG --> J["Ward and jurisdiction lookup"]
    PG --> N["Nearby complaints"]
    PG --> S["Nearby sensitive places"]
    J --> AG["Verification and Department Agents"]
    N --> AG2["Verification Agent"]
    S --> AG3["Prioritization Agent"]
    PG --> GJ["GeoJSON API"] --> MAP["Leaflet map with OpenStreetMap"]
```

### 10.2 Responsibilities

| Component | Responsibility |
|---|---|
| **Leaflet / React Leaflet** | Pin selection, complaint markers and boundary display |
| **OpenStreetMap** | Base map data, with required attribution |
| **Device GPS** | Optional starting location with accuracy in meters; requires permission |
| **Geocoding** | Address to coordinates, and coordinates to address |
| **PostGIS** | Storage, boundary checks, distances and spatial filtering |
| **GeoJSON** | Format for map data between API and frontend |

### 10.3 Spatial operations

| Need | Method |
|---|---|
| Find ward, zone or jurisdiction | Boundary covers the point, including points exactly on an edge (`ST_Covers`) |
| Find nearby complaints | Distance in meters (`ST_DWithin` on geography), with category, open status and time window. Values pending [PC-09] |
| Find nearby sensitive places | The same distance method, if data is supplied [PC-05] |
| Return map markers | Filter by visible area and dashboard filters, with a result limit |

Coordinates are stored in SRID 4326, and spatial columns have GiST indexes.

### 10.4 Ward and department jurisdiction

- Administrative areas (city, district, zone, ward) are stored with their type, parent and boundary. Which levels apply is pending official data [PC-03].
- Department responsibility is stored as a mapping from category to department, optionally limited to an area [PC-02].
- No matching area means the location is outside the boundary. Several matches at the same level, or a GPS accuracy radius crossing a boundary, mean the jurisdiction is unclear. Each case goes to review.

### 10.5 Provider rules

- All geocoding goes through the backend, which applies timeouts, caching where the provider permits it, and rate limits. Only coordinates or address text are sent, never citizen details.
- The public OpenStreetMap tile and Nominatim services have strict usage policies and no service guarantee. They are suitable for light development use, but production providers must be approved [AD-07].
- LLM-generated coordinates are refused. Output schemas for agents contain no coordinate fields.

---

## 11. HITL Architecture and Approval Workflows

### 11.1 Review sequence

```mermaid
sequenceDiagram
    participant G as LangGraph (worker)
    participant DB as PostgreSQL
    participant API as FastAPI
    actor S as Municipal Staff

    G->>DB: Create review task, set UNDER_REVIEW
    G->>DB: Interrupt and save checkpoint
    Note over G: No worker is held while waiting
    S->>API: Open review queue
    API-->>S: Complaint, evidence, AI output, citations, reason
    S->>API: Submit decision
    API->>API: Check role, task status and edited values
    API->>DB: Save decision, status, audit entry and resume job
    API-->>S: Decision accepted
    G->>DB: Claim resume job and load checkpoint
    G->>G: Validate decision and continue, or end
```

The decision is saved before the graph resumes. If the worker is unavailable, the decision is not lost and the run resumes later.

### 11.2 Decisions

| Decision | Status change | Workflow effect |
|---|---|---|
| Approve | `PROCESSING` (T7) | Continues with the next step |
| Edit | `PROCESSING` (T7) | Continues from the earliest step affected by the edit |
| Reject | `REJECTED` (T9) | Run ends |
| Confirm duplicate | `DUPLICATE` (T10) | Run ends; complaint linked to the primary |
| Request information | `NEEDS_INFO` (T8) | Waits for the citizen, then restarts from the Complaint Agent |
| Assign manually | `ASSIGNED` (T12) | No AI step; any paused run is closed |
| Decline reopening | `CLOSED` (T19) | No AI step |

**Where an edited run continues** [Proposed]

| Edited value | Continue from |
|---|---|
| Category or location | Verification Agent |
| Factor rating | Score recalculation, then Department Agent |
| Priority level | Next step after the review; the calculated score is kept |
| Department | Resolution Agent |
| Work order text | Work order creation |

If several values are edited, the earliest point applies. Earlier staff decisions remain in force when steps run again.

### 11.3 Types of review

| Review | Has a paused graph run? | Outcome |
|---|---|---|
| Trigger during the workflow | Yes | Resumes or ends the run |
| Final approval during the pilot [PC-08] | Yes | Creates the work order after approval |
| Processing failed before the graph started | No | Manual assignment, information request or rejection |
| Work order returned by an officer | No | Manual assignment, information request or rejection |
| Citizen requested reopening | No | Manual assignment with a new work order, or decline |

If staff request information when there is no paused run, the citizen's reply starts a new workflow run.

### 11.4 Controls

- Only Municipal Staff and Admin can decide review tasks, and the server checks this for each decision.
- Each task accepts one decision. A second reviewer is told that it has already been decided (EC-21).
- Edited values receive the same validation as AI output: staff cannot select an inactive department either.
- Rejections and overrides require a reason. Every decision is audited.
- Possible hazards are shown at the top of the queue. Escalation rules are pending [PC-07].

---

## 12. Database Architecture

### 12.1 Separation of data

| Store | Holds | Source of truth? |
|---|---|---|
| PostgreSQL + PostGIS | Records, boundaries, policy chunks, audit trail, configuration, checkpoints | Yes |
| ChromaDB | Policy chunk vectors and filter metadata | No; can be rebuilt |
| File storage | Original uploads and completion photos | Yes, for file content |

PostgreSQL stores no file content, and ChromaDB stores no complaint records.

### 12.2 Main relationships

```mermaid
erDiagram
    users ||--o{ complaints : submits
    departments ||--o{ users : employs
    categories ||--o{ complaints : classifies
    administrative_areas ||--o{ complaints : contains
    administrative_areas ||--o{ administrative_areas : "parent of"
    categories ||--o{ department_responsibilities : "mapped by"
    departments ||--o{ department_responsibilities : "responsible for"
    complaints ||--o{ complaints : "primary of duplicates"
    complaints ||--o{ complaint_files : has
    complaint_files ||--o{ file_extractions : produces
    complaints ||--o{ workflow_runs : "processed by"
    workflow_runs ||--o{ agent_runs : records
    complaints ||--o{ review_tasks : "reviewed in"
    complaints ||--o{ information_requests : has
    complaints ||--o{ priority_assessments : "scored by"
    complaints ||--o{ work_orders : generates
    departments ||--o{ work_orders : handles
    work_orders ||--o{ work_order_notes : has
    work_orders ||--o{ work_order_citations : cites
    policy_chunks ||--o{ work_order_citations : "cited in"
    policy_documents ||--o{ policy_versions : has
    policy_versions ||--o{ policy_chunks : "split into"
    complaints ||--o{ complaint_events : "has timeline"
    complaints ||--o| feedback : receives
```

### 12.3 Tables

| Group | Table | Key content |
|---|---|---|
| **Identity** | `users` | Email, password hash, role, department (officers only), active flag |
| **Reference** | `categories`, `departments` | Name, active flag |
| | `department_responsibilities` | Category, department, optional area |
| | `administrative_areas` | Type, name, parent, boundary (MultiPolygon, 4326) |
| | `sensitive_places` | Type and location. Created only if data is supplied [PC-05] |
| **Complaint** | `complaints` | Reference number, citizen, status, description, category, location (Point, 4326), location source and accuracy, area, current priority, primary complaint, idempotency key |
| | `complaint_files` | Storage key, type, size, checksum, purpose (complaint or completion evidence), optional work order |
| | `file_extractions` | Kind, content, quality flags, processor version |
| | `duplicate_candidates` | Possible match, distance, comparison, staff decision |
| | `information_requests` | Question, requester, reply, deadline |
| | `complaint_events` | Public timeline |
| | `feedback` | Rating and comment; one per complaint |
| **AI** | `workflow_runs` | Complaint, unique thread ID, graph version, status |
| | `agent_runs` | Agent, attempt, model, prompt version, duration, outcome, tokens, validated output, what the agent read, checked and decided |
| | `review_tasks` | Optional workflow run, step, reason, status, decision, edits, reviewer |
| | `priority_assessments` | Factor values, weights, configuration version, score, level, override and reason |
| **Work** | `work_orders` | Complaint, optional workflow run, department, status, content, priority, optional target date |
| | `work_order_notes` | Text and visibility (public or internal) |
| | `work_order_citations` | Work order and policy chunk |
| **Knowledge** | `policy_documents`, `policy_versions`, `policy_chunks` | Title, version, active flag, indexing status, chunk text, section, page |
| **Operations** | `config_versions` | Versioned weights, thresholds and limits |
| | `notifications` | Recipient, event, read time |
| | `audit_logs` | Actor, action, record, before and after values, reason, time |
| | `jobs` | PostgreSQL job table [AD-01] |
| **Checkpoints** | LangGraph-managed tables | Workflow state by thread ID |

### 12.4 Integrity rules

| Rule | Enforcement |
|---|---|
| One active work order per complaint | Partial unique index on complaint for `OPEN` and `IN_PROGRESS` |
| One work order per workflow run | Unique constraint |
| No repeated submission | Unique constraint on citizen and idempotency key |
| Officers have a department; other roles do not | Check constraint |
| A complaint cannot be its own duplicate | Check constraint; BR-05 is checked by the service |
| Complaint and work order status agree | Updated together in one transaction |
| Audit entries cannot change | The application database account may only insert and read them |
| Reference data in use is kept | Deactivated, never deleted |

### 12.5 Indexes and access

- B-tree indexes cover the main filters: status, category, department, creation date and citizen.
- GiST indexes cover locations and boundaries.
- Schema changes are made only through versioned migrations. Alembic is the migration tool [AD-15].
- The connection limit is shared among API instances, workers and checkpointing, and must be sized together.

---

## 13. File and Evidence Storage

All file access goes through one storage interface. The backend behind it is pending [AD-08].

| Content | Uploaded by | Used for |
|---|---|---|
| Complaint images, audio, PDF and DOCX | Citizen | Processing, review, work order evidence |
| Completion photos | Department Officer | Optional proof of completed work (FR-40) |
| Policy documents | Admin | RAG ingestion and citation source |

**Upload sequence**

1. Check the request size, then stream the file instead of loading it fully into memory.
2. Verify the actual content type, extension and size.
3. Generate a random storage name. The original filename is kept only as display metadata.
4. Store the file and calculate its checksum.
5. Save metadata with the complaint in one database transaction. If it fails, delete the stored file. A scheduled job removes anything missed.

**Download:** the API checks access to the related complaint, then streams the file or issues a short-lived link, depending on the approved backend. Files are sent with a fixed content type and protection against browser type-guessing.

**Before and after evidence:** each file records its purpose and work order, so original and completion photos can be shown side by side. Automated comparison is not in the MVP [AD-12].

**Retention and malware scanning:** pending [PC-16, AD-14].

---

## 14. API and Frontend-Backend Communication

### 14.1 Conventions

- REST over HTTPS, JSON bodies, and multipart form data for uploads.
- Versioned under `/api/v1`. OpenAPI documentation is generated by FastAPI.
- Lists use pagination, filters and sorting. Map data uses GeoJSON.
- Times are stored and sent in UTC, and displayed in local time.

### 14.2 Main resources

| Resource | Operations | Roles |
|---|---|---|
| `/auth` | Register, log in, log out, recover password, current user | Everyone |
| `/complaints` | Submit | Citizen |
| | List and view | All roles, limited by access scope |
| `/complaints/{id}/timeline` | View | All roles, limited by access scope |
| `/complaints/{id}/information-reply`, `/withdraw`, `/feedback`, `/reopen` | Act on own complaint | Citizen |
| `/complaints/{id}/close` | Close a resolved complaint | Citizen (own), Staff, Admin |
| `/files/{id}` | Download | All roles, limited by access scope |
| `/reviews`, `/reviews/{id}/decision` | View queue, decide | Staff, Admin |
| `/work-orders` | View | Staff, Officer (own department), Admin |
| `/work-orders/{id}/start`, `/notes`, `/complete`, `/return` | Update | Officer (own department) |
| `/geo/search`, `/geo/reverse` | Geocode | Signed-in users, rate limited |
| `/geo/complaints` | Map data | Staff, Officer (own department), Admin |
| `/analytics` | Dashboard data | Staff, Officer (own department), Admin |
| `/notifications` | List, mark as read | Own only |
| `/admin/users`, `/categories`, `/departments`, `/policies`, `/config`, `/audit` | Manage or view | Admin |

Status changes use named actions, such as `/start` or `/withdraw`. No endpoint accepts an arbitrary status value.

### 14.3 Responses

| Code | Use |
|---|---|
| 201 | Complaint created; processing continues in the background |
| 202 | Review decision or reply accepted; the workflow will resume |
| 401, 403 | Not signed in; action not allowed for the role |
| 404 | Not found, or outside the user's access scope |
| 409 | Invalid transition, or review task already decided |
| 413, 415, 422 | Too large, unsupported type, validation errors |
| 429, 503 | Rate limited; required service unavailable |

Every error contains a code, a plain message, field details where relevant and a request ID.

---

## 15. Security, RBAC, Logging and Error Handling

### 15.1 Authentication and authorization

Each protected request passes through these checks:

1. **Token:** verify signature, expiry and fixed algorithm.
2. **User:** load the account and confirm it is active. The current role comes from the database, so changes apply immediately (FR-03).
3. **Permission:** confirm that the role allows the action. Deny by default.
4. **Scope:** limit database queries to own, department or all records. Out-of-scope records return 404.

Passwords use a modern salted hash. Tokens are stored in a secure `HttpOnly` cookie with CSRF protection [AD-02, approved].

### 15.2 Main threats and controls

| Threat | Controls |
|---|---|
| Access to another user's records | Scope filters in data access, 404 responses, automated tests for every role |
| Malicious files | Content checks, size and decompression limits, generated names, no execution |
| Prompt injection | Untrusted content separated from instructions, fixed tools per agent, schema checks, Python routing and scoring |
| Invented facts | Database checks for departments, retrieved-only citations, no LLM coordinates |
| SQL injection | Parameterized queries only |
| Cross-site scripting | Plain-text rendering, content security policy |
| Credential attacks and spam | Rate limits, generic login errors |
| Leaked secrets | Environment variables, `.env.example` placeholders, secret scanning |
| Personal data sent to LLMs and Sarvam | Names, contact and account data excluded; recognizable phone numbers and emails in text are masked [Proposed] |

Images and free text can still contain personal information, such as faces, vehicle numbers or names. Approval to send them to external providers is required before real data is used [PC-16].

### 15.3 Logging and audit

| | Application logs | Audit trail | Agent runs |
|---|---|---|---|
| **Purpose** | Operation and debugging | Accountability | AI quality and cost |
| **Stored in** | Structured log output | PostgreSQL, append-only | PostgreSQL |
| **Contains** | Request or complaint ID, event, duration, error | Actor, before and after values, reason | Model, prompt version, tokens, outcome |
| **Never contains** | Secrets, tokens, complaint text, unnecessary personal data | Secrets | Secrets, citizen identity |

The request ID is passed to background jobs, so one complaint can be followed across the API and the worker. External AI tracing services are not part of the approved stack and would also receive complaint content, so they stay disabled.

### 15.4 Error handling

| Error type | Handling |
|---|---|
| Validation | Field-level response; not retried |
| Temporary external failure | Timeout, then limited retries with increasing delays |
| Invalid AI output | Limited retries, then staff review |
| Invalid transition or concurrent update | 409 response with current status |
| Unexpected error | Generic message with request ID; details only in logs |
| Repeated job failure | Job marked failed, administrators can see it, complaint sent to staff review |

### 15.5 Complaint lifecycle

The lifecycle service enforces the statuses and transitions in Section 8 of `PROJECT_REQUIREMENTS.md`:

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED
    SUBMITTED --> PROCESSING: Worker starts
    PROCESSING --> NEEDS_INFO: Details missing
    NEEDS_INFO --> PROCESSING: Citizen replies
    NEEDS_INFO --> UNDER_REVIEW: Deadline passed
    PROCESSING --> UNDER_REVIEW: Review trigger
    UNDER_REVIEW --> PROCESSING: Approved or edited
    UNDER_REVIEW --> NEEDS_INFO: Staff ask citizen
    PROCESSING --> ASSIGNED: Work order created
    UNDER_REVIEW --> ASSIGNED: Manual assignment
    ASSIGNED --> IN_PROGRESS: Officer starts
    ASSIGNED --> UNDER_REVIEW: Officer returns
    IN_PROGRESS --> UNDER_REVIEW: Officer returns
    IN_PROGRESS --> RESOLVED: Work completed
    RESOLVED --> CLOSED: Confirmed or closed
    RESOLVED --> UNDER_REVIEW: Reopen requested
    UNDER_REVIEW --> CLOSED: Reopen declined
    UNDER_REVIEW --> REJECTED: Staff reject
    UNDER_REVIEW --> DUPLICATE: Staff confirm
    CLOSED --> [*]
    REJECTED --> [*]
    DUPLICATE --> [*]
```

A citizen can also move a complaint to `WITHDRAWN` from `SUBMITTED`, `PROCESSING`, `NEEDS_INFO` or `UNDER_REVIEW`, if no work order has ever been assigned (T18).

| Stage | Performed by |
|---|---|
| `SUBMITTED` to `ASSIGNED` | LangGraph workflow, citizen replies and staff reviews |
| `ASSIGNED` to `CLOSED` | Officers, citizens and staff through domain services |

---

## 16. Monitoring, Analytics and Deployment

### 16.1 Analytics

The analytics service queries PostgreSQL directly. The frontend receives only aggregated or scoped data through the API.

| View | Source | Scope |
|---|---|---|
| Counts by status, category, department and priority | `complaints`, `work_orders` | MVP |
| Complaint map with filters | `complaints` with PostGIS | MVP |
| Volume, backlog, median assignment and resolution times | `complaints`, `complaint_events` | MVP |
| Review rate, override rate by agent, returned work orders | `review_tasks`, `agent_runs`, `work_orders` | MVP |
| SLA compliance | Requires confirmed rules [PC-06] | Future |
| Heatmaps, prediction and export | Not designed | Future |

Precomputed summaries are added only if direct queries miss the 3-second target (NFR-10).

### 16.2 System monitoring

| Signal | Why it matters |
|---|---|
| API error rate and response time | User experience |
| Waiting jobs and age of the oldest job | Worker is stopped or overloaded |
| Workflow duration and failures by agent | AI reliability |
| Open review tasks and their age | Staff workload |
| LLM errors, latency and tokens | Provider problems and cost |
| Database connections and storage | Capacity |
| Last successful backup | Recovery readiness |

The health endpoint reports whether the service is running and can reach its required dependencies. Monitoring and alerting tools are pending [AD-10].

### 16.3 Deployment view

```mermaid
flowchart TB
    U["Browser"] -->|HTTPS| RP["HTTPS entry point"]
    RP --> WEB["Static React build"]
    RP --> API["FastAPI: one or more instances"]
    subgraph PRIV["Private network"]
        API
        W["Worker: one or more instances"]
        DB[("PostgreSQL + PostGIS")]
        CH[("ChromaDB")]
        FS[("File storage")]
    end
    API --> DB
    API --> FS
    W --> DB
    W --> CH
    W --> FS
    W --> EXT["Gemini and Claude APIs"]
    API --> GEO["Geocoding provider"]
    U --> TILES["Map tile provider"]
```

| Topic | Design |
|---|---|
| Network | Only the HTTPS entry point is public |
| API | Stateless; more instances can be added |
| Worker | Scaled separately. It loads BGE-M3, so it needs considerably more memory than the API, and possibly a GPU |
| Configuration | Environment variables; separate values and credentials for each environment |
| Releases | Run compatible database migrations first, then update the worker and API |
| Backups | Daily PostgreSQL and file storage backups, with tested restores. ChromaDB can be rebuilt |
| Hosting, containers and CI/CD | Pending [AD-10] |

### 16.4 Scaling path

Apply these only when measurements show a need:

1. Add worker instances for processing backlogs.
2. Add API instances for request load.
3. Add precomputed summaries or a database read replica for dashboard load.
4. Consider parallel agent execution, which requires approval (AI-13).

---

## Appendix A: Architecture Decisions Pending Confirmation

Recommendations are **[Proposed]** and not yet approved. Decided items should be recorded here and in `CLAUDE.md`.

| ID | Decision | Recommendation | Related |
|---|---|---|---|
| AD-01 | Background job mechanism | **Approved:** PostgreSQL job table: durable, transactional, no new technology | PC-18 |
| AD-02 | Browser token storage | **Approved:** secure, `HttpOnly`, `SameSite` cookie with CSRF protection. Scripts cannot read it, and it works for image requests | FR-02 |
| AD-03 | ChromaDB mode | **Approved:** server mode, since embedded mode should not be shared by several processes | PC-18 |
| AD-04 | BM25 library and tokenizer | In-memory index built from PostgreSQL chunks, using LangChain's BM25 retriever or its underlying library. The tokenizer must suit the supported languages | PC-15 |
| AD-05 | OCR engine and languages | **Closed:** OCR is part of Sarvam Document AI Parse. Languages remain pending under PC-15 | PC-15 |
| AD-06 | PyMuPDF licence | **Closed:** PyMuPDF is no longer used, so its AGPL licence does not apply | Legal |
| AD-07 | Map tile and geocoding providers | Choose a provider with production terms, based on OpenStreetMap data | PC-18 |
| AD-08 | File storage backend | Storage interface with a local private volume for development; production backend depends on hosting | PC-18 |
| AD-09 | LLM for each agent | Compare candidates on the evaluation set before choosing | PC-18, PC-20 |
| AD-10 | Hosting, containers, CI/CD and monitoring tools | Decide together, based on the municipality's infrastructure and data location rules | PC-16, PC-18 |
| AD-11 | Historical complaints in RAG | Exclude. Duplicate detection already uses PostGIS and structured data | AI-14, PC-16 |
| AD-12 | AI comparison of before and after photos | Exclude from the MVP. Store the photos so that it can be added later | FR-40 |
| AD-13 | Social media, SMS, IVR and call center intake | Exclude from the MVP. New channels can later use the same submission service | PC-13 |
| AD-14 | Malware scanning of uploads | Decide before production, since staff open files supplied by the public | NFR-03 |
| AD-15 | ORM, migration tool and repository layout | **Approved:** SQLAlchemy 2, GeoAlchemy2 and Alembic. Layout is in `IMPLEMENTATION_PLAN.md`, Section 4.1 | PC-18 |
| AD-16 | Delivery of status updates to the browser | **Approved:** polling for the MVP; consider server push only if needed | FR-46 |

## Appendix B: Requirements Traceability

| Architecture section | Requirements covered |
|---|---|
| 4. Frontend | FR-05 to FR-10, FR-43 to FR-54, NFR-17 to NFR-19 |
| 5. Backend | FR-01 to FR-04, FR-57 to FR-60, NFR-11, NFR-12, NFR-20 |
| 6. Multimodal processing | FR-12 to FR-17, EC-01 to EC-04 |
| 7. LangGraph | AI-06 to AI-13, NFR-13, NFR-14, EC-20, EC-22 |
| 8. Agents | AI-01 to AI-05, AI-29, FR-18 to FR-37 |
| 9. RAG | AI-14 to AI-19, FR-58, EC-16 |
| 10. GIS | AI-20 to AI-23, FR-06, FR-25, FR-26, EC-08 to EC-11 |
| 11. HITL | AI-24 to AI-28, EC-21, T5 to T10, T12, T19 |
| 12 and 13. Data and files | FR-14 to FR-16, FR-38, BR-01 to BR-13, EC-26 |
| 14 and 15. API and security | Section 7 permissions, Section 8 lifecycle, NFR-01 to NFR-06, NFR-15, NFR-22 |
| 16. Monitoring and deployment | FR-50 to FR-56, NFR-07 to NFR-10, NFR-16 |
