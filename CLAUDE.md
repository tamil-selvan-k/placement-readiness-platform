# CLAUDE.md

## Repository layout

```
placement-readiness-platform/
├── docs/               # SRS v1.3 and DBML schema (source of truth for all design decisions)
├── client/             # React 19 + TypeScript (Create React App)
├── server/             # Python FastAPI — main platform API (port 8000)
└── transcription-service/  # Python FastAPI + Whisper — speech-to-text (port 8001)
```

Each service has its own virtualenv and dependency list.

---

## Commands

### client/
```bash
cd client
pnpm start                                              # dev server on :3000
pnpm test                                               # Jest watch mode
pnpm test -- --watchAll=false                           # single run
pnpm test -- --watchAll=false --testPathPattern=App     # single file
pnpm run build                                          # production build to client/build/
pnpm exec tsc --noEmit                                  # type-check only
pnpm exec eslint src/                                   # lint (config via react-app)
```

### server/
```bash
cd server
source .venv/bin/activate
uvicorn main:app --reload --port 8000              # dev server (requires PostgreSQL + Redis)
arq app.workers.arq_worker.WorkerSettings          # ARQ job worker — must run alongside uvicorn
python -m pytest tests/ -v                         # run all tests
python -m pytest tests/test_main.py -v             # single file
ruff check .                                       # lint
ruff check . --fix                                 # lint + auto-fix
mypy .                                             # type-check
```
Dev dependencies: `pip install -r dev-requirements.txt`

> **Note:** The ARQ worker is a separate process from the web server. Both must be running for post-interview report generation to work. The ARQ worker requires Redis — set `REDIS_URL` in `server/.env` before starting.

### transcription-service/
```bash
cd transcription-service
source .venv/bin/activate
uvicorn main:app --reload --port 8001       # dev server (first request loads whisper-large-v3, slow)
python -m pytest tests/ -v                  # run all tests (Whisper is mocked — fast, 36 tests)
ruff check app/ tests/ main.py              # lint
mypy app/ main.py                           # type-check
```
Dev dependencies: `pip install -r dev-requirements.txt`

#### Transcription-service architecture (SOLID)
```
app/
├── config.py           # TranscriptionConfig via pydantic-settings (env TRANSCRIPTION_ prefix) [S]
├── audio.py            # Audio value object + AudioBuffer for WS streaming [S]
├── lifecycle.py        # SelfDisposingModel[T] + BaseModelManager[T] — ref-counted, TTL auto-unload [O]
├── whisper_manager.py  # WhisperModelManager — faster-whisper CTranslate2 + BatchedInferencePipeline [L]
├── protocol.py         # TranscriptionHandler protocol + request/response Pydantic models [I]
├── transcriber.py      # TranscriptionService — orchestrates audio → model → result [S]
├── dependencies.py     # FastAPI DI wiring via lru_cache singletons [D]
├── routers/
│   ├── http.py         # GET /, GET /health, POST /transcribe
│   └── ws.py           # WS /ws/transcribe (binary audio + text commands END/RESET/PING/JSON config)
└── main.py             # create_app() factory with lifespan (model cleanup on shutdown)
```

---

## Architecture overview

### Three-service model
- **client** talks to **server** (REST/WS on :8000) for all platform logic.
- **server** calls **transcription-service** (:8001) internally for voice responses; client never contacts transcription service directly.
- **server** calls the external company coding platform via its own API adapter.

### Interview orchestration (backend-controlled)
The server owns the authoritative interview state. Before each interview the server generates a fixed plan (sections, mandatory questions, follow-up limits, timers) stored in PostgreSQL and mirrored to Redis for active-session speed. The LLM is handed one turn at a time and may only suggest follow-up wording within the permitted budget; it cannot advance sections or skip mandatory questions.

### WebSocket interview session (Phase 8)
Active interviews communicate over `WS /interviews/{attempt_id}/ws`. Auth: `access_token` HTTP-only cookie first, then `token` query param fallback. Single-active-connection is enforced by a module-level `_active_ws` dict plus a Redis lock (`ws:lock:{attempt_id}`). The lock is read before accepting to detect cross-instance duplicates.

State machine: `CREATED → READY → IN_PROGRESS → COMPLETED / PAUSED / FAILED / EXPIRED / CANCELLED`; `PAUSED → IN_PROGRESS` on reconnect; `PAUSED → EXPIRED` on grace-period timeout.

Background tasks: timer loop (`asyncio.create_task`), grace-period expiry. The `is_active` flag in `_on_disconnect` gates all three operations (deregistration, PAUSED transition, grace-period task) to prevent a kicked/evicted connection from touching the live session's state.

