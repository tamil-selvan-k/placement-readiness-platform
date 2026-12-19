# Implementation Plan — Phase 1: Core Platform

> **Source:** SRS v1.3, schema_v1_3.dbml (61 tables), CLAUDE.md architecture decisions
> **Created:** 2026-12-11
> **Platform version:** 0.1.0 → target 1.0.0

---

## Current State

| Service | Status | What exists |
|---|---|---|
| **client** | Scaffold | Vite + React 19 + TS default template, no app code |
| **server** | Scaffold | FastAPI skeleton, health endpoint, CORS, ruff/mypy/pytest configured |
| **transcription-service** | Built | Full SOLID architecture, HTTP+WS endpoints, 36 tests passing |
| **docs** | Complete | SRS v1.3, schema v1.3 DBML, architecture class diagrams |
| **infra** | Configured | Trivy, pre-commit hooks, versioning |

---

## Phase Dependency Graph

```
P1 ──► P2 ──► P3 ──► P4 ──► P5 ──► P6 ──► P7 ──► P8 ──► P9 ──► P10
                                             │
                                             ├──► P11 ──► P12 ─┐
                                             │            P13 ─┼──► P15
                                             │            P14 ─┘
                                             │
                                             └──────────────────► P15
```

- **P1–P10** are strictly sequential.
- **P11** (Client Foundation) can start once P7 API contracts are defined.
- **P12, P13, P14** (role-specific client UIs) can run in parallel after P11.
- **P15** (Hardening) depends on all prior phases.

---

## Phase 1 — Server Foundation & Database Schema

Establish the server project structure, database connection, and all 61 tables from the DBML schema as SQLAlchemy models with Alembic migrations. Scope: `server/` only.

### 1.1 Project structure
```
server/
├── app/
│   ├── __init__.py
│   ├── main.py              ← move existing main.py logic here
│   ├── config.py            ← pydantic-settings (DATABASE_URL, REDIS_URL, JWT secrets, etc.)
│   ├── database.py          ← async SQLAlchemy engine, sessionmaker, Base
│   ├── dependencies.py      ← FastAPI Depends factories (get_db, get_current_user, etc.)
│   ├── exceptions.py        ← app-level exception classes + handlers
│   ├── middleware.py        ← request-id, tenant-context middleware
│   ├── models/              ← SQLAlchemy ORM models (one file per domain area)
│   │   ├── __init__.py
│   │   ├── enums.py         ← all 50+ PostgreSQL enum types
│   │   ├── identity.py      ← app_user, user_role, student_profile, trainer_profile
│   │   ├── institution.py   ← institution, student_institution_membership, transfer_request, transfer_evidence, trainer_scope_grant
│   │   ├── session.py       ← training_session, student_group, session_enrollment, group_membership, temporary_group_key, student_account_entitlement, session_schedule, schedule_attendee, student_import_job
│   │   ├── interview_config.py ← job_role, interview_configuration, technology, competency_framework, competency, competency_technology, question_bank, question, question_bank_item, question_classification, evaluation_rubric, student_job_target, job_description
│   │   ├── credit.py        ← student_credit_wallet, credit_policy_version, credit_allocation_batch, credit_transaction, credit_request
│   │   ├── interview.py     ← interview_assignment, interview_attempt, interview_question, candidate_response, interview_event, coding_submission, coding_execution_result
│   │   ├── ai.py            ← prompt_template, llm_run, llm_call_attempt, transcription_job, transcription_attempt
│   │   ├── evaluation.py    ← evaluation_result, evaluation_dimension_result, evaluation_evidence
│   │   ├── report.py        ← interview_report, report_export, report_share_consent
│   │   ├── recommendation.py ← learning_resource, learning_resource_competency, student_recommendation, recommendation_resource
│   │   ├── audit.py         ← audit_log, outbox_event
│   │   └── file.py          ← file_asset
│   ├── schemas/             ← Pydantic request/response schemas (created per-phase)
│   │   └── __init__.py
│   ├── services/            ← business logic layer (created per-phase)
│   │   └── __init__.py
│   └── routers/             ← FastAPI router modules (created per-phase)
│       └── __init__.py
├── alembic/
│   ├── env.py
│   ├── versions/
│   └── script.mako
├── alembic.ini
├── main.py                  ← thin entrypoint: `from app.main import app`
├── requirements.txt         ← add: sqlalchemy[asyncio], asyncpg, alembic, pydantic-settings, redis
├── dev-requirements.txt
├── pyproject.toml
└── tests/
```

### 1.2 SQLAlchemy models
- Translate all 61 tables from `docs/schema_v1_3.dbml` into SQLAlchemy ORM models.
- Translate all 65 enum types into Python `enum.Enum` + SQLAlchemy `Enum` columns.
- Encode all indexes, unique constraints, and foreign keys from the DBML.
- Encode composite `Ref:` lines as comments/docstrings — enforced in application transactions, not simple FKs:

  | Composite Ref | Enforcement Phase/Service |
  |---|---|
  | `group_membership.(joined_via_key_id, student_group_id) > temporary_group_key.(id, student_group_id)` | P4.3 — key redemption transaction |
  | `interview_assignment.(group_membership_id, session_enrollment_id) > group_membership.(id, session_enrollment_id)` | P7.1 — assignment creation |
  | `interview_attempt.(interview_assignment_id, student_profile_id) > interview_assignment.(id, student_profile_id)` | P7.2 — attempt creation |
  | `interview_question.(question_bank_id, question_id) > question_bank_item.(question_bank_id, question_id)` | P7.4 — plan generation |
  | `interview_event.(coding_interview_question_id, interview_attempt_id) > interview_question.(id, interview_attempt_id)` | P8.7 — event recording |
  | `interview_event.(coding_submission_id, coding_interview_question_id) > coding_submission.(id, interview_question_id)` | P9.7 — coding event handling |
  | `interview_question.(parent_interview_question_id, interview_attempt_id) > interview_question.(id, interview_attempt_id)` | P9.5 — follow-up creation |
  | `candidate_response.(supersedes_response_id, interview_question_id) > candidate_response.(id, interview_question_id)` | P7.5 — response recording |
  | `credit_transaction.(reversal_of_transaction_id, wallet_id) > credit_transaction.(id, wallet_id)` | P5.2 — refund operation |
  | `session_schedule.(student_group_id, training_session_id) > student_group.(id, training_session_id)` | P4.6 — schedule creation |
