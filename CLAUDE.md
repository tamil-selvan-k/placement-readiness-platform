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
uvicorn main:app --reload --port 8000   # dev server
python -m pytest tests/ -v              # run all tests
python -m pytest tests/test_main.py -v  # single file
ruff check .                            # lint
ruff check . --fix                      # lint + auto-fix
mypy .                                  # type-check
```
Dev dependencies: `pip install -r dev-requirements.txt`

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

**Two agents, sequential:**

```
attempt COMPLETED
  → EvaluationAgent   (tools: get_responses, get_coding_results, get_transcripts)
  → Python formula    ((Tech × 0.98) + (Comm × 0.02)) — never delegated to LLM
  → ReportAgent       (tools: get_evaluation_summary, search_learning_resources)
  → InterviewReport READY
```

**`AgentRunner` (`services/agent.py`)** — shared loop:
- Multi-turn tool execution (max 12 turns)
- Each tool call logged in `agent_tool_call` table
- Full `messages_history` stored on `llm_run` row
- Uses `BaseLLMAdapter.complete_with_tools()` (OpenAI-compatible + Gemini)

**DB additions for agentic tracking (migrations 0002 + 0003):**
- `llm_run`: `parent_llm_run_id`, `agent_type varchar(80)`, `messages_history jsonb`
- New table: `agent_tool_call` — `(llm_run_id, turn_number, tool_name, input_json, output_json, status, latency_ms)`
- `evaluation_result.evaluation_rubric_id` is **nullable** — allows `INSUFFICIENT_EVIDENCE` rows when no rubric is configured

**Rubric resolution order in `EvaluationAgent`:**
1. `config_snapshot.rubric_id` from the attempt
2. Latest published `EvaluationRubric` (DB fallback)
3. `None` → all evaluation types written as `INSUFFICIENT_EVIDENCE`

**Security invariants:**
- Scoring formula hardcoded in Python — LLM cannot change weights
- Tool functions are read-only except `EvaluationResult` writes after agent finishes
- Every tool call scoped to the specific `attempt_id`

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

### Ports
| Service | Default port |
|---|---|
| client (dev) | 3000 |
| server | 8000 |
| transcription-service | 8001 |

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

This copies `scripts/pre-commit` → `.git/hooks/pre-commit` and makes it executable.

The hook runs quality gates per staged service:

- **client/**: `tsc --noEmit`, `eslint src/`, `pnpm test -- --watchAll=false`
- **server/**: `ruff check .`, `mypy .`, `python -m pytest tests/ -v`
- **transcription-service/**: `ruff check .`, `mypy .`, `python -m pytest tests/ -v`

No staged service files → hook passes silently. Any failure blocks the commit.

Also enforces that `progress.md` is staged with every commit.

Emergency bypass: `git commit --no-verify` (strongly discouraged).

---

## Versioning

- `VERSION` — plain-text overall platform version (e.g. `0.1.0`).
- `version.json` — platform version, SRS version, schema version, release phase, per-service versions.
- `server/pyproject.toml` and `transcription-service/pyproject.toml` — `[project].version`.
- `client/package.json` — `version` field.

To bump:
1. Edit `VERSION`.
2. Update `version.json` top-level `version` and relevant service(s) under `services`.
3. Update the corresponding `pyproject.toml` or `client/package.json`.

---

## Progress tracking

`progress.md` tracks all activity. Update before every commit — the pre-commit hook enforces this.

Fields to update:
- `last_updated` — ISO 8601 timestamp
- `last_updated_by` — who made the change
- Relevant service's `last_change` and `pending`
- `activity_log` — append new entry with date and short description
