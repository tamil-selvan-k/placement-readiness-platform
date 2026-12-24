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
- **Versioning**: `VERSION`, `version.json`, per-service `pyproject.toml` / `package.json`
- **Commit metadata (mandatory on every non-merge commit)**: `progress.md`, `VERSION`, and `version.json`
- **Version source of truth**: `VERSION`; `version.json` and the Platform version field in `progress.md` must match it.
- **Version increment**: advance the platform patch version exactly once from the parent commit; do not hard-code a second platform version in service code.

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
5. Update `progress.md`, increment `VERSION` by exactly one patch, and update the matching top-level version in `version.json`
6. Run `python3 scripts/check_commit_metadata.py --staged` after staging all three metadata files with the implementation changes
7. Report what changed and what's next

## Pre-Commit Hook

`.git/hooks/pre-commit` runs `scripts/check_commit_metadata.py --staged` and then the affected services' lint/typecheck/tests. The validator checks all three files, their version equality (including `progress.md`), and an exact patch increment from the parent commit. GitHub Actions runs the same validator and its regression tests across PR/push history. Merge commits are skipped locally; CI validates their non-merge commits.

## When Unsure

- Requirements → `docs/SRS_v1.3.md`
- Data model → `docs/schema_v1_3.dbml`
- Existing patterns → check same service before introducing new ones
- Cross-service or architectural decisions → surface rather than decide silently
