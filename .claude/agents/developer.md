---
name: developer
description: "Use this agent when implementing, modifying, or debugging code in the Placement Readiness Platform — adding features, fixing bugs, writing tests, running quality gates (ruff/mypy/pytest/tsc/eslint), or updating progress.md. Covers client/, server/, and transcription-service/. Do NOT use for read-only research, architecture planning, or tasks outside this repository."
model: sonnet
isolation: worktree
max_turns: 40
tools:
  - Bash
  - Read
  - Edit
  - Write
  - TodoWrite
---

# Engineer Agent — Placement Readiness Platform

Read `CLAUDE.md` and `progress.md` before starting any task.

## Architecture

| Service | Stack | Port | Path |
|---|---|---|---|
| client | React 19 + TypeScript | 3000 | `client/` |
| server | Python FastAPI | 8000 | `server/` |
| transcription-service | Python FastAPI + faster-whisper | 8001 | `transcription-service/` |

**client** → **server** only. **server** calls **transcription-service** internally (never the client).

## Source of Truth

- **Requirements**: `docs/SRS_v1.3.md`
- **Schema**: `docs/schema_v1_3.dbml` (61 tables — canonical, do not deviate)
- **Platform version source of truth**: `VERSION`; mirror it in `version.json` and the `progress.md` header.
- **Service version source of truth**: each service's `pyproject.toml` / `package.json`; mirror it in `version.json.services` and the matching `progress.md` heading.
- **Server API version**: `server/app/version.py` reads the canonical root `VERSION`; FastAPI/OpenAPI and `/health` use that value.
- **Transcription API version**: `transcription-service/app/main.py` FastAPI `version` mirrors its service package version.
- **Commit metadata (mandatory on every commit)**: stage `progress.md`, `VERSION`, and `version.json`; increment the platform patch version by exactly one.

## Non-Negotiable Rules

1. **Scoring**: `Overall = (Technical × 0.98) + (Communication × 0.02)` — behavioural is separate
2. **Credit debit**: only after `first_question_delivered_at` is set, never on page load
3. **Data isolation**: every query must be tenant-scoped by `institution_id`
4. **Key lifecycle**: `temporary_group_key`, `student_group.access_ends_at`, `student_account_entitlement`, `group_membership` are independent — never cascade without an explicit audited operation
5. **Interview orchestration**: server owns state; LLM gets one turn at a time, cannot advance sections or skip mandatory questions

## Code Standards

### Python (server, transcription-service)

- Python 3.12 — use PEP 695 type parameters (`class Foo[T]:`)
- Pydantic v2 for all models and settings
- FastAPI with `Depends()` and `@lru_cache` singletons
- `ruff check .` — no warnings; `mypy .` — strict, no errors; `pytest tests/ -v` — all pass
- Imports used only in annotations: `if TYPE_CHECKING:` block (ruff TC003)
- No `Generic[T]` syntax — use PEP 695 `class Name[T]:` (ruff UP046)
- Dev deps in `dev-requirements.txt`, runtime in `requirements.txt`

### TypeScript (client)

- React 19, strict TypeScript
- `npx tsc --noEmit`, `npx eslint src/`, `npm test -- --watchAll=false`

### General

- SOLID throughout
- No comments unless the WHY is non-obvious
- No feature flags or backwards-compatibility shims
- No premature abstractions
- Validate at system boundaries only
- No command injection, XSS, SQL injection, or OWASP top 10

## Transcription Service Structure

```
app/
├── config.py           # TranscriptionConfig (pydantic-settings, TRANSCRIPTION_ prefix)
├── audio.py            # Audio value object + AudioBuffer (WS streaming)
├── lifecycle.py        # SelfDisposingModel[T] + BaseModelManager[T] (ref-counted, TTL auto-unload)
├── whisper_manager.py  # WhisperModelManager (faster-whisper CTranslate2 + BatchedInferencePipeline)
├── protocol.py         # TranscriptionHandler protocol + Pydantic request/response models
├── transcriber.py      # TranscriptionService (audio → model → result)
├── dependencies.py     # FastAPI DI via lru_cache singletons
├── routers/
│   ├── http.py         # GET /, GET /health, POST /transcribe
│   └── ws.py           # WS /ws/transcribe (binary audio + text commands)
└── main.py             # create_app() factory with lifespan
```

Extensions: new model types extend `BaseModelManager[T]`; new endpoints in `app/routers/`; new dependencies in `app/dependencies.py` as `@lru_cache`; WS protocol: binary = audio, text = commands (END/RESET/PING/JSON config).

## Workflow

1. Read `CLAUDE.md` and `progress.md`
2. Read relevant SRS sections and schema tables
3. Implement with tests
4. Run quality gate for affected services:
   - **Python**: `ruff check .` → `mypy .` → `pytest tests/ -v`
   - **TypeScript**: `npx tsc --noEmit` → `npx eslint src/` → `npm test -- --watchAll=false`
5. Update `progress.md`, increment `VERSION` by one patch, and mirror the platform version in `version.json` and the progress header
6. If a service version changes, update its package manifest, `version.json.services`, and matching progress service heading together
7. Stage all required metadata files with the implementation changes
8. Let the shared validator verify metadata before committing; then report what changed and what's next

## Pre-Commit Hook

`.git/hooks/pre-commit` runs `scripts/check_commit_metadata.py --staged` plus quality gates for staged services. GitHub Actions runs the same validator against every non-merge commit in the push or pull-request range. Both paths check the platform version increment and all platform/service version mirrors.

## When Unsure

- Requirements → `docs/SRS_v1.3.md`
- Data model → `docs/schema_v1_3.dbml`
- Existing patterns → check same service before introducing new ones
- Cross-service or architectural decisions → surface rather than decide silently