Schema: `server/app/schemas/ws.py` — 8 server→client message types, 6 client→server types (Pydantic v2).
Router: `server/app/routers/ws.py`.

### Transcription flow
Browser mic → binary WebSocket frames → `transcription-service /ws/transcribe` → faster-whisper `large-v3` (CTranslate2 + BatchedInferencePipeline + silero VAD) → transcript returned as JSON. HTTP file upload also available via POST `/transcribe`. The model uses SelfDisposingModel with ref-counted TTL-based auto-unload.

### Authentication & security (Phase 8+)
JWT tokens are delivered as **HTTP-only cookies** — never in `localStorage`.

| Token | Delivery |
|---|---|
| `access_token` | JSON body **and** `HttpOnly; SameSite=Strict` cookie |
| `refresh_token` | `HttpOnly; SameSite=Strict` cookie **only** (never in body) |

`get_current_user` checks the `access_token` cookie first, then falls back to `Authorization: Bearer` header. Same pattern for `get_optional_user`.

`SECURE_COOKIES=True` env var must be set in production (HTTPS) — sets the `Secure` flag on cookies.

Security headers injected by `SecurityHeadersMiddleware` on every response:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Content-Security-Policy: frame-ancestors 'none'`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Cross-Origin-Opener-Policy: same-origin`
- `Cross-Origin-Resource-Policy: same-origin`

CORS `allow_headers` is restricted to `["Authorization", "Content-Type", "X-Request-Id"]` — not `*`.

### Python version notes
Runtime targets **Python 3.12**. Use `datetime.now(UTC)` (`from datetime import UTC`). `from enum import StrEnum` is native. PEP 695 generic syntax (`def foo[T: BaseModel](...)`) is used in `llm.py`. CI uses `python-version: "3.12"`. Do not reintroduce 3.10/3.11 workarounds.

### Post-Interview Agentic Architecture (Phase 10)

Agentic LLM behaviour is **only used post-interview** — never during an active interview session.

**Five agents in three phases:**

```
attempt COMPLETED
  │
  [sync, in _complete_interview() BEFORE INTERVIEW_COMPLETE WS send]
  └─ create interview_report stub (report_status=PENDING) — INSERT ON CONFLICT DO NOTHING
  │
  INTERVIEW_COMPLETE → client
  │
  [report_pipeline_worker picks up PENDING report, sets GENERATING]
  │
  Phase A — parallel (asyncio.gather):
  ├─ TechnicalAnalysisAgent   (tools: get_candidate_responses, get_coding_results,
  │                             get_question_bank_items — max 8 turns)
  ├─ ExperienceAnalysisAgent  (tools: get_candidate_responses, get_resume_data
  │                             — max 6 turns)
  └─ CommunicationAnalysisAgent (tools: get_transcripts, get_speech_feedback_raw
                                  — max 5 turns)
  │  each writes output into report_payload JSONB under its analysis key
  │
  Phase B — single LLM call (no tool loop):
  └─ SynthesisAgent  reads 3 Phase A outputs → writes report_payload["candidate_profile"]
  │
  Python formula: Overall = (Technical × 0.98) + (Communication × 0.02)
  — never delegated to LLM
  │
  Phase C:
  └─ RoadmapAndFeedbackAgent  (tools: search_learning_resources [DB-first],
                                fetch_web_resources [fallback if < 2 DB hits],
                                store_fetched_resource [caches web → learning_resource]
                                — max 12 turns)
  │  writes report_payload["mentor_feedback"], roadmap, strengths, areas_for_improvement
  │
  report_status → READY  (or FAILED after 3 attempts)
```

**Stub creation timing (critical):** The `interview_report` stub row is created **synchronously** inside `_complete_interview()`, in the same DB session that transitions the attempt to COMPLETED, **before** the `INTERVIEW_COMPLETE` WebSocket message is sent. This guarantees the client never receives a 404 when it navigates to the report page. Uses `INSERT ON CONFLICT (interview_attempt_id) DO NOTHING` for idempotency.

**Worker model — `report_pipeline_worker` (`app/workers/report_pipeline_worker.py`):**
- In-process asyncio background task, registered in FastAPI lifespan alongside `scan_worker` and `outbox_worker`
- Polls DB every 10 s with `SELECT FOR UPDATE SKIP LOCKED` for PENDING reports
- Recovery query runs at startup and every 15 min: finds COMPLETED attempts with no report row or stuck PENDING/GENERATING for > 10 min; re-queues them
- Phase A agents dispatched with `asyncio.gather` for concurrency; Phase B and C run sequentially after Phase A completes
- On unrecoverable failure (attempt_count ≥ 3): sets `report_status=FAILED`

