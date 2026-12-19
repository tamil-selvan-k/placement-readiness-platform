# API Reference — Placement Readiness Platform

**Base URL:** `http://localhost:8000`  
**Auth:** HTTP-only cookie (`access_token`) set on login, or `Authorization: Bearer <token>` header as fallback.  
**Content-Type:** `application/json` for all request/response bodies.

Role abbreviations used in this doc:

| Tag | Meaning |
|---|---|
| `public` | No auth required |
| `student` | Requires active student account |
| `trainer` | Requires active trainer account with a valid scope grant |
| `admin` | Requires SUPER_ADMIN role |
| `any-auth` | Any authenticated, active user |

---

## Authentication — `/auth`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/auth/register` | `public` | Register new student account. Optional `group_key` auto-joins a group. |
| `POST` | `/auth/login` | `public` | Email + password → `access_token` (body + cookie) + `refresh_token` (cookie only). |
| `POST` | `/auth/refresh` | `public` | Rotate tokens using the `refresh_token` cookie. |
| `POST` | `/auth/logout` | `any-auth` | Revoke current refresh token; clears cookies. |

---

## Users — `/users`

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/users/me` | `any-auth` | Current user profile. |
| `PATCH` | `/users/me` | `any-auth` | Update display name, avatar, etc. |
| `GET` | `/users/me/student-profile` | `student` | Student-specific profile (resume status, job targets). |
| `GET` | `/users` | `admin` | List all users. |
| `GET` | `/users/{user_id}` | `admin` | Get user by ID. |
| `PATCH` | `/users/{user_id}/status` | `admin` | Activate / deactivate a user account. |

---

## Files — `/files`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/files/upload` | `any-auth` | Upload a file (resume, evidence, etc.). Returns `file_asset_id`. |

---

## Institutions — `/institutions`, `/memberships`, `/transfers`, `/trainers`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/institutions` | `admin` | Create institution. |
| `GET` | `/institutions` | `admin` | List all institutions. |
| `GET` | `/institutions/{institution_id}` | `admin` | Get institution detail. |
| `PATCH` | `/institutions/{institution_id}` | `admin` | Update institution. |
| `GET` | `/memberships/me` | `student` | Get own institution membership. |
| `POST` | `/transfers` | `student` | Request institution transfer (with reason + evidence). |
| `GET` | `/transfers` | `admin` | List pending transfer requests. |
| `PATCH` | `/transfers/{transfer_id}` | `admin` | Approve or reject transfer. Blocked if student has active attempts. |
| `POST` | `/trainers/{trainer_user_id}/scopes` | `admin` | Grant a scope (session / institution) to a trainer. |
| `GET` | `/trainers/{trainer_user_id}/scopes` | `admin` | List active scope grants for a trainer. |
| `DELETE` | `/trainers/{trainer_user_id}/scopes/{scope_id}` | `admin` | Revoke a trainer scope grant. |

---

## Sessions & Groups — `/sessions`, `/groups`, `/schedules`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/sessions` | `trainer` | Create training session within an authorized institution. |
| `GET` | `/sessions` | `trainer` | List sessions scoped to trainer's grants. |
| `GET` | `/sessions/{session_id}` | `trainer` | Session detail. |
| `PATCH` | `/sessions/{session_id}` | `trainer` | Update session. |
| `POST` | `/sessions/{session_id}/groups` | `trainer` | Create student group within session. |
| `GET` | `/sessions/{session_id}/groups` | `trainer` | List groups in session. |
| `PATCH` | `/groups/{group_id}` | `trainer` | Update group (name, access period). |
| `DELETE` | `/groups/{group_id}/members/{group_membership_id}` | `trainer` | Deactivate membership. Blocked if student has IN_PROGRESS or PAUSED attempts. |
| `GET` | `/sessions/{session_id}/enrollments` | `trainer` | List session enrollments. |
| `POST` | `/sessions/{session_id}/schedules` | `trainer` | Add a schedule entry to a session. |
| `POST` | `/schedules/{schedule_id}/attendance` | `trainer` | Record attendance for a schedule. |
| `GET` | `/schedules/{schedule_id}/attendance` | `trainer` | List attendance records. |
| `POST` | `/sessions/{session_id}/import` | `trainer` | Upload student CSV — validates and returns a preview (`student_import_job`). |
| `POST` | `/sessions/{session_id}/import/{job_id}/execute` | `trainer` | Execute a previously created import job. |

---

## Group Keys & Entitlements — `/groups`, `/keys`, `/entitlements`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/groups/{group_id}/keys` | `trainer` | Generate a temporary group key (hashed, configurable validity + redemption limit). |
| `POST` | `/keys/redeem` | `public` | Redeem a group key. New user: auto-registers + joins. Existing user: joins group (3-group max enforced). |
| `GET` | `/entitlements/me` | `student` | Current student's account entitlements. |