- Use UUID primary keys with `server_default=text("gen_random_uuid()")`.
- Use `timestamptz` for all timestamps with `server_default=text("now()")` where specified.
- Use `Mapped[]` / `mapped_column()` declarative style (SQLAlchemy 2.0+).

### 1.3 Alembic initial migration
- Configure Alembic with async PostgreSQL driver (asyncpg).
- Generate initial migration from the full model set.
- Include `CREATE EXTENSION IF NOT EXISTS pgcrypto` and `CREATE EXTENSION IF NOT EXISTS vector`.
- Verify migration applies cleanly and all 61 tables + indexes are created.

### 1.4 Dependencies update
`requirements.txt`: add `sqlalchemy[asyncio]>=2.0.30`, `asyncpg>=0.29.0`, `alembic>=1.13.0`, `pydantic-settings>=2.2.0`, `redis[hiredis]>=5.0.0`

### 1.5 Tests
- All models can be imported without circular dependencies.
- Alembic migration generates valid SQL (offline mode).
- Database session creation and teardown.

### 1.6 Verification
- `ruff check .` passes; `mypy .` passes; `python -m pytest tests/ -v` passes
- Alembic `upgrade head` and `downgrade base` both succeed against a test PostgreSQL instance

---

## Phase 2 — Authentication Module

JWT-based auth with RBAC, login/register/logout endpoints, and middleware for extracting + validating the current user. Scope: `server/app/` (new: `routers/auth.py`, `services/auth.py`, `schemas/auth.py`)

### 2.1 Password handling
`passlib[bcrypt]` or `argon2-cffi` for password hashing. Hash on registration, verify on login.

### 2.2 JWT tokens
- Access token (~15 min) + refresh token (~7 days).
- Encode: `user_id`, `roles[]`, `institution_id` (if student), `iat`, `exp`.
- Use `python-jose` or `PyJWT`. Store refresh token hash in DB or Redis for revocation.

### 2.3 Auth endpoints
- `POST /auth/register` — create app_user + user_role (STUDENT default) + student_profile. Accepts optional `group_key` field but **does not implement key validation or group membership** in this phase — stubbed and completed in P4.3.
- `POST /auth/login` — email + password → access + refresh tokens.
- `POST /auth/refresh` — refresh token → new access token.
- `POST /auth/logout` — revoke refresh token.

### 2.4 RBAC middleware
- `get_current_user`: extract JWT from `Authorization: Bearer`, decode, load user.
- `require_role(role_code)`: check user has the required role.
- `require_scope(scope_type, entity_id)`: for trainers, check `trainer_scope_grant` rows.

### 2.5 Tests
- Password hashing round-trip; JWT encode/decode.
- Integration: register → login → access protected endpoint → refresh → logout.
- Role enforcement (student cannot access trainer endpoints, etc.).

---

## Phase 3 — Identity, Institutions & Memberships

Full CRUD for users, profiles, institutions, institution memberships, institution transfers, trainer scope grants, and file assets. Scope: `server/app/` (new routers, services, schemas per domain)

### 3.1 File asset service
`POST /files/upload` — upload to local storage (S3 adapter later), create `file_asset` row. File type validation, size limits, scan_status tracking.

### 3.2 User & profile management
- `GET /users/me`, `PATCH /users/me`
- Super Admin: `GET /users`, `GET /users/{id}`, `PATCH /users/{id}/status`
- Student profile: resume upload triggers `resume_extraction_status` lifecycle.

### 3.3 Institution management (Super Admin only)
`POST /institutions`, `GET /institutions`, `GET /institutions/{id}`, `PATCH /institutions/{id}`

### 3.4 Student institution membership
Auto-created on registration (via group key validation). `GET /memberships/me`. Enforce one-active-institution-per-student rule.

### 3.5 Institution transfers
- `POST /transfers` — student submits with reason + evidence files.
- `GET /transfers` — Super Admin lists pending.
- `PATCH /transfers/{id}` — Super Admin approves/rejects.
- **Pre-approval guard:** Block if student has any `interview_attempt` with `attempt_status` in (CREATED, READY, IN_PROGRESS, PAUSED). Return error listing active attempt IDs.
- On approval: end current membership, create new membership, transfer audit log.
- Block transfer if student has active group membership with in-progress group access period — deactivate atomically as part of the transfer transaction.

### 3.6 Trainer scope grants (Super Admin)
`POST /trainers/{id}/scopes`, `GET /trainers/{id}/scopes`, `DELETE /trainers/{id}/scopes/{scope_id}`