**No new tables.** Stage progress and analysis outputs live in `report_payload` JSONB on `interview_report`. No `pipeline_stage` or `analysis_result` tables.

**Mentor feedback contract:** Every `mentor_feedback` entry must anchor to a specific interview exchange using the candidate's exact words: *"When you answered [question], you said '[exact quote]' — this revealed [gap]. Here is how to think about it differently: [correction]."* Generic observations not tied to a specific interview moment are not permitted.

```json
{
  "candidate_profile": { ... },
  "mentor_feedback": [
    {
      "gap_title": "Event loop understanding",
      "moment": "When asked about async execution you said 'it runs in background threads'",
      "why_wrong": "...",
      "correct_mental_model": "...",
      "how_to_fix": "...",
      "resources": [{ "title": "...", "url": "..." }]
    }
  ],
  "roadmap": [ ... ],
  "executive_summary": "...",
  "strengths": [ ... ],
  "areas_for_improvement": [ ... ]
}
```

**`AgentRunner` (`services/agent.py`)** — shared loop:
- Multi-turn tool execution (per-agent turn budget enforced)
- Each tool call logged in `agent_tool_call` table
- Full `messages_history` stored on `llm_run` row
- Uses `BaseLLMAdapter.complete_with_tools()` (OpenAI-compatible + Gemini)

**DB additions for agentic tracking (migrations 0002 + 0003):**
- `llm_run`: `parent_llm_run_id`, `agent_type varchar(80)`, `messages_history jsonb`
- New table: `agent_tool_call` — `(llm_run_id, turn_number, tool_name, input_json, output_json, status, latency_ms)`
- `evaluation_result.evaluation_rubric_id` is **nullable** — allows `INSUFFICIENT_EVIDENCE` rows when no rubric is configured

**Rubric resolution order in `TechnicalAnalysisAgent` / scoring:**
1. `config_snapshot.rubric_id` from the attempt
2. Latest published `EvaluationRubric` (DB fallback)
3. `None` → all evaluation types written as `INSUFFICIENT_EVIDENCE`

**Security invariants:**
- Scoring formula hardcoded in Python — LLM cannot change weights
- Tool functions are read-only except `EvaluationResult` writes after agents finish
- Every tool call scoped to the specific `attempt_id`
- `store_fetched_resource` scopes web-fetched resources to the attempt's `institution_id`; never crosses tenant boundaries

### Scoring formula (non-negotiable)
`Overall = (Technical × 0.98) + (Communication × 0.02)`  
Behavioural is evaluated and reported independently and does not enter this formula.

### Credit debit rule
A self-service credit is debited only after `first_question_delivered_at` is set on the `interview_attempt` row — not on page load, waiting room entry, or any earlier event. Institution-assigned interviews never touch the student's credit wallet.

### Data isolation
Every database query must be tenant-scoped by `institution_id`. Trainers may only see rows reachable through their active `trainer_scope_grant` rows. Super Admin bypasses the scope filter. Never join across institution boundaries without an explicit cross-institution grant.

### Key lifecycle (do not conflate)
Four independent concepts tracked in separate tables:
1. `temporary_group_key` validity — controls whether the key can still be redeemed.
2. `student_group.access_ends_at` — controls group activity access.
3. `student_account_entitlement` — controls platform-wide access.
4. `group_membership` — the durable join record; never deleted, only status-changed.

Expiring or revoking one must not cascade to the others unless an explicit, audited operation does so.

### Schema reference
`docs/schema_v1_3.dbml` is the canonical 61-table schema. The DBML composite `Ref:` lines at the bottom encode cross-table same-parent integrity rules that cannot be expressed as simple foreign keys; enforce them in application transactions. See the migration rules comment block at the end of the DBML for partial-index and trigger requirements.

**`learning_resource` additions (post-interview pipeline):**
- `source learning_resource_source` — `CURATED` (admin-added) | `WEB_FETCHED` (auto-fetched by pipeline)
- `institution_id uuid` nullable FK → `institution.id` — tenant scope for web-fetched resources; NULL = platform-wide
- `fetched_at timestamptz` nullable — when a WEB_FETCHED resource was retrieved; used for cache invalidation

### Ports
| Service | Default port |
|---|---|
| client (dev) | 3000 |
| server | 8000 |
| transcription-service | 8001 |

### Infrastructure requirements

The server depends on **PostgreSQL** and **Redis** — both must be running before starting `uvicorn`.

| Service | Purpose |
|---|---|
| PostgreSQL | Primary database — all models, interview state, reports |
| Redis | Active-session cache, WS connection locks, rate limiting, **ARQ job queue** |

