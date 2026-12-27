# Dellivery NDR Rescue

## Public demo access

### Public demo login

- Visit https://pragyansh-dellivery-ndr-rescue.vercel.app/ and enter **dellivery-demo**.
- This intentionally public code opens a read-only dashboard showing six fictional shipments, example metrics, synthetic conversations, timelines and brand settings. It does not access the pilot database or write to the TMS.
- Takeover, chat-session creation, human messages and brand changes require the private ops token. Automated evaluation endpoints still use the evaluator's own TMS sandbox key and the real agent.
- Enable with `OPS_DEMO_ENABLED=true` on Render. Disable by setting it to false. Never set the private `OPS_API_TOKEN` to the public demo code.


A multilingual, WhatsApp-style delivery recovery agent and operations console for the India AI Open Forward Deployed Engineer build challenge.

## Live demo

| Resource | Link |
|---|---|
| Operations console | https://pragyansh-dellivery-ndr-rescue.vercel.app/ |
| Backend API | https://dellivery-ndr-rescue-ol7s.onrender.com/ |
| Swagger / OpenAPI | https://dellivery-ndr-rescue-ol7s.onrender.com/docs |
| Health | https://dellivery-ndr-rescue-ol7s.onrender.com/health |
| Readiness | https://dellivery-ndr-rescue-ol7s.onrender.com/ready |
| Architecture | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Discovery | [docs/discovery.md](docs/discovery.md) |

### Demo access / test login

- The operations console prompts for the access token configured as `OPS_API_TOKEN` on the backend. An evaluator-specific demo token should be supplied privately through the submission or organizer-approved channel. No live credentials are published in this repository.
- Open the ops console and enter the supplied token; select an NDR and open its conversation. Use the customer-session action to obtain a signed customer chat link, and open it in another tab/incognito window to play the customer.
- The chat is a web simulation of WhatsApp, not a connection to the real WhatsApp Business API. It uses sandbox shipments only.
- Automated evaluators do not need the ops token. The two evaluation endpoints below accept the stipulated request format and use the evaluator's own TMS sandbox credentials.
- Render's free web service can cold-start after inactivity. Wait for readiness and reload if needed. The embedded worker does not run while the service is asleep. Always-on operation is a production follow-up, not a guarantee of this free deployment.

## Problem and outcome

Dellivery serves roughly 2,000 D2C brands. About 18% of COD orders fail their first delivery attempt. The 40-person NDR (non-delivery report) desk has historically reached only about 35% of affected customers, often too late. Each return-to-origin (RTO) costs a brand approximately INR 150–200. The pilot automates outreach, collects explicit customer decisions, safely updates the transport management system (TMS), and hands exceptions to operations.

The client targets first contact within 30 minutes, a four-week pilot RTO rate below 24% (from 31%), re-attempt success above 70%, and median resolution below two hours. These are **targets**, not measured production results.

## Stack

- React / Vite, React Router, TanStack Query; web chat and ops console (Vercel).
- Python 3.13.5 (local tested runtime), FastAPI, LangGraph, SQLAlchemy async / asyncpg and Alembic (Render).
- PostgreSQL (Neon), Redis (Upstash), HTTP TMS integration.
- Gnani Evon v3.5 primary, Groq fallback and deterministic local intent/safety rules.

## Local setup (Windows PowerShell)

Prerequisites: Git, Python 3.13, a Node.js release compatible with Vite 8 (Node 24 recommended), PostgreSQL, Redis, and sandbox TMS credentials. No paid messaging account is needed for the web-channel demo.