---

## Credits — `/credits`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/credits/request` | `student` | Submit a credit top-up request. |
| `GET` | `/credits/requests` | `trainer` | List credit requests scoped to trainer's institution/session. |
| `PATCH` | `/credits/requests/{request_id}` | `trainer` | Approve or reject a credit request. |
| `POST` | `/credits/allocate` | `trainer` | Batch-allocate credits to students or a group. |
| `POST` | `/credits/policy` | `admin` | Create a new credit policy version (default initial balance). |
| `GET` | `/credits/policy` | `admin` | Get current active policy. |
| `GET` | `/credits/wallet` | `student` | Student's wallet (balance + summary). |
| `GET` | `/credits/transactions` | `student` | Paginated credit transaction ledger. |
| `GET` | `/credits/usage` | `trainer` | Credit usage stats for trainer's scope. |

---

## Interview Configuration — `/job-roles`, `/technologies`, `/competency-frameworks`, `/competencies`, `/questions`, `/question-banks`, `/rubrics`, `/interview-configurations`, `/job-descriptions`, `/job-targets`

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/job-roles` | `any-auth` | List job roles. |
| `POST` | `/job-roles` | `admin` | Create job role. |
| `GET` | `/technologies` | `any-auth` | List technologies (tree structure). |
| `POST` | `/technologies` | `admin` | Create technology (optional parent). |
| `POST` | `/competency-frameworks` | `admin` | Create competency framework for a job role. |
| `GET` | `/competency-frameworks/{role_id}` | `any-auth` | Get framework for role. |
| `POST` | `/competency-frameworks/{framework_id}/competencies` | `admin` | Add competency (optional parent for hierarchy). |
| `GET` | `/competency-frameworks/{framework_id}/competencies` | `any-auth` | List competencies in framework. |
| `POST` | `/competencies/{competency_id}/technologies` | `admin` | Map technology to competency. |
| `DELETE` | `/competencies/{competency_id}/technologies/{technology_id}` | `admin` | Remove technology mapping. |
| `POST` | `/questions` | `trainer` | Create question (with version, type, difficulty, classifications). |
| `GET` | `/questions` | `trainer` | List questions with filters. |
| `POST` | `/question-banks` | `trainer` | Create question bank (DRAFT). |
| `GET` | `/question-banks` | `trainer` | List question banks. |
| `GET` | `/question-banks/{bank_id}` | `trainer` | Question bank detail with items. |
| `POST` | `/question-banks/{bank_id}/items` | `trainer` | Add question to bank (sort order, mandatory, weight). |
| `DELETE` | `/question-banks/{bank_id}/items/{item_id}` | `trainer` | Remove question from bank. |
| `PATCH` | `/question-banks/{bank_id}/publish` | `trainer` | Publish bank (DRAFT → PUBLISHED). |
| `PATCH` | `/question-banks/{bank_id}/archive` | `trainer` | Archive bank (PUBLISHED → ARCHIVED). |
| `POST` | `/rubrics` | `trainer` | Create evaluation rubric with dimension JSONB (DRAFT). |
| `GET` | `/rubrics` | `trainer` | List rubrics. |
| `GET` | `/rubrics/{rubric_id}` | `trainer` | Rubric detail. |
| `PATCH` | `/rubrics/{rubric_id}/publish` | `trainer` | Publish rubric. |
| `PATCH` | `/rubrics/{rubric_id}/archive` | `trainer` | Archive rubric. |
| `POST` | `/interview-configurations` | `trainer` | Create config at GLOBAL / INSTITUTION / SESSION scope. |
| `GET` | `/interview-configurations/resolve` | `any-auth` | Resolve effective config from scope hierarchy. Query params: `scope_type`, `institution_id?`, `session_id?`. |
| `POST` | `/job-descriptions` | `trainer` | Upload JD (triggers async LLM analysis + embedding). |
| `GET` | `/job-descriptions/{jd_id}` | `trainer` | JD detail + analysis result. |
| `POST` | `/job-targets` | `student` | Set student job target (role + JD). |
| `GET` | `/job-targets/me` | `student` | List own job targets. |

---

## Interviews — `/interviews`

| Method | Path | Role | Description |
|---|---|---|---|
| `POST` | `/interviews/assign` | `trainer` | Create assignment(s) for student or group. Idempotent via `idempotency_key`. |
| `GET` | `/interviews/assignments` | `trainer` | List assignments scoped to trainer. |
| `GET` | `/interviews/assignments/{assignment_id}` | `trainer` | Assignment detail. |
| `PATCH` | `/interviews/assignments/{assignment_id}` | `trainer` | Update assignment (e.g. reschedule). |
| `POST` | `/interviews/start` | `student` | Start interview: validate eligibility → snapshot config → generate plan → create attempt. Returns `attempt_id`. |
| `GET` | `/interviews/` | `student` | List own attempts. |
| `GET` | `/interviews/{attempt_id}` | `student` | Attempt detail + plan snapshot. |
| `PATCH` | `/interviews/{attempt_id}/status` | `student` | Manual status transition (e.g. CANCEL). |
| `POST` | `/interviews/{attempt_id}/questions/next` | `student` | Deliver the next planned question. |
| `GET` | `/interviews/{attempt_id}/questions` | `student` | List all interview questions for attempt. |
| `POST` | `/interviews/{attempt_id}/questions/{question_id}/respond` | `student` | Submit response to a question. |
| `POST` | `/interviews/{attempt_id}/questions/{question_id}/follow-up` | `student` | Request a follow-up question (within budget). |
| `POST` | `/interviews/{attempt_id}/checkpoint` | `student` | Persist context checkpoint for crash recovery. |
| `POST` | `/interviews/{attempt_id}/events` | `student` | Record an interview event (proctoring, lifecycle). |
| `GET` | `/interviews/{attempt_id}/events` | `student` | List events for attempt. |
| `GET` | `/interviews/{attempt_id}/transcription` | `student` | List transcription results for attempt. |

---

## WebSocket — Live Interview

| Protocol | Path | Auth | Description |
|---|---|---|---|
| `WS` | `/interviews/{attempt_id}/ws` | cookie or `?token=` | Live interview session. Only one active connection per attempt enforced via Redis lock. |

### Server → Client message types

| Type | Payload | Description |
|---|---|---|
| `QUESTION_DELIVER` | `question_id`, `text`, `section`, `seq` | Deliver a question to the client. |
| `SECTION_TRANSITION` | `from_section`, `to_section` | Notify section change. |
| `FOLLOW_UP` | `question_id`, `text` | Deliver an AI-generated follow-up. |
| `INTERVIEW_COMPLETE` | — | Interview finished. |
| `TIMER_UPDATE` | `remaining_seconds` | Periodic timer tick. |
| `RECONNECTED` | `state` | Sent on reconnect with restored state. |
| `ERROR` | `code`, `message` | Error from the server. |

### Client → Server message types

| Type | Payload | Description |
|---|---|---|
| `QUESTION_DELIVERED_ACK` | `question_id` | Acknowledge question receipt. |
| `RESPONSE_SUBMIT` | `question_id`, `response_text`, `audio_data?` | Submit text or voice response. |
| `CODE_SUBMIT` | `question_id`, `language`, `source_code` | Submit code answer. |
| `INTERVIEW_COMPLETE_REQUEST` | — | Student requests early completion. |
| `PROCTORING_EVENT` | `subtype`, `metadata` | Tab switch / visibility / fullscreen / copy-paste. |
| `PING` | — | Keep-alive. |

---

## Reports — `/reports`

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/reports/{attempt_id}` | `student` | Get interview report (student sees own; trainer needs consent). |
| `GET` | `/reports/{attempt_id}/evaluations` | `student` | Dimension scores + rationale. |
| `GET` | `/reports/{attempt_id}/recommendations` | `student` | Personalised learning recommendations. |
| `POST` | `/reports/{report_id}/consent` | `student` | Grant a trainer access to view report. |
| `DELETE` | `/reports/{report_id}/consent/{consent_id}` | `student` | Revoke trainer consent. |

> Report generation is async — triggered automatically when attempt status transitions to `COMPLETED`. The report moves through `PENDING → GENERATING → READY`. Poll `GET /reports/{attempt_id}` and check `status`.

---

## Transcription Service — `http://localhost:8001`

The transcription service is an internal service called by the main server; clients do not contact it directly.

| Protocol | Path | Description |
|---|---|---|
| `GET` | `/` | Service info. |
| `GET` | `/health` | Liveness check. |
| `POST` | `/transcribe` | Upload audio file → returns transcript JSON. |
| `WS` | `/ws/transcribe` | Stream binary audio frames; send `END` / `RESET` / `PING` text commands. |

---

## Common error codes

| HTTP | Meaning |
|---|---|
| `400` | Validation error (Pydantic) or bad request |
| `401` | Missing or invalid token |
| `403` | Insufficient role or scope |
| `404` | Resource not found |
| `409` | Conflict (duplicate key, optimistic lock mismatch) |
| `422` | Unprocessable entity |
| `500` | Internal server error |

Error response body:

```json
{
  "detail": "Human-readable message"
}
```