**Redis is a hard runtime dependency for the report pipeline.** The ARQ worker (`arq app.workers.arq_worker.WorkerSettings`) enqueues and executes post-interview pipeline jobs via Redis. If Redis is unavailable, pipeline jobs will not be dispatched. The DB-poll recovery worker (`report_pipeline_worker`) runs as a safety net inside the server process and re-enqueues orphaned jobs via ARQ once Redis is back — but it cannot process jobs without Redis either.

Configure both via environment variables (see `server/.env.example`):
```
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/placement
REDIS_URL=redis://localhost:6379/0
```

---

## Security scanning (Trivy)

Install: https://aquasecurity.github.io/trivy/latest/getting-started/installation/

```bash
# Full scan across all services (uses trivy.yaml + .trivyignore)
bash scripts/trivy-scan.sh

# Scan a single dependency manifest
trivy fs --config trivy.yaml client/package.json
trivy fs --config trivy.yaml server/requirements.txt
trivy fs --config trivy.yaml transcription-service/requirements.txt
```

To suppress a known-safe finding, add to `.trivyignore`:
```
CVE-2024-XXXXX   # reason: only affects feature Y which we do not use
```
Always include a reason comment.

---

## Pre-commit hooks

The hook lives at `scripts/pre-commit` (tracked). Install once after cloning:

```bash
bash scripts/install-hooks.sh
```

This writes a stable launcher into Git's active hooks directory. At commit time, the launcher resolves the active worktree and executes that worktree's tracked `scripts/pre-commit` file. This keeps the hook working when linked worktrees are added or removed.

The hook runs quality gates per staged service:

- **client/**: `tsc --noEmit`, `eslint src/`, `pnpm test -- --watchAll=false`
- **server/**: `ruff check .`, `mypy .`, `python -m pytest tests/ -v`
- **transcription-service/**: `ruff check .`, `mypy .`, `python -m pytest tests/ -v`

No staged service files → service-specific quality gates are skipped; commit-metadata validation still runs. Any validation or quality-gate failure blocks the commit.

The hook invokes `python3 scripts/check_commit_metadata.py --staged`. The same validator is used by CI, so local and remote enforcement cannot drift.

Every normal (non-merge) commit must:
- Stage `progress.md`, `VERSION`, and `version.json`.
- Increment the platform patch version by exactly one.
- Keep the platform version identical in `VERSION`, `version.json`, and the progress header.
- Keep SRS, schema, and phase metadata identical between `version.json` and the progress header.
- Keep each service version identical across its progress heading, `version.json.services`, and its package manifest. The server API loads the platform version from root `VERSION` through `server/app/version.py`; FastAPI/OpenAPI and `/health` use the same value. The transcription API's FastAPI `version` must match the transcription service version.

The validator checks the staged index before normal local commits. Merge commits skip the local metadata check because their constituent commits are validated individually. CI checks every non-merge commit in the pull-request range and validates each complete metadata snapshot and exact patch increment. A squash merge is represented by one commit on `main`; push CI permits a patch-only jump only for a one-commit push, after the individual PR commits have passed.

Emergency bypass: `git commit --no-verify` (strongly discouraged). The `Commit metadata - progress and version consistency` GitHub Actions check must be configured as a required status check in the `main` branch ruleset; a workflow failure alone does not prevent merging.

---

## Versioning

- `VERSION` — plain-text overall platform version (e.g. `0.1.0`).
- `version.json` — platform version, SRS version, schema version, release phase, per-service versions.
- `server/pyproject.toml` and `transcription-service/pyproject.toml` — `[project].version`.
- `client/package.json` — `version` field.

The platform release version is owned by `VERSION`. The top-level `version` in `version.json` and the progress header are required mirrors. The server API loads this value through `server/app/version.py`; FastAPI/OpenAPI and `/health` must use the same runtime value.

Service versions are owned by their corresponding package manifests and mirrored in `version.json.services` and the service headings in `progress.md`. The transcription service's FastAPI `version` mirrors its service package version.

All metadata invariants are implemented once in `scripts/check_commit_metadata.py`. The local pre-commit hook validates the staged index; GitHub Actions runs the same validator against every non-merge commit in pushed or proposed history. CI is required because local hooks can be bypassed or absent.

---

## Progress tracking

`progress.md` tracks all activity. Update before every commit — the pre-commit hook enforces this.

Fields to update:
- `Last updated` — ISO 8601 timestamp
- `Updated by` — contributor or automation identity
- Platform version, SRS, schema, and phase metadata from `version.json`
- Relevant service's version, `last_change`, and `pending`
- `activity_log` — append new entry with date and short description
