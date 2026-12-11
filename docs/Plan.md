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

- **P1–P10** are strictly sequential (each builds on the previous).
- **P11** (Client Foundation) can start once P7 API contracts are defined.
- **P12, P13, P14** (role-specific client UIs) can run in parallel after P11.
- **P15** (Hardening) depends on all prior phases.

---

## Phase 1 — Server Foundation & Database Schema

**Goal:** Establish the server project structure, database connection, and all 61 tables from the DBML schema as SQLAlchemy models with Alembic migrations.

**Scope — `server/` only**

### 1.1 Project structure
- Create package layout:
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
  │   ├── schemas/             ← Pydantic request/response schemas (created per-phase as APIs are built)
  │   │   └── __init__.py
  │   ├── services/            ← business logic layer (created per-phase)
  │   │   └── __init__.py
  │   └── routers/             ← FastAPI router modules (created per-phase)
  │       └── __init__.py
  ├── alembic/                 ← Alembic migration environment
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
- Encode composite `Ref:` lines (cross-row tenant checks) as comments/docstrings — these are enforced in application transactions, not simple FKs. Each composite Ref must map to its enforcement point:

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
- Use `timestamptz` for all timestamp columns with `server_default=text("now()")` where specified.
- Use `Mapped[]` / `mapped_column()` declarative style (SQLAlchemy 2.0+).

### 1.3 Alembic initial migration
- Configure Alembic with async PostgreSQL driver (asyncpg).
- Generate initial migration from the full model set.
- Include `CREATE EXTENSION IF NOT EXISTS pgcrypto` and `CREATE EXTENSION IF NOT EXISTS vector` in the migration.
- Verify migration applies cleanly and all 61 tables + indexes are created.

### 1.4 Dependencies update
- `requirements.txt`: add `sqlalchemy[asyncio]>=2.0.30`, `asyncpg>=0.29.0`, `alembic>=1.13.0`, `pydantic-settings>=2.2.0`, `redis[hiredis]>=5.0.0`

### 1.5 Tests
- Test that all models can be imported without circular dependencies.
- Test that the Alembic migration generates valid SQL (offline mode).
- Test database session creation and teardown.

### 1.6 Verification
- `ruff check .` passes
- `mypy .` passes
- `python -m pytest tests/ -v` passes
- Alembic `upgrade head` and `downgrade base` both succeed against a test PostgreSQL instance

---

## Phase 2 — Authentication Module

**Goal:** JWT-based auth with role-based access control, login/register/logout endpoints, and middleware for extracting + validating the current user on every request.

**Scope — `server/app/` (new: `routers/auth.py`, `services/auth.py`, `schemas/auth.py`)**

### 2.1 Password handling
- `passlib[bcrypt]` or `argon2-cffi` for password hashing.
- Hash on registration, verify on login.

### 2.2 JWT tokens
- Access token (short-lived, ~15 min) + refresh token (longer, ~7 days).
- Encode: `user_id`, `roles[]`, `institution_id` (if student), `iat`, `exp`.
- Use `python-jose` or `PyJWT` for encoding/decoding.
- Store refresh token hash in DB or Redis for revocation.

### 2.3 Auth endpoints
- `POST /auth/register` — basic registration: create app_user + user_role (STUDENT default) + student_profile. Accepts an optional `group_key` field but **does not implement key validation, enrollment, or group membership** in this phase — those are stubbed and completed in P4.3 when the full key redemption transaction is built.
- `POST /auth/login` — email + password → access + refresh tokens.
- `POST /auth/refresh` — refresh token → new access token.
- `POST /auth/logout` — revoke refresh token.

### 2.4 RBAC middleware
- `get_current_user` dependency: extract JWT from `Authorization: Bearer` header, decode, load user.
- `require_role(role_code)` dependency: check user has the required role.
- `require_scope(scope_type, entity_id)` dependency: for trainers, check `trainer_scope_grant` rows.

### 2.5 Tests
- Unit tests for password hashing round-trip.
- Unit tests for JWT encode/decode.
- Integration tests for register → login → access protected endpoint → refresh → logout flow.
- Test role enforcement (student cannot access trainer endpoints, etc.).

---

## Phase 3 — Identity, Institutions & Memberships

**Goal:** Full CRUD for users, profiles, institutions, institution memberships, institution transfers, trainer scope grants, and file assets.

**Scope — `server/app/` (new routers, services, schemas for each domain)**

### 3.1 File asset service
- `POST /files/upload` — upload to local storage (S3 adapter later), create `file_asset` row.
- File type validation, size limits, scan_status tracking.

### 3.2 User & profile management
- `GET /users/me` — current user profile.
- `PATCH /users/me` — update display_name, phone, etc.
- Super Admin: `GET /users`, `GET /users/{id}`, `PATCH /users/{id}/status`.
- Student profile: resume upload triggers `resume_extraction_status` lifecycle.
- Trainer profile: basic CRUD.

### 3.3 Institution management (Super Admin only)
- `POST /institutions` — create institution.
- `GET /institutions` — list all.
- `GET /institutions/{id}` — detail with stats.
- `PATCH /institutions/{id}` — update name, status.

### 3.4 Student institution membership
- Auto-created on registration (via group key validation).
- `GET /memberships/me` — student's current membership.
- Enforce one-active-institution-per-student rule.

