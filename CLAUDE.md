# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

```
placement-readiness-platform/
├── docs/               # SRS v1.3 and DBML schema (source of truth for all design decisions)
├── client/             # React 19 + TypeScript (Create React App)
├── server/             # Python FastAPI — main platform API (port 8000)
└── transcription-service/  # Python FastAPI + Whisper — speech-to-text (port 8001)
```

Each service is fully independent with its own virtualenv and dependency list.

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
- **server** calls **transcription-service** (:8001) internally for voice responses; the client never contacts the transcription service directly.
- **server** calls the external company coding platform via its own API adapter (to be built under `server/`).

### Interview orchestration (backend-controlled)
The server, not the LLM, owns the authoritative interview state. Before each interview the server generates a fixed plan (sections, mandatory questions, follow-up limits, timers) stored in PostgreSQL and mirrored to Redis for active-session speed. The LLM is handed one turn at a time and may only suggest the wording of a follow-up within the permitted budget; it cannot advance sections or skip mandatory questions.

### Transcription flow
Voice responses travel: browser mic → binary WebSocket frames → `transcription-service /ws/transcribe` → faster-whisper `large-v3` (CTranslate2 + BatchedInferencePipeline + silero VAD) → transcript returned as JSON. The WSS secure tunnel is built from scratch in the transcription service (no third-party tunnelling library); TLS termination happens at the infrastructure layer. HTTP file upload also available via POST `/transcribe`. The model uses SelfDisposingModel with ref-counted TTL-based auto-unload to manage GPU/CPU memory.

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
`docs/schema_v1_3.dbml` is the canonical 61-table schema. The DBML composite `Ref:` lines at the bottom encode cross-table same-parent integrity rules that cannot be expressed as simple foreign keys; enforce them in application transactions. See the migration rules comment block at the end of the DBML for partial-index and trigger requirements that DBML cannot encode.

### Ports
| Service | Default port |
|---|---|
| client (dev) | 3000 |
| server | 8000 |
| transcription-service | 8001 |

---

## Security scanning (Trivy)

Install Trivy: https://aquasecurity.github.io/trivy/latest/getting-started/installation/

```bash
# Full scan across all services (uses trivy.yaml + .trivyignore)
bash scripts/trivy-scan.sh

# Scan a single dependency manifest
trivy fs --config trivy.yaml client/package.json
trivy fs --config trivy.yaml server/requirements.txt
trivy fs --config trivy.yaml transcription-service/requirements.txt
```

To suppress a known-safe finding, add an entry to `.trivyignore`:
```
CVE-2024-XXXXX   # reason: only affects feature Y which we do not use
```
Always include a reason comment so the exception can be reviewed.

---

## Pre-commit hooks

A raw git hook at `.git/hooks/pre-commit` runs quality gates on every commit. It detects which services have staged changes (by checking paths starting with `client/`, `server/`, or `transcription-service/`) and runs only the relevant checks:

- **client/**: `npx tsc --noEmit` (type-check), `npx eslint src/` (lint), `npm test -- --watchAll=false` (tests)
- **server/**: `ruff check .` (lint), `mypy .` (type-check), `python -m pytest tests/ -v` (tests)
- **transcription-service/**: `ruff check .` (lint), `mypy .` (type-check), `python -m pytest tests/ -v` (tests)

If no service files are staged, the hook passes silently. If any check fails, the commit is blocked and the failing check is printed.

The hook also enforces that `progress.json` is staged with every commit (see Progress tracking below).

Emergency bypass: `git commit --no-verify` -- but this is strongly discouraged. Fix the issues instead.

---

## Versioning

- `VERSION` -- plain-text file containing the overall platform version (e.g. `0.1.0`).
- `version.json` -- tracks platform version, SRS version, schema version, release phase, and per-service versions.
- `server/pyproject.toml` and `transcription-service/pyproject.toml` each have a `[project]` section with a `version` field.
- `client/package.json` has a `version` field.

To bump the version:
1. Edit `VERSION` with the new version string.
2. Update `version.json`: the top-level `version` and the relevant service version(s) under `services`.
3. Update the corresponding `pyproject.toml` (`[project].version`) or `client/package.json` (`version` field).

---

## Progress tracking

`progress.json` is a shared context file that tracks all activity across the codebase. It must be updated with every commit -- the pre-commit hook enforces this by blocking commits that do not include `progress.json` in the staged files.

Fields to update on each commit:
- `last_updated` -- ISO 8601 timestamp of the change
- `last_updated_by` -- who or what made the change (e.g. your name, or "claude")
- The relevant service's `last_change` -- brief description of what changed
- The relevant service's `pending` -- remove completed items, add new ones as needed
- `activity_log` -- append a new entry with the date and a short description of the action

Agents must update `progress.json` before staging their changes. To skip enforcement in an emergency: `git commit --no-verify` (discouraged).
