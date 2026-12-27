# Architecture — Dellivery NDR Rescue

## 1. System overview

The pilot is a modular Python application with a React operations/customer interface. The TMS is the authoritative source for shipment state; PostgreSQL owns local conversation and workflow state. Redis coordinates TMS request budgets. An LLM interprets customer messages but cannot directly authorize transport actions.

```mermaid
flowchart LR
    TMS["Mock TMS API"]
    W["Supervised periodic worker"]
    A["FastAPI REST API"]
    G["LangGraph conversation agent"]
    P["Deterministic validation and brand policy"]
    X["Action executor / reconciliation"]
    DB[("PostgreSQL / Neon")]
    R[("Redis / Upstash")]
    L["Gnani primary / Groq fallback"]
    UI["React ops console / Vercel"]
    CHAT["Signed customer web chat"]
    E["Automated evaluator"]
    TMS -->|Paginated NDR polling| W
    W -->|Import, activate, reminders, handoff| DB
    W -->|Recovery jobs| X
    UI <-->|Bearer-authenticated REST| A
    CHAT <-->|Signed session REST| A
    E <-->|Exact eval hooks| A
    A <--> G
    G <-->|Masked input / intent| L
    G --> P
    P -->|Confirmed proposal| X
    X <-->|Idempotent write + state read-back| TMS
    G <--> DB
    X <--> DB
    A <--> DB
    W <--> R
    X <--> R
```

Render hosts FastAPI and a single supervised background worker in one Uvicorn process. On shutdown the lifespan cancels the background task and disposes resources. This deployment is deliberately cost-conscious; an independent always-running worker is preferable for real operations.

## 2. Main workflows

### NDR ingestion and outreach

1. Periodically fetch open NDR events from the TMS using pagination and a shared Redis rate limiter (configured at 25 requests/minute, below the 30/minute sandbox limit).
2. Persist tenant-scoped shipments and events; uniqueness constraints make repeat imports safe.
3. Activate pending NDRs in bounded batches, look up brand policy and select a reason/language-appropriate opening.
4. Store outbound messages and timeline events, make the conversation available in the customer channel and ops list.
5. Seed durable reminder, handoff and recovery jobs. Send at most one reminder when eligible; route unresolved cases to operations instead of endlessly contacting the customer.

The web channel represents simulated outbound contact. It does not send real WhatsApp messages or prove a customer received a notification.

### Customer message and write-back

```mermaid
flowchart TD
    I["Incoming customer message"] --> S["Safety, opt-out, language and control check"]
    S -->|STOP| O["Record opt-out; stop outreach"]
    S -->|Human owns conversation| H["Persist for ops; no autonomous action"]
    S -->|Abuse or off-topic| F["Close politely or redirect / hand off"]
    S -->|Eligible| C["Classify using local rules and masked LLM fallback"]
    C --> D["Extract required fields and validate policy"]
    D -->|Missing or invalid information| Q["Ask for clarification"]
    D -->|Valid proposal| B["Present structured proposal and ask for confirmation"]
    B -->|Customer confirms current proposal| X["Persist authorized action and stable idempotency key"]
    X --> T["Call TMS and read authoritative shipment state"]
    T -->|Confirmed success| U["Update local state and timeline; reply"]
    T -->|Uncertain response| R["Persist UNKNOWN; reconcile / retry same key"]
```

Reason-specific handling covers unreachable customers, incorrect/incomplete address, refusal/not ordered and other cases as supported by the pilot. The rules constrain delivery dates and slots (today through three days ahead, no Sunday; morning/afternoon/evening). Address changes require a valid/serviceable pincode check; clarification is preferred to inventing missing information. Prepaid handling requests supported payment-mode changes rather than claiming money has been collected. Never promise discounts, refunds or free delivery.

### Evaluation path

The unauthenticated-to-ops evaluator endpoints are gated by `ENABLE_EVAL_ROUTES`. The first endpoint receives an AWB and evaluator-specific TMS key, reads the actual NDR, imports it under the matching tenant, starts the conversation and stores an encrypted evaluation credential. The follow-up endpoint resolves the conversation ID, loads the credential and processes the customer turn through the same conversation/action pipeline. Test hooks return the specified message shapes and wait for applicable synchronous write-back. A network-uncertain action is recorded honestly rather than inventing a success.

## 3. Relational data model

```mermaid
erDiagram
    TENANTS ||--o{ SHIPMENTS : scopes
    TENANTS ||--o{ NDR_EVENTS : scopes
    SHIPMENTS ||--o{ NDR_EVENTS : reports
    NDR_EVENTS ||--o{ CONVERSATIONS : opens
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ TMS_ACTIONS : authorizes
    SHIPMENTS ||--o{ TIMELINE_EVENTS : records
    TENANTS ||--o{ OPT_OUTS : respects
    CONVERSATIONS ||--o{ SCHEDULED_JOBS : schedules
    TENANTS ||--o{ BRAND_CONFIGS : configures
    CONVERSATIONS ||--o| EVAL_CREDENTIALS : uses
```

Logical relationships reflect workflow ownership; see SQLAlchemy models and Alembic migrations for exact field types and physical constraints.