### 3.5 Institution transfers
- `POST /transfers` — student submits request with reason + evidence files.
- `GET /transfers` — Super Admin lists pending.
- `PATCH /transfers/{id}` — Super Admin approves/rejects.
- **Pre-approval guard:** Block transfer approval if the student has any `interview_attempt` with `attempt_status` in (CREATED, READY, IN_PROGRESS, PAUSED). Return a clear error listing the active attempt IDs. The student or an admin must complete, cancel, or fail those attempts before the transfer can proceed.
- On approval: end current membership, create new membership, transfer audit log.
- Similarly, block transfer if the student has an active group membership with an in-progress group access period — the student must be removed from active groups first (or the transfer handler deactivates them atomically as part of the transfer transaction).

### 3.6 Trainer scope grants (Super Admin)
- `POST /trainers/{id}/scopes` — grant institution/session/group access.
- `GET /trainers/{id}/scopes` — list grants.
- `DELETE /trainers/{id}/scopes/{scope_id}` — revoke grant.

### 3.7 Tests
- Full CRUD integration tests per entity.
- Test tenant isolation (trainer A cannot see trainer B's data).
- Test institution transfer workflow end-to-end.

---

## Phase 4 — Sessions, Groups & Enrollment

**Goal:** Training sessions, student groups, enrollment, group membership with 3-group limit, temporary group keys, student account entitlements, session schedules, and attendance.

**Scope — `server/app/` (new routers, services, schemas)**

### 4.1 Training sessions
- Trainer: `POST /sessions` — create session within authorized institution.
- `GET /sessions` — list sessions (scoped by role + grants).
- `PATCH /sessions/{id}` — update status, dates.
- Scope enforcement via `trainer_scope_grant`.

### 4.2 Student groups
- `POST /sessions/{id}/groups` — trainer creates named group (unique name within session).
- `GET /sessions/{id}/groups` — list groups.
- `PATCH /groups/{id}` — update status, access period.
- Group access period (access_starts_at, access_ends_at) independent of key validity.

### 4.3 Temporary group keys
- `POST /groups/{id}/keys` — trainer generates key (hashed storage, configurable validity/redemption limit).
- `POST /keys/redeem` — student redeems key:
  - If new user: auto-register + create membership + enroll + join group (atomic transaction).
  - If existing user: add to group (check 3-group max, check institution match, check duplicates).
- Transactional enforcement of:
  - Max 3 concurrent active group memberships per student.
  - No duplicate active membership in same group.
  - One-institution-at-a-time rule.
  - Key validity period and redemption count.

### 4.4 Session enrollment
- Auto-created when student joins a group within a session.
- `GET /sessions/{id}/enrollments` — list enrollments (trainer scope).

### 4.5 Student account entitlements
- Created on registration / group join.
- `GET /entitlements/me` — student views their entitlements.
- Admin can extend/reduce (tracked with audit).

### 4.6 Session schedules & attendance
- `POST /sessions/{id}/schedules` — trainer creates schedule.
- `POST /schedules/{id}/attendance` — trainer marks attendance.
- `GET /schedules/{id}/attendance` — attendance report.

### 4.7 Student import (CSV)
- `POST /sessions/{id}/import` — upload CSV, validate, preview.
- `POST /sessions/{id}/import/{job_id}/execute` — process import.
- Track `student_import_job` with row-level success/failure.

### 4.8 Group membership deactivation guards
- When a trainer deactivates or removes a student from a group:
  - Check if the student has any `interview_attempt` with status IN_PROGRESS or PAUSED that was created via an `interview_assignment` linked to that group membership.
  - If active attempts exist: block removal with a clear error listing the active attempt IDs. The attempt must be completed, cancelled, or failed first.
  - If no active attempts: proceed with deactivation. Set `group_membership.membership_status = ENDED` and `left_at = now()`. Historical data (past interviews, reports) remains intact.

### 4.9 Tests
- Integration tests for group key redemption (new user, existing user, limit reached, expired key, duplicate).
- Test 3-group membership limit under concurrent requests.
- Test session schedule + attendance workflow.
- Test group membership deactivation with and without active interviews.

---

## Phase 5 — Credit Management

**Goal:** Student credit wallets, idempotent credit operations, credit requests, batch allocation, and the full credit transaction ledger.

**Scope — `server/app/` (new: `services/credit.py`, `routers/credits.py`, `schemas/credit.py`)**

### 5.1 Credit wallet initialization
- On student registration: create `student_credit_wallet` with balance from active `credit_policy_version` (default 5).
- Create initial `credit_transaction` (type: INITIAL_GRANT).

### 5.2 Credit operations (CreditService)
- `debit_idempotently(wallet_id, attempt_id, idempotency_key)` — deduct 1 credit, return new balance. Uses optimistic locking on `ledger_version`. Only called after `first_question_delivered_at` is set.
- `refund_confirmed_failure(wallet_id, attempt_id)` — restore credit on platform failure, with `PLATFORM_FAILURE_REFUND` transaction type.
- `grant_credits(wallet_id, amount, batch_id, ...)` — add credits from trainer/admin grant.

### 5.3 Credit request workflow
- `POST /credits/request` — student submits request (amount, reason).
- `GET /credits/requests` — trainer views pending (scoped).
- `PATCH /credits/requests/{id}` — trainer approves/rejects.
- On approval: auto-create credit_transaction.

### 5.4 Credit allocation batches
- `POST /credits/allocate` — trainer/admin grants credits to individual or group.
- Creates `credit_allocation_batch` → processes each student → creates `credit_transaction` per student.
- Track batch_status (PENDING → PROCESSING → COMPLETED/PARTIALLY_FAILED).

### 5.5 Credit policy (Super Admin)
- `POST /credits/policy` — create new policy version.
- `GET /credits/policy` — get active policy.
- Affects initial credit grant for new registrations.

### 5.6 Credit endpoints
- `GET /credits/wallet` — student views balance + recent transactions.
- `GET /credits/transactions` — paginated ledger (student or trainer-scoped).
- `GET /credits/usage` — trainer/admin views usage stats.

### 5.7 Tests
- Test idempotent debit (same key twice → one debit).
- Test optimistic locking conflict detection.
- Test refund only on confirmed platform failures.
- Test batch allocation with partial failures.
- Test that assigned interviews never touch student wallet.

---

## Phase 6 — Interview Configuration & Question Banks

**Goal:** Job roles, technologies, competency frameworks, questions, question banks, interview configurations (hierarchical), evaluation rubrics, job descriptions, and student job targets.

**Scope — `server/app/` (new routers, services, schemas)**

### 6.1 Job roles & technologies
- `GET /job-roles` — list available roles (with seniority levels).
- `POST /job-roles` — Super Admin creates.
- `GET /technologies` — list (with parent hierarchy).
- `POST /technologies` — Super Admin creates.

### 6.2 Competency frameworks
- `POST /competency-frameworks` — create framework for a job role.
- `GET /competency-frameworks/{role_id}` — list for role.
- Competency CRUD with parent hierarchy.
- `competency_technology` mapping.

### 6.3 Question management
- `POST /questions` — create question (with type, difficulty, expected answer criteria, common misconceptions).
- `GET /questions` — list with filters (type, difficulty, technology).
- Question versioning (`question_key` + `version_number`).
- Question classification (competency and/or technology mapping).
- **Embedding generation:** On question creation/update, generate a vector embedding (via LLM embedding endpoint or a lightweight model) and store in `question.embedding` + `question.embedding_model`. This enables semantic question retrieval for interview plan generation (P7.4) and adaptive questioning (P9.5). Embedding generation can run async as a background task.

### 6.4 Question banks
- `POST /question-banks` — create bank (global or institution scope).
- `POST /question-banks/{id}/items` — add questions to bank (sort order, mandatory flag, selection weight).
- Bank versioning and publish workflow (DRAFT → PUBLISHED → ARCHIVED).

### 6.5 Evaluation rubrics
- `POST /rubrics` — create rubric (dimensions as JSONB, job-role and optionally institution-scoped).
- Rubric versioning and publish workflow.
- Dimensions define: dimension_code, name, max_score, weight, evaluation criteria.

### 6.6 Interview configurations
- Hierarchical: GLOBAL → INSTITUTION → SESSION.
- `POST /interview-configurations` — create with scope.
- Inheritance: session config overrides institution config overrides global.
- `resolve_configuration(scope_type, institution_id?, session_id?)` → merged effective configuration.
- Settings: duration, difficulty, enabled sections (technical, communication, coding, etc.), follow-up limits, scoring weights (0.98/0.02), question distribution.

### 6.7 Job descriptions
- `POST /job-descriptions` — upload JD (triggers async analysis via LLM in Phase 9).
- `GET /job-descriptions/{id}` — with analysis results.

### 6.8 Student job targets
- `POST /job-targets` — student selects target role (optionally with JD).
- `GET /job-targets/me` — student's targets (one primary).

### 6.9 Tests
- Test configuration hierarchy resolution.
- Test question bank versioning.
- Test rubric validation.

---

## Phase 7 — Interview Orchestration Core

**Goal:** Interview assignments, attempt lifecycle (state machine), plan generation, interview questions, candidate responses, interview events, Redis state management, and context checkpointing. This is the heart of the platform.

**Scope — `server/app/` (new: `services/interview.py`, `services/interview_state.py`, `routers/interviews.py`)**

### 7.1 Interview assignments (trainer-created)
- `POST /interviews/assign` — trainer assigns to individual student or group.
- Creates `interview_assignment` rows (one per student if group).
- Idempotency via `idempotency_key`.
- Tracks `assignment_status` lifecycle.

### 7.2 Interview attempt creation
- `POST /interviews/start` — student or assignment triggers attempt creation.
- Steps:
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
- `READY`: attempt initialized, waiting for WebSocket connection.
- `IN_PROGRESS`: set when `QUESTION_DELIVERED` event received for first question. This is when `first_question_delivered_at` is set and credit debit occurs (self-service only).
- `COMPLETED`: all sections finished or student completes.
- `FAILED`: platform failure detected.
- `EXPIRED`: timer exceeded without completion.

### 7.4 Interview plan generation
- Input: resolved_configuration, candidate_context (resume, job target), question banks.
- Output: ordered list of sections, each with:
  - Mandatory questions (from question bank).
  - AI-generated question slots.
  - Follow-up budget per question and per section.
  - Time allocation.
- Stored as `interview_plan_snapshot` JSONB on the attempt.

### 7.5 Interview question management
- `deliver_next_question(attempt_id)` — advance to next question in plan.
- `record_response(attempt_id, question_id, response_data)` — save candidate_response.
- `generate_follow_up(attempt_id, question_id, response)` — if within budget, request LLM follow-up (Phase 9 provides the actual LLM call).
- Track: `interview_question.question_status` (PLANNED → DELIVERED → ANSWERED → SKIPPED).
- Track: `interview_question.section_code` (INTRODUCTION, PROJECT, TECHNICAL, CODING, SYSTEM_DESIGN, BEHAVIOURAL).

### 7.6 Redis state manager
- `InterviewStateManager` class:
  - `initialize(attempt_id, plan)` — store live state.
  - `get_state(attempt_id)` → current section, question index, follow-up counts, timers.
  - `update_state(attempt_id, mutation)` — atomic update.
  - `clear(attempt_id)` — on completion/failure.
- State includes: `current_section`, `current_sequence`, `follow_ups_used_per_question`, `follow_ups_used_per_section`, `section_time_remaining`, `total_time_remaining`.
- PostgreSQL remains durable source of truth; Redis is for active-session speed.

### 7.7 Context checkpointing
- Periodically persist `context_checkpoint` JSONB on `interview_attempt` for crash recovery.
- On reconnect: load checkpoint, compare with Redis state, reconcile.

### 7.8 Interview events
- Record all lifecycle events: `ATTEMPT_CREATED`, `QUESTION_DELIVERED`, `RESPONSE_SUBMITTED`, `FOLLOW_UP_GENERATED`, `SECTION_TRANSITION`, `INTERVIEW_COMPLETE`, `INTERVIEW_FAILED`, `TAB_SWITCH`, `VISIBILITY_CHANGE`, `FULLSCREEN_EXIT`, `COPY_PASTE`, etc.
- Each event has `idempotency_key` to prevent duplicates.

### 7.9 Tests
- Test attempt state machine transitions (valid and invalid).
- Test plan generation with different configurations.
- Test Redis state manager CRUD.
- Test credit debit timing (only after first question delivered).
- Test reconnection with context checkpoint.

---

## Phase 8 — Interview WebSocket & Real-Time

**Goal:** WebSocket endpoint for live interview communication, message protocol, timer management, section transitions, reconnection support, and proctoring event capture.

**Scope — `server/app/` (new: `routers/ws.py`, update `services/interview.py`)**

### 8.1 WebSocket endpoint
- `WS /interviews/{attempt_id}/ws` — authenticated WebSocket connection.
- Validate: attempt exists, belongs to current user, status is READY or IN_PROGRESS or PAUSED.

### 8.2 Message protocol (JSON over WebSocket)
- **Server → Client:**
  - `QUESTION_DELIVER` — question text, section, sequence, is_coding, timer info.
  - `SECTION_TRANSITION` — new section starting.
  - `FOLLOW_UP` — AI-generated follow-up question.
  - `INTERVIEW_COMPLETE` — interview finished.
  - `TIMER_UPDATE` — remaining time broadcast.
  - `ERROR` — error notification.
  - `RECONNECTED` — state restored after reconnect.

- **Client → Server:**
  - `QUESTION_DELIVERED_ACK` — client confirms question displayed.
  - `RESPONSE_SUBMIT` — text or voice response payload.
  - `CODE_SUBMIT` — coding submission.
  - `INTERVIEW_COMPLETE_REQUEST` — student requests completion.
  - `PROCTORING_EVENT` — tab switch, visibility change, etc.
  - `PING` — keepalive.

### 8.3 Timer management
- Server-side timers (not client-trusted):
  - Overall interview timer.
  - Per-section timer.
  - Question delivery timeout.
- Timer events trigger auto-advance or auto-complete.

### 8.4 Section transitions
- Automatic transition when section questions exhausted or section time expired.
- Server controls transitions; client displays them.

### 8.5 Follow-up limit enforcement
- After each response, check: `follow_ups_used_per_question < max_followups_per_question` AND `follow_ups_used_per_section < max_followups_per_section`.
- If within budget: request follow-up generation (LLM call in Phase 9).
- If budget exhausted: advance to next planned question.

### 8.6 Reconnection
- On WebSocket disconnect: atomically persist checkpoint then set attempt status to PAUSED (checkpoint write must complete before status change to avoid partial state on crash).
- **Single-active-connection enforcement:** Each attempt allows only one WebSocket connection at a time. On reconnect, if an old connection is still open, force-close it before accepting the new one. Use a Redis lock keyed on `attempt_id` to prevent two connections racing.
- On reconnect: validate identity, restore state from Redis (or checkpoint if Redis was cleared), resume from last delivered question.
- Grace period before marking as EXPIRED.

### 8.7 Proctoring events
- Record client-reported events: tab switch, visibility change, fullscreen exit, copy/paste.
- Store as `interview_event` with `event_category: INTEGRITY`.
- No automatic cheating classification.

### 8.8 Tests
- WebSocket connection lifecycle tests.
- Message protocol validation.
- Timer expiration handling.
- Reconnection and state restoration.
- Concurrent interview isolation.

---

## Phase 9 — AI & External Service Integration

**Goal:** LLM integration (DeepSeek), prompt template system, resume extraction, JD analysis, interview turn evaluation, follow-up generation, transcription bridge, and coding platform adapter.

**Scope — `server/app/` (new: `services/llm.py`, `services/transcription_bridge.py`, `services/coding_platform.py`, `schemas/ai.py`)**

### 9.1 LLM service
- `LLMService` class with provider abstraction (DeepSeek primary, extensible).
- Async HTTP calls to DeepSeek API.
- Retry with exponential backoff.
- Track every call: create `llm_run` + `llm_call_attempt` rows with tokens, cost, latency.
- Structured output parsing (JSON schema validation).

### 9.2 Prompt template system
- Load prompt templates from DB (`prompt_template` table).
- Template variables filled from context (resume, question, response, history).
- Version-controlled templates per operation type.
- Operation types: RESUME_EXTRACTION, JOB_DESCRIPTION_ANALYSIS, INTERVIEW_PLAN, INTERVIEW_TURN, FOLLOW_UP, EVALUATION, RECOMMENDATION, REPORT_GENERATION.

### 9.3 Resume extraction pipeline
- Triggered on resume upload.
- LLM extracts: skills, projects, experience, education, technologies, claims.
- Stored as `resume_data` JSONB on `student_profile`.
- Track extraction status and revision.
- **Embedding generation:** After extraction, generate a vector embedding of the resume content and store in `student_profile.resume_embedding` + `student_profile.resume_embedding_model`. Used for semantic context retrieval during interview plan generation (P7.4) and learning resource matching (P10.3).

### 9.4 Job description analysis
- Triggered on JD upload.
- LLM extracts: required skills, technologies, experience, competencies, seniority.
- Stored as `analysis_result` JSONB on `job_description`.
- **Embedding generation:** Generate a vector embedding of the JD content for semantic matching against competencies and question banks during role calibration.

### 9.5 Interview turn processing
- After each candidate response:
  1. Build context: interview plan, section, question, response, prior responses. Use `candidate_response.context_embedding` vectors (when available) for semantic retrieval of the most relevant prior responses to fit in the LLM context window, rather than sending all prior responses.
  2. Call LLM: evaluate response quality + determine if follow-up warranted.
  3. If follow-up warranted and within budget: LLM generates follow-up question text.
  4. Store `llm_run` with `result_summary` (evaluation + optional follow-up).
  5. If follow-up: create new `interview_question` (source: AI_GENERATED) and deliver.
  6. If no follow-up: advance to next planned question.
- **Context embedding:** After storing each `candidate_response`, generate a vector embedding of the response text and store in `candidate_response.context_embedding` + `candidate_response.context_embedding_model`. This runs async (non-blocking to the interview flow) and enables multi-turn semantic context retrieval (SRS §9.2).
- **LLM failure fallback:** If the LLM call fails after all retry attempts:
  - For follow-up generation: skip the follow-up and advance to the next mandatory question. Record a `SYSTEM` event noting the LLM failure.
  - For core question generation (AI_GENERATED sections like project/experience): deliver a pre-defined fallback question for that section from the question bank, if available.
  - If LLM failure prevents any question delivery for >30 seconds: set `attempt_status = PAUSED`, notify the client, and allow recovery when the LLM is available again.
  - Never fail the entire interview for a single LLM call failure.

### 9.6 Server → Transcription-service bridge
- When candidate submits voice response:
  1. Stream audio to transcription-service via internal HTTP POST or WebSocket.
  2. Receive transcript.
  3. Create `transcription_job` + `transcription_attempt` rows.
  4. Store transcript as `candidate_response.response_text`.
  5. Mark response as final.
  6. **Trigger speech analysis** (step 9.6.1 below).

### 9.6.1 Speech feedback analysis pipeline (SRS §12)
- After transcription completes, run speech analysis on the transcript to populate the `transcription_job` speech metrics fields:
  - `speaking_rate_wpm` — words / duration in minutes (from transcript word count + audio duration).
  - `long_pause_count` — count of pauses >3 seconds (derived from transcription-service word-level timestamps, if available, or estimated from transcript gaps).
  - `filler_word_count` — count occurrences of filler words (um, uh, like, you know, basically, etc.) via pattern matching on transcript text.
  - `clarity_score` — LLM-evaluated clarity of the response (0–100).
  - `relevance_score` — LLM-evaluated relevance to the question asked (0–100).
  - `transcription_completeness` — ratio of confident words to total words from the transcription provider confidence scores.
  - `speech_feedback` — JSONB with structured coaching feedback generated by LLM (speaking pace guidance, filler word reduction, clarity improvement tips).
- **Implementation:** Split into two stages:
  1. **Heuristic metrics** (speaking_rate, filler_count, long_pauses, completeness): computed synchronously from the transcript text + audio metadata. No LLM needed.
  2. **LLM-evaluated metrics** (clarity_score, relevance_score, speech_feedback): computed as a background task via a dedicated `SPEECH_ANALYSIS` LLM operation type. Track via `speech_analysis_status` (QUEUED → RUNNING → SUCCEEDED/FAILED) and `speech_analysed_at`.
- Store `speech_analysis_version` and `speech_analysis_model_version` for reproducibility.
- Speech feedback is included in the interview report (P10.4) and displayed to students (P12.7).
- **Non-discriminatory:** Per SRS §12, accent, voice pitch, and speaking style must not be treated as proxies for technical ability. The LLM prompt must explicitly instruct against this.

### 9.7 External coding platform adapter
- `CodingPlatformService`:
  - `get_problem(role, difficulty, category)` → problem statement, constraints, languages.
  - `submit_code(problem_id, language, source_code)` → execution result.
  - `get_result(submission_id)` → test cases passed, runtime, memory.
- Adapter pattern: single interface, implementation depends on provider's API.
- Track: `coding_submission` + `coding_execution_result`.
- Record coding-related `interview_event` rows (with `provider_event_status`).

### 9.8 Tests
- Mock LLM responses for unit tests.
- Test prompt template variable substitution.
- Test resume extraction output parsing.
- Test follow-up generation respects budget limits.
- Test transcription bridge error handling.
- Test coding platform adapter with mock provider.

---

## Phase 10 — Evaluation & Reporting Pipeline

**Goal:** Post-interview evaluation (technical, communication, behavioural), evidence-backed scoring, recommendations, learning resources, interview reports, and export generation.

**Scope — `server/app/` (new: `services/evaluation.py`, `services/report.py`, `services/recommendation.py`, `routers/reports.py`)**

### 10.1 Evaluation pipeline (async worker)
- Triggered after `interview_attempt.attempt_status = COMPLETED`.
- Runs as background task (or RQ worker for production).
- Steps:
  1. Load full attempt data: questions, responses, transcripts, coding results, events.
  2. For each evaluation type (TECHNICAL, COMMUNICATION, BEHAVIOURAL):
     a. Load relevant rubric (`evaluation_rubric` with `dimensions` JSONB).
     b. Build evaluation context.
     c. Call LLM with evaluation prompt.
     d. Parse structured evaluation output.
     e. Create `evaluation_result` row.
     f. Create `evaluation_dimension_result` rows (one per rubric dimension).
     g. Create `evaluation_evidence` rows linking scores to source responses/transcripts/coding results.
  3. Calculate overall score: `(Technical × 0.98) + (Communication × 0.02)`.
  4. If insufficient evidence for a dimension: mark `evaluation_status = INSUFFICIENT_EVIDENCE`.

### 10.2 Scoring rules
- Overall: `(Technical × 0.98) + (Communication × 0.02)` — non-negotiable formula.
- Technical readiness combines: fundamentals, practical knowledge, coding, projects, system design.
- Component weights defined in rubric dimensions.
- Behavioural: evaluated and reported independently, does not enter the formula unless `behavioural_in_overall = true` in configuration.

### 10.3 Student recommendations
- After evaluation:
  1. Identify weak dimensions (below threshold score or low confidence).
  2. Map weak dimensions to competencies.
  3. Generate recommendation text via LLM.
  4. Find relevant `learning_resource` entries: first filter by `learning_resource_competency` mapping to the weak competencies, then rank by **pgvector similarity** between the `learning_resource.embedding` and the student's `resume_embedding` / evaluation context. This is a primary vector search use case (SRS §18.3), not optional.
  5. Create `student_recommendation` + `recommendation_resource` rows.

### 10.4 Interview report generation
- After evaluation + recommendations:
  1. Build report payload (JSONB) containing:
     - Student info, interview config, scores, dimension breakdowns.
     - Strengths, weaknesses, knowledge gaps.
     - Evidence references.
     - Recommendations.
     - Speech feedback (from transcription analysis).
  2. Generate narrative summary via LLM.
  3. Create `interview_report` row (status: PENDING → GENERATING → READY).
  4. Content integrity: `content_sha256` hash.

### 10.5 Report endpoints
- `GET /reports/{attempt_id}` — student views own report (or trainer views authorized student's report).
- `GET /reports/group/{group_id}` — trainer views group analytics.
- `GET /reports/institution/{id}` — Super Admin views institution analytics.

### 10.6 Report exports
- `POST /reports/export` — request XLSX or PDF export.
- Creates `report_export` row (status: QUEUED → GENERATING → COMPLETED).
- Background task generates file → stores as `file_asset`.
- `GET /reports/export/{id}/download` — download generated file.
- XLSX: multi-sheet (Summary, Scores, Technology Breakdown, etc. per SRS §14.2).
- **Group names must appear in all export sheets** where students are listed — the group name, session name, and institution name must be included as columns per SRS §3.4 ("displayed consistently in dashboards, attendance, reports, exports and student views").
- For institution-wide exports (Super Admin): implement streaming/chunked generation to handle large datasets (thousands of students) without exhausting memory. Use cursor-based DB pagination and streaming XLSX write.

### 10.7 Report share consent
- `POST /reports/{id}/consent` — student grants consent for trainer to view.
- `DELETE /reports/{id}/consent/{consent_id}` — student revokes.
- Consent scopes: VIEW, VIEW_AND_EXPORT.

### 10.8 Tests
- Test evaluation pipeline with mock LLM outputs.
- Test scoring formula correctness.
- Test insufficient-evidence handling.
- Test report generation.
- Test export file creation.
- Test consent enforcement.

---

## Phase 11 — Client Foundation

**Goal:** Establish the React application architecture: design system, routing, authentication flow, layout, API client, and WebSocket client.

**Scope — `client/src/` (replace scaffold with real application)**

### 11.1 Dependencies
- Add: `react-router-dom`, `@tanstack/react-query`, `axios`, `zustand` (or similar state management), `tailwindcss` (or design system of choice), `lucide-react` (icons).

### 11.2 Design system
- Color tokens, typography scale, spacing.
- Base components: Button, Input, Select, TextArea, Card, Modal, Table, Badge, Toast, Spinner, EmptyState, ErrorState.
- Layout components: Sidebar, Header, PageContainer, BreadcrumbNav.
- Premium, modern SaaS aesthetic (per SRS §21 non-functional requirements).
- Dark/light mode support.
- WCAG 2.1 AA compliant (contrast, focus states, keyboard nav).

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
- Login form → store tokens in memory (access) + httpOnly cookie (refresh).
- Auto-refresh on 401.
- Role-based route guards.
- Redirect to role-appropriate dashboard on login.

### 11.5 API client
- Axios instance with base URL, interceptors for auth tokens, error handling.
- React Query hooks per domain (useAuth, useInstitutions, useSessions, etc.).

### 11.6 WebSocket client
- Reconnecting WebSocket wrapper for interview communication.
- Message serialization/deserialization.
- Connection state management.

### 11.7 Tests
- Component tests for base design system components.
- Route guard tests.

---

## Phase 12 — Client: Student Experience

**Goal:** All student-facing pages and the live interview UI.

**Scope — `client/src/` (new pages + components under `/student/`)**

> **Can run in parallel with P13 and P14 after P11 is complete.**

### 12.1 Student dashboard
- Profile completion progress.
- Resume status.
- Target job role.
- Available credits.
- Upcoming assigned interviews.
- Self-service interview creation.
- Interview history list.
- Latest report summary.
- Knowledge gap highlights.

### 12.2 Profile & resume management
- Edit profile form.
- Resume upload with extraction status indicator.
- View extracted resume data.

### 12.3 Job target selection
- Select job role from available roles.
- Optionally upload job description.
- Set primary target.

### 12.4 Credit management
- View balance + transaction history.
- Request additional credits form.
- View request status.

### 12.5 Interview creation (self-service)
- Select job role, confirm configuration.
- Confirm credit consumption warning.
- Start interview → redirect to interview UI.

### 12.6 Live interview UI
- **This is the most complex client component.**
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
- Overall readiness score (prominent display).
- Technical vs communication breakdown.
- Dimension-level scores with evidence references.
- Strengths and weaknesses.
- Knowledge gaps.
- Coding performance.
- Speech feedback.
- Consent management (grant/revoke sharing).

### 12.8 Recommendations viewer
- Prioritized list of improvement recommendations.
- Linked learning resources.
- Track status (accepted, dismissed, completed).

### 12.9 Group memberships
- List current groups with access period status.
- Redeem group key form.

### 12.10 Tests
- Interview UI component tests.
- WebSocket message handling tests.
- Timer display tests.

---

## Phase 13 — Client: Trainer Experience

**Goal:** All trainer-facing pages for session, group, student, interview, and credit management.

**Scope — `client/src/` (new pages + components under `/trainer/`)**

> **Can run in parallel with P12 and P14 after P11 is complete.**

### 13.1 Trainer dashboard
- Associated institutions.
- Active sessions list.
- Student groups overview.
- Upcoming classes/interviews.
- Completion stats.
- Pending credit requests.
- Students requiring attention.

### 13.2 Session management
- Create session within authorized institution.
- Session list with filters (status, date).
- Session detail (groups, enrollments, schedules).

### 13.3 Group management
- Create group within session (required name, unique).
- Generate temporary group keys (configure validity, redemption limit).
- View key status and redemption count.
- View/manage group members.
- Adjust group access period.
- Individual student access overrides.

### 13.4 Student management
- View students within authorized sessions.
- Student detail (profile, memberships, interview history, credits).
- Remove/deactivate student from group.

### 13.5 Interview assignment
- Assign to individual student or entire group.
- Select configuration, job role, difficulty.
- Schedule interview.
- Monitor assignment status.
- View completion status.

### 13.6 Scheduling
- Create session schedules.
- View calendar/timeline.
- Mark attendance.

### 13.7 Credit management
- View pending credit requests.
- Approve/reject with notes.
- Allocate credits to individual or group.
- View credit usage stats.

### 13.8 Reports
- View individual student reports (within scope).
- View group-level analytics (averages, comparisons, trends).
- Export group reports.

### 13.9 Bulk CSV import
- Upload CSV.
- Preview validated data.
- Execute import.
- View import results (success/failure counts).

### 13.10 Tests
- Group key generation + display tests.
- Interview assignment flow tests.
- CSV import preview tests.

---

## Phase 14 — Client: Super Admin Experience

**Goal:** All Super Admin-facing pages for platform-wide management, analytics, and configuration.

**Scope — `client/src/` (new pages + components under `/admin/`)**

> **Can run in parallel with P12 and P13 after P11 is complete.**

### 14.1 Super Admin dashboard
- Platform totals (trainers, institutions, students, groups, interviews).
- Institution-wise performance overview.
- Platform-wide interview stats.
- Credit usage overview.
- Pending transfer requests count.

### 14.2 Institution management
- Create institution.
- List all institutions with stats.
- Institution detail (trainers, sessions, students, analytics).
- Update institution status.

### 14.3 Trainer management
- Create trainer accounts.
- List all trainers.
- Trainer detail (scope grants, sessions, activity).
- Manage scope grants (assign institution/session/group access).
- Suspend/reactivate trainers.

### 14.4 Interview configuration
- Global configuration management.
- Institution-level configuration overrides.
- View resolved effective configuration.

### 14.5 Question bank management
- Create/edit question banks.
- Add/remove/reorder questions.
- Publish/archive banks.
- Question CRUD with metadata (difficulty, type, competency, technology).

### 14.6 Evaluation rubric management
- Create/edit rubrics.
- Define dimensions with weights.
- Publish/archive rubrics.

### 14.7 Credit policy management
- View/create credit policy versions.
- Set default initial credits.

### 14.8 Transfer request review
- List pending transfer requests.
- View student details + evidence.
- Approve/reject with decision note.

### 14.9 Platform analytics
- Institution-wide reports.
- Cross-institution comparisons.
- Interview completion trends.
- Score distributions.
- Credit utilization.

### 14.10 Tests
- Scope grant management flow tests.
- Configuration hierarchy display tests.
- Analytics data display tests.

---

## Phase 15 — Audit, Observability & Hardening

**Goal:** Audit logging, outbox event publishing, rate limiting, error handling standardization, tenant isolation verification, integration tests, and end-to-end tests.

**Scope — all services**

### 15.1 Audit logging service
- `AuditService.record(actor, event_name, entity_type, entity_id, before, after, metadata)`.
- Called from all state-changing service operations.
- Stored in `audit_log` table with institution scope.

### 15.2 Outbox event publisher
- `OutboxPublisher`:
  - On important domain events (interview completed, report ready, credit change): insert into `outbox_event`.
  - Background worker polls outbox, publishes to Redis pub/sub (or message queue).
  - Track `attempt_count`, `next_attempt_at`, `last_error`.
- Enables future integrations (notifications, webhooks) without changing core services.

### 15.3 Request middleware
- Request ID generation + propagation (via `X-Request-ID` header).
- Request logging (method, path, status, duration).
- Tenant context extraction + propagation.

### 15.4 Rate limiting
- Per-endpoint rate limits (configurable).
- Higher limits for interview WebSocket.
- Redis-backed token bucket or sliding window.

### 15.4.1 Performance & scalability
- **Connection pooling:** Configure SQLAlchemy async engine with `pool_size`, `max_overflow`, `pool_recycle` tuned for concurrent interview load. Document recommended values for different deployment sizes.
- **Dashboard query optimization:** Add materialized views or pre-computed aggregation tables for dashboard statistics (total students, completion rates, score averages). Refresh on a schedule or via outbox events.
- **Dashboard caching:** Cache expensive dashboard queries in Redis with TTL (e.g., 60s for trainer dashboard stats, 300s for Super Admin institution analytics). Invalidate on relevant write operations.
- **Worker scaling:** Document scaling strategy for background tasks (evaluation, report generation, speech analysis): use RQ with configurable worker count per queue. Separate queues for latency-sensitive (interview turn processing) vs. batch (report export, evaluation).
- **WebSocket connection limits:** Configure maximum concurrent WebSocket connections per server instance. Use Redis pub/sub for multi-instance WebSocket coordination if horizontally scaled.
- **Database indexes:** Verify that all query patterns in P3–P10 are covered by existing DBML indexes. Add covering indexes for dashboard aggregation queries.

### 15.5 Error handling standardization
- Consistent error response format: `{ "error": { "code": "...", "message": "...", "details": [...] } }`.
- Map domain exceptions to appropriate HTTP status codes.
- Never leak internal details in production errors.

### 15.6 Tenant isolation verification
- Automated tests that verify every query path is tenant-scoped.
- Test that trainer A cannot access trainer B's data.
- Test that student from institution X cannot see institution Y data.
- Test that scope grants correctly restrict access.

### 15.7 Integration test suite
- End-to-end flows:
  - Super Admin creates institution → creates trainer → grants scope.
  - Trainer creates session → group → generates key.
  - Student registers with key → joins group → starts self-service interview → completes → gets report.
  - Trainer assigns interview → student completes → trainer views report.
  - Student requests credits → trainer approves → student uses credits.
  - Student requests institution transfer → Super Admin approves.
- All tests run against a real PostgreSQL + Redis (via Docker Compose or testcontainers).

### 15.8 Client E2E tests
- Playwright or Cypress E2E tests for critical flows:
  - Login → Dashboard.
  - Student interview flow (mocked LLM/transcription).
  - Trainer group management flow.

### 15.9 Production readiness
- Docker Compose for local development (PostgreSQL, Redis, all 3 services).
- Environment variable documentation.
- Health check endpoints verified for all services.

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

## Key Architectural Decisions (from CLAUDE.md / SRS)

These are non-negotiable constraints that every phase must respect:

1. **Backend controls interview state** — the LLM gets one turn at a time, cannot advance sections or skip mandatory questions.
2. **Scoring formula:** `Overall = (Technical × 0.98) + (Communication × 0.02)` — behavioural is separate.
3. **Credit debit only after `first_question_delivered_at`** — not on page load or waiting room.
4. **Tenant isolation** — every DB query must be institution-scoped; trainers limited by `trainer_scope_grant`.
5. **Four independent lifecycle concepts** — key validity, group access, platform entitlement, group membership — never conflated.
6. **PostgreSQL is source of truth** — Redis is for active-session speed only.
7. **Three-service model** — client talks to server only; server calls transcription-service internally.
8. **Idempotency** — credit transactions, key redemptions, interview events all have idempotency keys.
9. **Self-service vs institution-funded** — tracked via `funding_source` on `interview_attempt`, never mixed.
10. **Historical preservation** — reports preserve the config and rubric used during the original interview.