### 3.7 Tests
Full CRUD integration tests per entity; tenant isolation (trainer A cannot see trainer B's data); institution transfer workflow end-to-end.

---

## Phase 4 — Sessions, Groups & Enrollment

Training sessions, student groups, enrollment, group membership with 3-group limit, temporary group keys, student account entitlements, session schedules, and attendance. Scope: `server/app/`

### 4.1 Training sessions
- `POST /sessions` — trainer creates within authorized institution.
- `GET /sessions`, `PATCH /sessions/{id}` — scoped by role + grants.

### 4.2 Student groups
- `POST /sessions/{id}/groups` — trainer creates named group (unique name within session).
- `GET /sessions/{id}/groups`, `PATCH /groups/{id}`
- Group access period (access_starts_at, access_ends_at) independent of key validity.

### 4.3 Temporary group keys
- `POST /groups/{id}/keys` — trainer generates key (hashed, configurable validity/redemption limit).
- `POST /keys/redeem` — student redeems key:
  - If new user: auto-register + create membership + enroll + join group (atomic transaction).
  - If existing user: add to group (check 3-group max, institution match, duplicates).
- Transactional enforcement of: max 3 concurrent active group memberships; no duplicate active membership in same group; one-institution-at-a-time rule; key validity period and redemption count.

### 4.4 Session enrollment
Auto-created when student joins a group within a session. `GET /sessions/{id}/enrollments`.

### 4.5 Student account entitlements
Created on registration/group join. `GET /entitlements/me`. Admin can extend/reduce (tracked with audit).

### 4.6 Session schedules & attendance
`POST /sessions/{id}/schedules`, `POST /schedules/{id}/attendance`, `GET /schedules/{id}/attendance`

### 4.7 Student import (CSV)
- `POST /sessions/{id}/import` — upload CSV, validate, preview.
- `POST /sessions/{id}/import/{job_id}/execute` — process import.
- Track `student_import_job` with row-level success/failure.

### 4.8 Group membership deactivation guards
When a trainer deactivates or removes a student from a group:
- Check if the student has any `interview_attempt` with status IN_PROGRESS or PAUSED linked to that group membership.
- If active attempts exist: block removal with error listing the attempt IDs.
- If no active attempts: proceed — set `group_membership.membership_status = ENDED`, `left_at = now()`. Historical data remains intact.

### 4.9 Tests
- Group key redemption (new user, existing user, limit reached, expired key, duplicate).
- 3-group membership limit under concurrent requests.
- Session schedule + attendance workflow.
- Group membership deactivation with and without active interviews.

---

## Phase 5 — Credit Management

Student credit wallets, idempotent credit operations, credit requests, batch allocation, and the full credit transaction ledger. Scope: `server/app/` (new: `services/credit.py`, `routers/credits.py`, `schemas/credit.py`)

### 5.1 Credit wallet initialization
On student registration: create `student_credit_wallet` with balance from active `credit_policy_version` (default 5). Create initial `credit_transaction` (type: INITIAL_GRANT).

### 5.2 Credit operations (CreditService)
- `debit_idempotently(wallet_id, attempt_id, idempotency_key)` — deduct 1 credit, optimistic locking on `ledger_version`. Only called after `first_question_delivered_at` is set.
- `refund_confirmed_failure(wallet_id, attempt_id)` — restore credit on platform failure, type: `PLATFORM_FAILURE_REFUND`.
- `grant_credits(wallet_id, amount, batch_id, ...)` — add credits from trainer/admin grant.

### 5.3 Credit request workflow
- `POST /credits/request`, `GET /credits/requests` (trainer, scoped), `PATCH /credits/requests/{id}`
- On approval: auto-create credit_transaction.

### 5.4 Credit allocation batches
`POST /credits/allocate` — creates `credit_allocation_batch` → processes each student → creates `credit_transaction` per student. Track batch_status (PENDING → PROCESSING → COMPLETED/PARTIALLY_FAILED).

### 5.5 Credit policy (Super Admin)
`POST /credits/policy`, `GET /credits/policy`. Affects initial credit grant for new registrations.

### 5.6 Credit endpoints
`GET /credits/wallet`, `GET /credits/transactions` (paginated), `GET /credits/usage`

### 5.7 Tests
- Idempotent debit (same key twice → one debit); optimistic locking conflict detection.
- Refund only on confirmed platform failures.
- Batch allocation with partial failures.
- Assigned interviews never touch student wallet.

---

## Phase 6 — Interview Configuration & Question Banks

Job roles, technologies, competency frameworks, questions, question banks, interview configurations (hierarchical), evaluation rubrics, job descriptions, and student job targets. Scope: `server/app/`

### 6.1 Job roles & technologies
`GET /job-roles`, `POST /job-roles` (Super Admin); `GET /technologies`, `POST /technologies` (Super Admin)

### 6.2 Competency frameworks
`POST /competency-frameworks`, `GET /competency-frameworks/{role_id}`. Competency CRUD with parent hierarchy. `competency_technology` mapping.

### 6.3 Question management
- `POST /questions` — create with type, difficulty, expected answer criteria, common misconceptions.
- `GET /questions` — list with filters.
- Question versioning (`question_key` + `version_number`), classification (competency and/or technology mapping).
- **Embedding generation:** On create/update, generate a vector embedding and store in `question.embedding` + `question.embedding_model`. Runs async as a background task.

### 6.4 Question banks
- `POST /question-banks`, `POST /question-banks/{id}/items` (sort order, mandatory flag, selection weight).
- Versioning and publish workflow (DRAFT → PUBLISHED → ARCHIVED).

### 6.5 Evaluation rubrics
- `POST /rubrics` — dimensions as JSONB, job-role and optionally institution-scoped.
- Versioning and publish workflow.
- Dimensions define: dimension_code, name, max_score, weight, evaluation criteria.

### 6.6 Interview configurations
- Hierarchical: GLOBAL → INSTITUTION → SESSION.
- `POST /interview-configurations`, `resolve_configuration(scope_type, institution_id?, session_id?)` → merged effective configuration.
- Settings: duration, difficulty, enabled sections, follow-up limits, scoring weights (0.98/0.02), question distribution.

### 6.7 Job descriptions
`POST /job-descriptions` (triggers async LLM analysis in P9), `GET /job-descriptions/{id}`

### 6.8 Student job targets
`POST /job-targets`, `GET /job-targets/me`

### 6.9 Tests
Configuration hierarchy resolution; question bank versioning; rubric validation.

---

## Phase 7 — Interview Orchestration Core

Interview assignments, attempt lifecycle (state machine), plan generation, interview questions, candidate responses, interview events, Redis state management, and context checkpointing. Scope: `server/app/` (new: `services/interview.py`, `services/interview_state.py`, `routers/interviews.py`)

### 7.1 Interview assignments (trainer-created)
`POST /interviews/assign` — creates `interview_assignment` rows (one per student if group). Idempotency via `idempotency_key`. Tracks `assignment_status` lifecycle.

### 7.2 Interview attempt creation
`POST /interviews/start`:
1. Validate eligibility (active membership, valid assignment, or sufficient credits for self-service).
2. Resolve effective interview configuration → snapshot into `resolved_configuration_snapshot`.
3. Load student context (resume, job target, previous attempts) → `candidate_context_snapshot`.
4. Generate interview plan (sections, mandatory questions, follow-up budgets, timers) → `interview_plan_snapshot`.
5. Create `interview_attempt` (status: CREATED).
6. Create first `interview_question` (status: PLANNED).
7. Initialize Redis state (attempt_id → live state: current_section, current_question_seq, timers, follow_up_counts).
8. Return `attempt_id`.

### 7.3 Attempt state machine
```
CREATED → READY → IN_PROGRESS → COMPLETED
                              → PAUSED → IN_PROGRESS (reconnect)
                              → FAILED
                              → CANCELLED
                              → EXPIRED
```
- `READY`: initialized, waiting for WebSocket connection.
- `IN_PROGRESS`: set when `QUESTION_DELIVERED` event received for first question. `first_question_delivered_at` is set and credit debit occurs (self-service only).
- `COMPLETED`: all sections finished or student completes.
- `FAILED`: platform failure detected.
- `EXPIRED`: timer exceeded without completion.

### 7.4 Interview plan generation
Input: resolved_configuration, candidate_context (resume, job target), question banks.
Output: ordered list of sections, each with mandatory questions, AI-generated question slots, follow-up budget per question/section, time allocation. Stored as `interview_plan_snapshot` JSONB on the attempt.

### 7.5 Interview question management
- `deliver_next_question(attempt_id)` — advance to next question in plan.
- `record_response(attempt_id, question_id, response_data)` — save candidate_response.
- `generate_follow_up(attempt_id, question_id, response)` — if within budget, request LLM follow-up.
- Track: `interview_question.question_status` (PLANNED → DELIVERED → ANSWERED → SKIPPED).
- Track: `interview_question.section_code` (INTRODUCTION, PROJECT, TECHNICAL, CODING, SYSTEM_DESIGN, BEHAVIOURAL).

### 7.6 Redis state manager
`InterviewStateManager`:
- `initialize(attempt_id, plan)`, `get_state(attempt_id)`, `update_state(attempt_id, mutation)`, `clear(attempt_id)`
- State: `current_section`, `current_sequence`, `follow_ups_used_per_question`, `follow_ups_used_per_section`, `section_time_remaining`, `total_time_remaining`.
- PostgreSQL is durable source of truth; Redis is for active-session speed.

### 7.7 Context checkpointing
Periodically persist `context_checkpoint` JSONB on `interview_attempt` for crash recovery. On reconnect: load checkpoint, compare with Redis state, reconcile.

### 7.8 Interview events
Record all lifecycle events: `ATTEMPT_CREATED`, `QUESTION_DELIVERED`, `RESPONSE_SUBMITTED`, `FOLLOW_UP_GENERATED`, `SECTION_TRANSITION`, `INTERVIEW_COMPLETE`, `INTERVIEW_FAILED`, `TAB_SWITCH`, `VISIBILITY_CHANGE`, `FULLSCREEN_EXIT`, `COPY_PASTE`, etc. Each event has `idempotency_key`.

### 7.9 Tests
- Attempt state machine transitions (valid and invalid).
- Plan generation with different configurations.
- Redis state manager CRUD.
- Credit debit timing (only after first question delivered).
- Reconnection with context checkpoint.

---

## Phase 8 — Interview WebSocket & Real-Time

WebSocket endpoint for live interview communication, message protocol, timer management, section transitions, reconnection support, and proctoring event capture. Scope: `server/app/` (new: `routers/ws.py`, update `services/interview.py`)

### 8.1 WebSocket endpoint
`WS /interviews/{attempt_id}/ws` — authenticated. Validate: attempt exists, belongs to current user, status is READY or IN_PROGRESS or PAUSED.

### 8.2 Message protocol (JSON over WebSocket)
**Server → Client:** `QUESTION_DELIVER`, `SECTION_TRANSITION`, `FOLLOW_UP`, `INTERVIEW_COMPLETE`, `TIMER_UPDATE`, `ERROR`, `RECONNECTED`

**Client → Server:** `QUESTION_DELIVERED_ACK`, `RESPONSE_SUBMIT`, `CODE_SUBMIT`, `INTERVIEW_COMPLETE_REQUEST`, `PROCTORING_EVENT`, `PING`

### 8.3 Timer management
Server-side timers (not client-trusted): overall interview timer, per-section timer, question delivery timeout. Timer events trigger auto-advance or auto-complete.

### 8.4 Section transitions
Automatic when section questions exhausted or section time expired. Server controls transitions; client displays them.

### 8.5 Follow-up limit enforcement
After each response, check `follow_ups_used_per_question < max_followups_per_question` AND `follow_ups_used_per_section < max_followups_per_section`. If within budget: request follow-up (P9 LLM call). If exhausted: advance to next planned question.

### 8.6 Reconnection
- On disconnect: atomically persist checkpoint then set attempt status to PAUSED (checkpoint write must complete before status change).
- **Single-active-connection enforcement:** Each attempt allows only one WebSocket at a time. On reconnect, force-close any old connection first. Use a Redis lock keyed on `attempt_id`.
- On reconnect: validate identity, restore state from Redis (or checkpoint if Redis was cleared), resume from last delivered question.
- Grace period before marking as EXPIRED.

### 8.7 Proctoring events
Record client-reported events (tab switch, visibility change, fullscreen exit, copy/paste) as `interview_event` with `event_category: INTEGRITY`. No automatic cheating classification.

### 8.8 Tests
WebSocket connection lifecycle; message protocol validation; timer expiration handling; reconnection and state restoration; concurrent interview isolation.

---

## Phase 9 — AI & External Service Integration

LLM integration (DeepSeek), prompt template system, resume extraction, JD analysis, interview turn evaluation, follow-up generation, transcription bridge, and coding platform adapter. Scope: `server/app/` (new: `services/llm.py`, `services/transcription_bridge.py`, `services/coding_platform.py`, `schemas/ai.py`)

### 9.1 LLM service
`LLMService` with provider abstraction (DeepSeek primary, extensible). Async HTTP calls, retry with exponential backoff. Track every call: `llm_run` + `llm_call_attempt` rows with tokens, cost, latency. Structured output parsing (JSON schema validation).

### 9.2 Prompt template system
Load from DB (`prompt_template` table). Template variables filled from context. Version-controlled per operation type: RESUME_EXTRACTION, JOB_DESCRIPTION_ANALYSIS, INTERVIEW_PLAN, INTERVIEW_TURN, FOLLOW_UP, EVALUATION, RECOMMENDATION, REPORT_GENERATION.

### 9.3 Resume extraction pipeline
Triggered on resume upload. LLM extracts: skills, projects, experience, education, technologies, claims. Stored as `resume_data` JSONB on `student_profile`. Track extraction status and revision.
- **Embedding generation:** After extraction, generate a vector embedding stored in `student_profile.resume_embedding` + `student_profile.resume_embedding_model`. Used for semantic context retrieval during plan generation (P7.4) and learning resource matching (P10.3).

### 9.4 Job description analysis
Triggered on JD upload. LLM extracts: required skills, technologies, experience, competencies, seniority. Stored as `analysis_result` JSONB on `job_description`.
- **Embedding generation:** Generate embedding for semantic matching against competencies and question banks.

### 9.5 Interview turn processing
After each candidate response:
1. Build context: interview plan, section, question, response, prior responses. Use `candidate_response.context_embedding` vectors for semantic retrieval of relevant prior responses to fit in the LLM context window.
2. Call LLM: evaluate response quality + determine if follow-up warranted.
3. If follow-up warranted and within budget: LLM generates follow-up question text.
4. Store `llm_run` with `result_summary`.
5. If follow-up: create new `interview_question` (source: AI_GENERATED) and deliver.
6. If no follow-up: advance to next planned question.
- **Context embedding:** After storing each `candidate_response`, generate a vector embedding stored in `candidate_response.context_embedding` + `candidate_response.context_embedding_model`. Runs async.
- **LLM failure fallback:**
  - For follow-up generation: skip follow-up, advance to next mandatory question. Record a `SYSTEM` event.
  - For AI_GENERATED sections (project/experience): deliver a pre-defined fallback question from the question bank if available.
  - If LLM failure prevents any question delivery for >30 seconds: set `attempt_status = PAUSED`, notify client, allow recovery.
  - Never fail the entire interview for a single LLM call failure.

### 9.6 Server → Transcription-service bridge
When candidate submits voice response:
1. Stream audio to transcription-service via internal HTTP POST or WebSocket.
2. Receive transcript.
3. Create `transcription_job` + `transcription_attempt` rows.
4. Store transcript as `candidate_response.response_text`, mark response as final.
5. Trigger speech analysis (9.6.1).

### 9.6.1 Speech feedback analysis pipeline (SRS §12)
After transcription, populate `transcription_job` speech metrics:
- `speaking_rate_wpm` — words / duration in minutes.
- `long_pause_count` — pauses >3 seconds (from word-level timestamps or estimated).
- `filler_word_count` — count of um, uh, like, you know, basically, etc.
- `clarity_score` — LLM-evaluated clarity (0–100).
- `relevance_score` — LLM-evaluated relevance to the question (0–100).
- `transcription_completeness` — ratio of confident words to total words.
- `speech_feedback` — JSONB with structured coaching feedback (pace, filler reduction, clarity tips).

Two stages:
1. **Heuristic metrics** (speaking_rate, filler_count, long_pauses, completeness): computed synchronously from transcript text + audio metadata.
2. **LLM-evaluated metrics** (clarity_score, relevance_score, speech_feedback): background task via `SPEECH_ANALYSIS` LLM operation. Track via `speech_analysis_status` (QUEUED → RUNNING → SUCCEEDED/FAILED).

Store `speech_analysis_version` and `speech_analysis_model_version`. **Non-discriminatory:** per SRS §12, accent, voice pitch, and speaking style must not be treated as proxies for technical ability — LLM prompt must explicitly instruct against this.

### 9.7 External coding platform adapter
`CodingPlatformService`:
- `get_problem(role, difficulty, category)` → problem statement, constraints, languages.
- `submit_code(problem_id, language, source_code)` → execution result.
- `get_result(submission_id)` → test cases passed, runtime, memory.

Adapter pattern: single interface. Track: `coding_submission` + `coding_execution_result`. Record coding-related `interview_event` rows (with `provider_event_status`).

### 9.8 Tests
- Mock LLM responses for unit tests.
- Prompt template variable substitution.
- Resume extraction output parsing.
- Follow-up generation respects budget limits.
- Transcription bridge error handling.
- Coding platform adapter with mock provider.

---

## Phase 10 — Evaluation & Reporting Pipeline

Post-interview evaluation (technical, communication, behavioural), evidence-backed scoring, recommendations, learning resources, interview reports, and export generation. Scope: `server/app/` (new: `services/agent.py`, `services/evaluation.py`, `services/report.py`, `schemas/evaluation.py`, `routers/reports.py`)

> **Architecture decision:** Phase 10 uses a simplified 2-agent design. Agentic behaviour is **only post-interview** — never during. See CLAUDE.md § Post-Interview Agentic Architecture.

### 10.1 EvaluationAgent (agentic, post-COMPLETED)
Triggered by `asyncio.create_task` when `attempt_status → COMPLETED`.

**Agent:** `EvaluationAgent` (runs via `AgentRunner`)
**Tools available:**
- `get_responses(section_type?)` — fetch Q&A pairs, optionally filtered by section
- `get_coding_results()` — coding submissions + execution results
- `get_transcripts()` — speech metrics for all voice responses

**Output model:** `EvalAgentOutput` — dimension scores for TECHNICAL, COMMUNICATION, BEHAVIOURAL.

**After agent returns:**
- Python writes `EvaluationResult` + `EvaluationDimensionResult` + `EvaluationEvidence` rows.
- Overall score calculated in Python: `(Technical × 0.98) + (Communication × 0.02)` — non-negotiable, never delegated to LLM.
- If `*_insufficient = true`: `evaluation_status = INSUFFICIENT_EVIDENCE`.

### 10.2 Scoring rules
- Overall: `(Technical × 0.98) + (Communication × 0.02)` — hardcoded in Python, not configurable.
- Behavioural: evaluated and reported independently; does not enter the formula.
- Component weights defined in rubric dimensions JSONB.

### 10.3 ReportAgent (agentic, after EvaluationAgent)
**Agent:** `ReportAgent` (runs via `AgentRunner`)
**Tools available:**
- `get_evaluation_summary()` — all scores + dimension rationales
- `search_learning_resources(skill_gaps, limit)` — active learning resources

**Output model:** `ReportAgentOutput` — executive summary, strengths, areas for improvement, knowledge gaps, recommendations, speech feedback summary.

**After agent returns:**
- Writes `InterviewReport` row (PENDING → GENERATING → READY).
- Writes `StudentRecommendation` rows for each recommendation item.
- `content_sha256` hash computed from report payload.

### 10.4 AgentRunner (`services/agent.py`)
Shared infrastructure for both agents:
- Multi-turn tool loop (max 12 turns).
- Logs every tool call in `agent_tool_call` table (tool name, input/output JSON, latency, status).
- Stores full `messages_history` on `llm_run` after completion.
- Uses `BaseLLMAdapter.complete_with_tools()` — supported by OpenAI-compatible providers (DeepSeek, Groq, OpenAI) and Gemini.

### 10.5 DB additions

**Migration 0002** — agent tracking:
- Added to `llm_run`: `parent_llm_run_id`, `agent_type varchar(80)`, `messages_history jsonb`
- New table: `agent_tool_call` — `(id, llm_run_id, turn_number, tool_name, input_json, output_json, status, latency_ms, error_message, created_at)`

**Migration 0003** — rubric nullable:
- `evaluation_result.evaluation_rubric_id` made nullable (`NOT NULL` dropped)
- Allows `INSUFFICIENT_EVIDENCE` rows when no rubric is configured

### 10.6 Report endpoints
- `GET /reports/{attempt_id}` — student views own; trainer views via consent.
- `GET /reports/{attempt_id}/evaluations` — dimension scores.
- `GET /reports/{attempt_id}/recommendations` — student recommendations.
- `POST /reports/{report_id}/consent` — share report with trainer.
- `DELETE /reports/{report_id}/consent/{consent_id}` — revoke consent.

### 10.7 Tests
- EvalAgentOutput / ReportAgentOutput schema validation.
- AgentRunner tool execution (happy path, unknown tool, max turns exceeded).
- `run_evaluation` with mocked AgentRunner.
- `generate_report` with mocked AgentRunner.
- Report endpoints: ownership enforcement (student can't access other's report).
- Consent grant + revoke flow.

---

## Phase 11 — Client Foundation

Establish the React application architecture: design system, routing, authentication flow, layout, API client, and WebSocket client. Scope: `client/src/`

### 11.1 Dependencies
Add: `react-router-dom`, `@tanstack/react-query`, `axios`, `zustand`, `tailwindcss`, `lucide-react`

### 11.2 Design system
Color tokens, typography scale, spacing. Base components: Button, Input, Select, TextArea, Card, Modal, Table, Badge, Toast, Spinner, EmptyState, ErrorState. Layout: Sidebar, Header, PageContainer, BreadcrumbNav. Premium, modern SaaS aesthetic (SRS §21). Dark/light mode. WCAG 2.1 AA.

### 11.3 Routing
```
/login
/register
/register/:groupKey        ← registration with group key pre-filled

/student/                   ← student dashboard
/student/profile
/student/interviews
/student/interviews/:id     ← live interview UI
/student/reports/:id
/student/credits
/student/recommendations

/trainer/                   ← trainer dashboard
/trainer/sessions
/trainer/sessions/:id
/trainer/groups/:id
/trainer/interviews
/trainer/students
/trainer/credits
/trainer/reports

/admin/                     ← super admin dashboard
/admin/institutions
/admin/institutions/:id
/admin/trainers
/admin/trainers/:id
/admin/questions
/admin/rubrics
/admin/configurations
/admin/transfers
/admin/analytics
```

### 11.4 Auth flow
Login → store tokens in memory (access) + httpOnly cookie (refresh). Auto-refresh on 401. Role-based route guards. Redirect to role-appropriate dashboard on login.

### 11.5 API client
Axios instance with base URL, auth interceptors, error handling. React Query hooks per domain (useAuth, useInstitutions, useSessions, etc.).

### 11.6 WebSocket client
Reconnecting WebSocket wrapper for interview communication. Message serialization/deserialization. Connection state management.

### 11.7 Tests
Component tests for base design system components; route guard tests.

---

## Phase 12 — Client: Student Experience

All student-facing pages and the live interview UI. Scope: `client/src/` (`/student/`)

> **Can run in parallel with P13 and P14 after P11 is complete.**

### 12.1 Student dashboard
Profile completion progress, resume status, target job role, available credits, upcoming assigned interviews, self-service interview creation, interview history, latest report summary, knowledge gap highlights.

### 12.2 Profile & resume management
Edit profile form; resume upload with extraction status indicator; view extracted resume data.

### 12.3 Job target selection
Select job role from available roles; optionally upload job description; set primary target.

### 12.4 Credit management
View balance + transaction history; request additional credits; view request status.

### 12.5 Interview creation (self-service)
Select job role, confirm configuration, confirm credit consumption warning, start interview → redirect to interview UI.

### 12.6 Live interview UI
- Question display area (text, code problem).
- Text response input.
- Voice recording with waveform visualizer (MediaRecorder API → send audio via WS).
- Code editor (Monaco or CodeMirror) for coding questions.
- Section progress indicator.
- Timer display (overall + section).
- Follow-up conversation thread.
- Proctoring event capture (visibility, focus, fullscreen listeners).
- Connection status indicator.
- Reconnection handling.
- Interview completion flow.

### 12.7 Report viewer
Overall readiness score (prominent), technical vs. communication breakdown, dimension-level scores with evidence references, strengths and weaknesses, knowledge gaps, coding performance, speech feedback, consent management.

### 12.8 Recommendations viewer
Prioritized improvement recommendations with linked learning resources; track status (accepted, dismissed, completed).

### 12.9 Group memberships
List current groups with access period status; redeem group key form.

### 12.10 Tests
Interview UI component tests; WebSocket message handling tests; timer display tests.

---

## Phase 13 — Client: Trainer Experience

All trainer-facing pages for session, group, student, interview, and credit management. Scope: `client/src/` (`/trainer/`)

> **Can run in parallel with P12 and P14 after P11 is complete.**

### 13.1 Trainer dashboard
Associated institutions, active sessions, student groups overview, upcoming classes/interviews, completion stats, pending credit requests, students requiring attention.

### 13.2 Session management
Create session within authorized institution; session list with filters; session detail (groups, enrollments, schedules).

### 13.3 Group management
Create group (required name, unique); generate temporary group keys (configure validity, redemption limit); view key status and redemption count; view/manage group members; adjust group access period; individual student access overrides.

### 13.4 Student management
View students within authorized sessions; student detail (profile, memberships, interview history, credits); remove/deactivate student from group.

### 13.5 Interview assignment
Assign to individual student or group; select configuration, job role, difficulty; schedule interview; monitor assignment and completion status.

### 13.6 Scheduling
Create session schedules; view calendar/timeline; mark attendance.

### 13.7 Credit management
View pending requests; approve/reject with notes; allocate credits to individual or group; view usage stats.

### 13.8 Reports
View individual student reports (within scope); view group-level analytics (averages, comparisons, trends); export group reports.

### 13.9 Bulk CSV import
Upload CSV; preview validated data; execute import; view results (success/failure counts).

### 13.10 Tests
Group key generation + display tests; interview assignment flow tests; CSV import preview tests.

---

## Phase 14 — Client: Super Admin Experience

All Super Admin-facing pages for platform-wide management, analytics, and configuration. Scope: `client/src/` (`/admin/`)

> **Can run in parallel with P12 and P13 after P11 is complete.**

### 14.1 Super Admin dashboard
Platform totals (trainers, institutions, students, groups, interviews); institution-wise performance; platform-wide interview stats; credit usage; pending transfer requests count.

### 14.2 Institution management
Create institution; list all with stats; institution detail (trainers, sessions, students, analytics); update institution status.

### 14.3 Trainer management
Create trainer accounts; list all; trainer detail (scope grants, sessions, activity); manage scope grants; suspend/reactivate.

### 14.4 Interview configuration
Global configuration management; institution-level overrides; view resolved effective configuration.

### 14.5 Question bank management
Create/edit question banks; add/remove/reorder questions; publish/archive; question CRUD with metadata.

### 14.6 Evaluation rubric management
Create/edit rubrics; define dimensions with weights; publish/archive.

### 14.7 Credit policy management
View/create credit policy versions; set default initial credits.

### 14.8 Transfer request review
List pending requests; view student details + evidence; approve/reject with decision note.

### 14.9 Platform analytics
Institution-wide reports, cross-institution comparisons, interview completion trends, score distributions, credit utilization.

### 14.10 Tests
Scope grant management flow tests; configuration hierarchy display tests; analytics data display tests.

---

## Phase 15 — Audit, Observability & Hardening

Audit logging, outbox event publishing, rate limiting, error handling standardization, tenant isolation verification, integration tests, E2E tests. Scope: all services.

### 15.1 Audit logging service
`AuditService.record(actor, event_name, entity_type, entity_id, before, after, metadata)`. Called from all state-changing service operations. Stored in `audit_log` with institution scope.

### 15.2 Outbox event publisher
`OutboxPublisher`: on important domain events (interview completed, report ready, credit change) insert into `outbox_event`. Background worker polls outbox, publishes to Redis pub/sub. Track `attempt_count`, `next_attempt_at`, `last_error`.

### 15.3 Request middleware
Request ID generation + propagation (`X-Request-ID`); request logging (method, path, status, duration); tenant context extraction + propagation.

### 15.4 Rate limiting
Per-endpoint limits (configurable); higher limits for interview WebSocket; Redis-backed token bucket or sliding window.

### 15.4.1 Performance & scalability
- **Connection pooling:** Configure SQLAlchemy async engine with `pool_size`, `max_overflow`, `pool_recycle` tuned for concurrent interview load.
- **Dashboard query optimization:** Add materialized views or pre-computed aggregation tables for dashboard statistics. Refresh on schedule or via outbox events.
- **Dashboard caching:** Cache expensive queries in Redis with TTL (e.g., 60s trainer dashboard, 300s Super Admin analytics). Invalidate on relevant writes.
- **Worker scaling:** Use RQ with configurable worker count per queue. Separate queues for latency-sensitive (interview turn) vs. batch (report export, evaluation).
- **WebSocket connection limits:** Configure maximum concurrent WebSocket connections per server instance. Use Redis pub/sub for multi-instance coordination.
- **Database indexes:** Verify all query patterns in P3–P10 are covered; add covering indexes for dashboard aggregation queries.

### 15.5 Error handling standardization
Consistent format: `{ "error": { "code": "...", "message": "...", "details": [...] } }`. Map domain exceptions to HTTP status codes. Never leak internal details in production errors.

### 15.6 Tenant isolation verification
Automated tests: every query path is tenant-scoped; trainer A cannot access trainer B's data; student from institution X cannot see institution Y data; scope grants correctly restrict access.

### 15.7 Integration test suite
End-to-end flows:
- Super Admin creates institution → trainer → grants scope.
- Trainer creates session → group → generates key.
- Student registers with key → joins group → starts self-service interview → completes → gets report.
- Trainer assigns interview → student completes → trainer views report.
- Student requests credits → trainer approves → student uses credits.
- Student requests institution transfer → Super Admin approves.

All tests run against real PostgreSQL + Redis (via Docker Compose or testcontainers).

### 15.8 Client E2E tests
Playwright or Cypress:
- Login → Dashboard.
- Student interview flow (mocked LLM/transcription).
- Trainer group management flow.

### 15.9 Production readiness
Docker Compose for local development (PostgreSQL, Redis, all 3 services); environment variable documentation; health check endpoints verified.

---

## Effort Estimates

| Phase | Description | Complexity | Estimated Size |
|---|---|---|---|
| P1 | Server Foundation & DB Schema | High | ~3,000 lines |
| P2 | Auth Module | Medium | ~800 lines |
| P3 | Identity, Institutions & Memberships | Medium-High | ~1,500 lines |
| P4 | Sessions, Groups & Enrollment | High | ~2,000 lines |
| P5 | Credit Management | Medium | ~1,000 lines |
| P6 | Interview Config & Question Banks | Medium-High | ~1,500 lines |
| P7 | Interview Orchestration Core | Very High | ~2,500 lines |
| P8 | Interview WebSocket & Real-Time | High | ~1,500 lines |
| P9 | AI & External Service Integration | High | ~2,000 lines |
| P10 | Evaluation & Reporting Pipeline | High | ~2,000 lines |
| P11 | Client Foundation | Medium-High | ~2,000 lines |
| P12 | Client: Student Experience | Very High | ~4,000 lines |
| P13 | Client: Trainer Experience | High | ~3,000 lines |
| P14 | Client: Super Admin Experience | High | ~3,000 lines |
| P15 | Audit, Observability & Hardening | Medium-High | ~1,500 lines |

**Total estimated:** ~31,300 lines of application code (excluding tests).

---

## Key Architectural Decisions (non-negotiable)

1. **Backend controls interview state** — LLM gets one turn at a time, cannot advance sections or skip mandatory questions.
2. **Scoring formula:** `Overall = (Technical × 0.98) + (Communication × 0.02)` — behavioural is separate.
3. **Credit debit only after `first_question_delivered_at`** — not on page load or waiting room.
4. **Tenant isolation** — every DB query must be institution-scoped; trainers limited by `trainer_scope_grant`.
5. **Four independent lifecycle concepts** — key validity, group access, platform entitlement, group membership — never conflated.
6. **PostgreSQL is source of truth** — Redis is for active-session speed only.
7. **Three-service model** — client talks to server only; server calls transcription-service internally.
8. **Idempotency** — credit transactions, key redemptions, interview events all have idempotency keys.
9. **Self-service vs institution-funded** — tracked via `funding_source` on `interview_attempt`, never mixed.
10. **Historical preservation** — reports preserve the config and rubric used during the original interview.