| Table | Responsibility / identity |
|---|---|
| tenants | Tenant identity associated with sandbox credentials |
| shipments | AWB, brand, delivery/payment/address state; unique tenant + AWB |
| ndr_events | Original failure reason and details; unique tenant + NDR event |
| conversations | Ownership, language, structured state, current proposal/version, lifecycle timestamps |
| messages | Ordered customer, agent and human messages |
| tms_actions | Action type/payload, proposal version, stable idempotency key, attempts/status/errors |
| timeline_events | Shipment-level audit events (actor, type, timestamp and details) |
| opt_outs | Tenant-scoped hashed customer opt-out identity; unique tenant + customer |
| scheduled_jobs | Durable reminder/handoff/recovery jobs; unique conversation + job type |
| brand_configs | Tenant-scoped brand tone, languages and allowed actions; unique tenant + brand |
| eval_credentials | Encrypted TMS key associated with evaluator conversation |

## 4. Idempotency and failure handling

A timeout or 500 does not prove the TMS write failed: it may have succeeded before the response was lost. The application persists a stable idempotency key for the confirmed proposal, constrains duplicate actions, checks authorization again at execution time and preserves the same key on retries.

```mermaid
sequenceDiagram
    participant C as Customer
    participant A as Action executor
    participant D as PostgreSQL
    participant T as TMS
    C->>A: Confirm current proposal
    A->>D: Persist action PENDING / stable key
    A->>T: Write with idempotency key K
    T--xA: Response lost or error
    A->>D: Record UNKNOWN and timeline
    Note over A,D: Do not create a new action/key
    A->>T: Reconcile or retry with same K
    A->>T: Read authoritative shipment
    T-->>A: Current state
    A->>D: Persist result and timeline
```

Retries are bounded and use backoff; Redis protects the vendor request budget across callers. Pagination reads all relevant pages. Concurrency controls and uniqueness constraints protect local duplicate operations; ambiguous actions are recoverable and should not be described as successful until acknowledged/reconciled. The network and database are not one atomic transaction, so this is an idempotent workflow, not a claim of distributed exactly-once delivery.

## 5. Safety and system boundaries

- Ops bearer authentication on operations APIs; signed scoped expiring customer chat access.
- Per-tenant filtering and configurations; encrypted evaluator TMS credentials.
- Mask phone/address and other sensitive text before third-party LLM prompts; never log API credentials or raw SQL parameters. Keep sensitive structured input within trusted application processing when required to update TMS.
- The LLM can classify intent but deterministic rules validate the proposed action, confirmation, current ownership and brand policy. No arbitrary LLM-generated TMS API calls.
- STOP overrides normal outreach; persist opt-out, prevent subsequent reminders. Explicit refusal is closed politely; ambiguous requests should be clarified, not converted to an unsolicited action.
- Public web UI must not embed ops tokens or provider secrets. Eval routes are enabled only for the sandbox judging environment; deployment should add abuse controls and limit exposure in a real rollout.
- The current token-based ops access is a pilot simplification, not a full multi-user RBAC/SSO design.

## 6. Trade-offs and decisions

| Decision | Benefit | Limitation / next step |
|---|---|---|
| Python + LangGraph instead of Node orchestrator | Explicit typed state transitions and testable policy boundaries | Additional runtime, orchestration and dependency complexity |
| PostgreSQL instead of MongoDB | Relational constraints, transactions, auditability and job/action uniqueness | Schema migrations and connection management |
| Redis shared rate limiter | Vendor budget coordination across API and worker | Redis dependency; fail safely if limiter unavailable |
| Polling instead of webhook | Works with sandbox without provisioning a webhook | Detection delay and volume; backpressure and webhook integration for production |
| Deterministic rules + primary/fallback LLM | Lower latency/cost for known intents; safer structured action path | Language ambiguity and false classifications; evaluate each language and improve |
| Confirmation before write-back | Prevents unauthorized or wrong reschedules | Extra customer turn may reduce completion rate |
| Web WhatsApp-style channel | Demo without phone number/provider approval | Not actual outbound WhatsApp, delivery receipts or voice |
| Single Render process with supervised worker | Low-cost submission-friendly deployment | Worker stops on free-service sleep, no independent scaling; migrate to always-on worker |
| Durable action/job records | Recovery and auditable timeline | Reconciliation and concurrency complexity; require fault-injection tests |

## 7. Metrics and rollout

Track contacted = conversations with a contact timestamp (simulated outreach in this pilot), resolved = conversations with a resolution timestamp, rescued = recovery outcomes according to the ops metric definition, rescued percent = rescued/contacted, and median time from contact to resolution. These are operational proxies. Verified re-attempt delivery rate and actual RTO reduction require later courier outcomes. G1 cost-per-correct-recovery-action estimates are not actual cost-per-delivered shipment.

Week 1: compare pilot vs control brands and segment by NDR reason, language, attempt, and COD amount. Measure contact latency, response rate, confirmation conversion, recovery success, RTO, opt-outs, invalid address rate, duplicate-action incidents, latency and error rate, human handoff and LLM cost. Investigate every wrong reschedule, preserve the audit trail, stop or constrain the affected action path, notify operations, and correct only through authorized TMS processes.

## 8. Known limitations

Free-tier service availability, imperfect multilingual outcome accuracy, simulated customer channel, no verified real-world delivery savings, no outbound voice, demo token rather than individual employee identities, and no claimed full coverage of hidden evaluation cases. Current deployment is suitable for a sandbox pilot; a real rollout requires always-on scheduling, proper communication consent, dedicated worker monitoring, security/privacy review, and production reconciliation testing.

## Public demo isolation

The opt-in public demo code authorizes only explicitly allowlisted GET operations. Requests use a synthetic in-memory read service with no database, Redis, TMS or LLM access. The private ops token and evaluator routes retain their original behavior. All mutation and customer-session creation endpoints reject demo access. Demo metrics and transcripts are illustrative, not live pilot results.
