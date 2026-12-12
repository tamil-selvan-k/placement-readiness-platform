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
npm start                                               # dev server on :3000
npm test                                                # Jest watch mode
npm test -- --watchAll=false                            # single run
npm test -- --watchAll=false --testPathPattern=App      # single file
npm run build                                           # production build to client/build/
npx tsc --noEmit                                        # type-check only
npx eslint src/                                         # lint (config via react-app)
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

### Transcription flow
Browser mic → binary WebSocket frames → `transcription-service /ws/transcribe` → faster-whisper `large-v3` (CTranslate2 + BatchedInferencePipeline + silero VAD) → transcript returned as JSON. HTTP file upload also available via POST `/transcribe`. The model uses SelfDisposingModel with ref-counted TTL-based auto-unload.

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

- **client/**: `tsc --noEmit`, `eslint src/`, `npm test -- --watchAll=false`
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