```powershell
git clone https://github.com/pragyanshgupta001/dellivery-ndr-rescue.git
cd dellivery-ndr-rescue
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Create a PostgreSQL database for development and a **different** database for integration tests. Start a local Redis instance or use a dedicated Redis database for development. Populate `backend/.env` using the supplied `.env.example`. Generate your own sandbox tenant through the official TMS sandbox (`POST /v1/sandbox/tenants`) if you do not already have one; use only the supplied sandbox, not a real carrier account.

### Backend environment

| Variable | Example / purpose |
|---|---|
| DATABASE_URL | `postgresql+asyncpg://USER:PASSWORD@localhost:5432/dellivery_ndr` |
| REDIS_URL | `redis://localhost:6379/0` |
| FRONTEND_URL | `http://localhost:5173` |
| TMS_BASE_URL | `https://d2fx6o52qv8n2b.cloudfront.net` |
| TMS_API_KEY | Own sandbox API key |
| TMS_RATE_LIMIT / TMS_MAX_RETRIES | `25` / `3` |
| GNANI_API_KEY / GROQ_API_KEY | Own model provider credentials; never commit |
| GNANI_MODEL | `evon-v3.5` |
| GROQ_MODEL | Use the available configured fallback model |
| LLM_PRIMARY_PROVIDER / LLM_FALLBACK_PROVIDER | `gnani` / `groq` |
| CUSTOMER_HASH_SECRET | Random private secret for customer hashing |
| OPS_API_TOKEN | Random private operations bearer token |
| CHAT_TOKEN_SECRET | Random private signing secret for customer chat |
| CHAT_TOKEN_TTL_SECONDS | `28800` |
| ENABLE_EVAL_ROUTES | `true` for evaluation; otherwise `false` |
| EVAL_KEY_ENCRYPTION_KEY | Private encryption key in the format expected by the credential cipher |
| WORKER_ENABLED | `false` initially; `true` to run periodic jobs |
| WORKER_AUTO_RECOVER | `false` initially; enable after verifying recovery on the sandbox |
| WORKER_POLL_SECONDS / WORKER_TICK_SECONDS | `300` / `30` |
| WORKER_CONTACT_BATCH_SIZE / WORKER_JOB_BATCH_SIZE | `5` / `20` |
| WORKER_REMINDER_MINUTES / WORKER_HANDOFF_MINUTES | `60` / `60` |
| WORKER_RECOVERY_MAX_ATTEMPTS | `3` |

Generate random private token/signing values with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. For the credential cipher, check `app/core/encryption.py` for the required key format. Do not reuse credentials across environments. Percent-encode reserved characters in database passwords. Fill in required numeric settings even if the example file leaves them blank.

```powershell
python -m alembic upgrade head
python -m scripts.import_ndrs --limit 5
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Importing NDRs reads sandbox data and persists it locally. The worker can poll and activate conversations when enabled. Do not launch a separate worker alongside the lifespan-managed worker unless deliberately coordinating that deployment.

In a second terminal:

```powershell
cd dellivery-ndr-rescue/frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

Set `VITE_API_BASE_URL=http://localhost:8000` in the frontend environment. Open http://localhost:5173. To check the production build, run `npm run build`.

## Mandatory automated evaluation contract

The test hooks are enabled by `ENABLE_EVAL_ROUTES=true`. They read the NDR from the TMS using the supplied key, start the correct conversation and return the agent's messages. The next endpoint processes a customer turn including any applicable write-back before responding. Evaluator credentials are encrypted for continued turns.

### Start a conversation

```http
POST /api/eval/conversations
Content-Type: application/json
```

```json
{"awb":"YOUR_SANDBOX_AWB","tms_api_key":"YOUR_SANDBOX_KEY"}
```

Response shape:

```json
{"conversation_id":"<uuid>","messages":[{"text":"<agent message>"}]}
```

### Send a customer message

```http
POST /api/eval/conversations/{id}/messages
Content-Type: application/json
```

```json
{"text":"Can you deliver tomorrow morning?"}
```

Response shape:

```json
{"messages":[{"text":"<agent reply>"}]}
```

Use the returned conversation UUID for subsequent turns. Confirm a proposal only after reading its details. Use a date/slot allowed by the policy, and check the resulting TMS shipment with the same sandbox key. No real customer data is necessary.

### Other API surfaces

| Method and path | Purpose |
|---|---|
| GET /health, /ready | Liveness and database readiness |
| GET /api/ops/metrics | Operations metrics |
| GET /api/ops/ndrs | Filtered NDR list |
| GET /api/ops/conversations/{id} | Conversation details |
| GET /api/ops/shipments/{id}/timeline | Shipment timeline |
| POST /api/ops/conversations/{id}/takeover | Human takeover |
| POST /api/ops/conversations/{id}/release | Return control to agent |
| POST /api/ops/conversations/{id}/messages | Human message |
| POST /api/ops/conversations/{id}/customer-session | Signed chat access |
| GET /api/chat/{id} | Customer chat read |
| POST /api/chat/{id}/messages | Customer message |
| GET /api/ops/brands | List brands |
| GET /api/ops/brand-config?brand=... | Read brand policy |
| PUT /api/ops/brand-config?brand=... | Update brand policy |

Ops routes require a bearer token; customer routes require signed conversation access. See Swagger for the complete schemas.

## Feature status

| Requirement | Implementation / status |
|---|---|
| M1 Discovery | Discovery and pilot scope documented; business KPIs defined. |
| M2 TMS client | Pagination, bounded retries/backoff, Redis-based rate limiting, persisted idempotency keys and uncertain-write handling. |
| M3 Conversation agent | Reason-specific opening, English/Hindi/Hinglish/Tamil, structured confirmation, slot/address/landmark/prepaid handling, opt-out, abuse/refusal and reminder/handoff. Language coverage is imperfect and should be benchmarked. |
| M4 Write-back & timeline | Explicitly confirmed structured action, policy validation, TMS read-back, persisted action status and timeline. |
| M5 Ops console | NDR list, search/filtering, conversation view, customer-session link, takeover/release, metrics and brand settings. |
| M6 Safety | PII masking, hashed customer identity, scoped tokens, no refund/discount promises, opt-out, sanitized errors. |
| G1 Evaluation | Offline/online evaluation work for the supplied 300-conversation dataset; provider-cost and recovery-action estimates. Not a measurement of actual delivery success. |
| G2 Brand configuration | Tenant-scoped configuration, tone/language/allowed-action policies and ops management UI. |
| Bonus | Pincode validity/serviceability integration and multilingual/script responses. Voice and real WhatsApp are not implemented. |

Status describes implementation, not independently verified performance against hidden tests.

## Tests and evaluation

Run regression tests from the backend directory with a disposable local database, never the live Neon database. The integration fixtures explicitly require the main and test database names to differ.

```powershell
$env:DATABASE_URL = "postgresql+asyncpg://USER:PASSWORD@localhost:5432/dellivery_ndr"
$env:TEST_DATABASE_URL = "postgresql+asyncpg://USER:PASSWORD@localhost:5432/dellivery_ndr_test"
$env:REDIS_URL = "redis://localhost:6379/0"
$env:WORKER_ENABLED = "false"
$env:WORKER_AUTO_RECOVER = "false"
python -m pytest -q
```

The development regression suite collected 231 tests during deployment troubleshooting. A local database configuration issue was corrected; this README does not assert a specific final passing count without the final test output. Inspect the repository's `backend/evaluation/` scripts for the evaluation CLI and available modes (`--help` on the runner).

The pilot supplies 2,000 NDR events and 300 labeled conversations, including 21 no-reply cases. A historical early offline benchmark measured 130/279 overall checks passing (46.59%) and 123/224 structured outcomes (54.91%). Subsequent work addressed failure groups including address parsing, refusal, refund detection, prepaid and reminders; a fresh evaluation is needed to report a final score. Do not treat the old baseline as the current result or assume a successful recovery action guarantees delivery.

## Deployment

- Vercel: root `frontend`, Vite, install `npm ci`, build `npm run build`, output `dist`, `VITE_API_BASE_URL=https://dellivery-ndr-rescue-ol7s.onrender.com`. SPA routing is handled by `frontend/vercel.json`.
- Render: root `backend`, Python runtime, install backend requirements; apply Alembic migrations against Neon before using the service. Set `FRONTEND_URL=https://pragyansh-dellivery-ndr-rescue.vercel.app`.
- Neon: use `postgresql+asyncpg://...` with `?ssl=verify-full`; provide a trusted CA bundle.
- Upstash: use the TLS Redis connection string (`rediss://...`).
- Render start command (one process to avoid duplicated embedded workers):

```bash
export PGSSLROOTCERT="$(python -m certifi)" && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
```

Enable the evaluation routes for judging. Verify worker startup logs as well as /ready. Apply environment changes through the hosting provider; never commit .env or a live token. The deployment should remain available throughout the evaluation period (through 31 January 2027); free-tier availability and background processing during sleep are limitations.

## AI usage log

AI assistance (ChatGPT) was used throughout the five-day build for discovery/scoping, architecture and phase planning; Python/FastAPI and PostgreSQL setup; TMS integration and idempotency design; LangGraph routing and multilingual/safety implementation; review of test failures and evaluation output; operations and brand configuration design; deployment diagnostics (Neon TLS, Redis, Render worker lifecycle, Vercel CORS); and drafting this documentation. Model output was incorporated iteratively with local testing and manual Git commits. The runtime agent separately uses Gnani/Groq for language understanding, with deterministic validation and write-back policy outside the LLM. This is a qualitative usage log, not an assertion of AI-free authorship or line-level review.

## Production follow-up

Measure contact latency, reply rates by language and failure reason, confirmed recovery actions, re-attempt delivery success, actual RTO and freight savings vs a comparable control group, opt-out rates, cost per verified rescue and human intervention rate. Add always-on workers, production WhatsApp consent/templates, more comprehensive language evaluation, per-user authorization, richer monitoring and optional voice outreach.
