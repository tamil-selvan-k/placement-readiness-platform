# Progress

> **Last updated:** 2026-12-21T12:45:00Z
> **Updated by:** claude
> **Platform version:** 0.15.5 | **SRS:** 1.3 | **Schema:** 1.3.1 | **Phase:** 15

---

## Services

### client — `0.15.5` — 4-phase review: UI/a11y fixes + token exposure remediation
**Tech:** React 19 + TypeScript + Vite + Tailwind v4 + React Router v6 + TanStack Query v5 + Zustand
**Last change:** Phase 2 (UI review): hooks-rules violation in InterviewWaitingRoom, modal unique aria-labelledby + dark mode, table stable keys + dark mode, dark mode across Card/Badge/EmptyState/ErrorState/BreadcrumbNav/TextArea/Input/RequireAuth, landing page no-op links. Phase 4 (security remediation): removed Bearer interceptor and accessToken from Zustand store — cookie-only auth. All 59 tests passing, 0 TS/ESLint errors.

**Pending:**
- Move transcription audio path through platform server (architecture compliance)

### server — `0.15.7` — 4-phase review: reliability + 10-vuln security remediation
**Tech:** Python FastAPI + SQLAlchemy 2.0 + Alembic + PyJWT + Redis + httpx + boto3
**Last change:** Interview memory architecture: structured memory (covered topics, strengths, weaknesses), episodic memory (full Q&A history), rolling summary in Redis, context assembler enriching LLM prompts with last 5 Q&A pairs + covered topics + remaining budget. Security/correctness fixes: READY-branch debit outside try/finally, stuck interview on follow-up exception, TOCTOU credit race (pg_advisory_xact_lock), LLM hard-budget override. First question hardcoded intro pool, clarification intent classifier (GENUINE/ANSWER_SEEKING/IRRELEVANT/INJECTION) + sanitiser. 347 tests passing.

**Pending:**
- GPU deployment config for transcription-service

### transcription-service — `0.3.0` — hardened
**Tech:** Python FastAPI + faster-whisper (CTranslate2)
**Last change:** 6 code-review fixes: WS auth bypass (pure ASGI middleware replaces BaseHTTPMiddleware), raw PCM support (validate_format accepts accepted_formats param), resample off-by-one (linspace upper bound len-1), lifecycle race in unload_all (atomic drain), middleware order LIFO fix in main.py, BatchedInferencePipeline caching per model instance; 11 new security/correctness tests. 90 tests passing.

**Pending:**
- GPU deployment config
- Production load testing under realistic interview concurrency

---

## Infrastructure

- **Trivy:** Configured — `trivy.yaml` + `.trivyignore` + `scripts/trivy-scan.sh`
- **Pre-commit hook:** Configured — lint/typecheck/tests per service on staged changes
- **Versioning:** `VERSION` + `version.json` tracking

## Docs

- **SRS:** `docs/SRS_v1.3.md` — Whisper replaces Deepgram
- **Schema:** `docs/schema_v1_3.dbml` — 61-table canonical schema
- **Plan:** `docs/Plan.md` — 15-phase implementation plan reviewed against full SRS
- **Architecture:** `docs/architecture/class-diagrams.md` — 10 Mermaid diagrams (all sections + sequence diagram)

---

## Activity Log

| Date | Action |
|---|---|
| 2026-12-10 | Repository initialized with client/, server/, transcription-service/ scaffolds |
| 2026-12-10 | Added docs/SRS_v1.3.md and docs/schema_v1_3.dbml |
| 2026-12-10 | Configured Trivy security scanning |
| 2026-12-10 | Added ruff, mypy, pytest to server and transcription-service |
| 2026-12-10 | Set up pre-commit hooks for lint/typecheck/test gates |
| 2026-12-10 | Added version tracking (VERSION, version.json) |
| 2026-12-10 | Started transcription-service rebuild with SOLID architecture |
| 2026-12-10 | Completed transcription-service: config, audio, lifecycle (SelfDisposingModel+BaseModelManager), whisper_manager, protocol, transcriber, HTTP+WS routers, DI wiring, 36 tests |
| 2026-12-10 | Converted progress.json → progress.md |
| 2026-12-11 | Added 3 missing Mermaid diagrams to docs/architecture/class-diagrams.md (sections 4, 7, sequence diagram) |
| 2026-12-11 | Created docs/Plan.md — 15-phase implementation plan, reviewed against full SRS, all 10 findings fixed |
| 2026-12-11 | Server P1 complete: project structure, 61 SQLAlchemy models, 65 enums, all indexes/FKs/composite refs, Alembic migrations, pydantic-settings config |
| 2026-12-11 | Server P2 complete: JWT auth (access + refresh tokens), bcrypt password hashing, register/login/refresh/logout endpoints, RBAC (get_current_user, require_role, require_scope), 29 tests |
| 2026-12-11 | Transcription-service hardened: audio protocol validation, incremental transcription (STREAM_END), service auth middleware, async inference, bounded concurrency + backpressure, e2e audio tests, model warm-up + readiness probes, 77 tests |
| 2026-12-12 | Server P3 verified: file assets, user/profile mgmt, institutions CRUD, student memberships, institution transfers with pre-approval guard (CREATED/READY/IN_PROGRESS/PAUSED blocks approval), trainer scope grants — all correct |
| 2026-12-12 | Server P4 implemented and verified: training sessions, student groups (unique name), temporary group keys (SHA-256 hash, atomic redemption, 3-group limit, institution check, dup check), session enrollment auto-creation, student account entitlements, session schedules, attendance upsert, CSV import with preview+execute, group membership deactivation guards (IN_PROGRESS/PAUSED blocks removal) |
| 2026-12-12 | Server P5 complete: credit wallet init on registration, idempotent debit with optimistic locking, refund on FAILED only, grant credits, credit request workflow, batch allocation (individual+group), credit policy, wallet/transaction/usage endpoints, 31 tests |
| 2026-12-12 | Moved pre-commit hook to scripts/pre-commit (tracked); added scripts/install-hooks.sh; updated CLAUDE.md setup instructions |
| 2026-12-12 | Code review (P1–P5): fixed 14 findings — services/credit.py: wallet idempotency guard, wallet ownership check in debit, idempotency SELECTs scoped to wallet_id, synchronize_session on all optimistic-lock UPDATEs, refund idempotency key, tenant-scoped credit request idempotency, allocate_credits mutual-exclusion guard, savepoints in batch loop, explicit select_from on count query; routers/credits.py: missing db.commit() in submit_credit_request, Super Admin institution_id param for review_request, random UUID → None for reviewed_by_trainer_id; scripts: ln -sf instead of cp in install-hooks.sh, npx instead of node_modules/.bin in pre-commit |
| 2026-12-12 | Added tests/test_sessions.py — 29 tests covering P3 (institutions, transfer guard) and P4.9 (key redemption paths, 3-group limit, schedule/attendance, deactivation guards). Total: 58 tests passing, ruff+mypy clean |
| 2026-12-12 | Server P5 implemented: credit wallet init on registration (5.1), CreditService with idempotent debit/optimistic locking/refund/grant (5.2), credit request workflow (5.3), batch allocation with partial failure tracking (5.4), credit policy CRUD (5.5), wallet/transactions/usage read endpoints (5.6), 31 new credit tests (5.7). Updated auth tests for wallet hook. Total: 89 tests passing, ruff+mypy clean |
| 2026-12-14 | Server P6 implemented: job roles & technologies CRUD (Super Admin-only POST) (6.1); competency frameworks + competency hierarchy (parent_competency_id) + competency_technology mappings (6.2); question management with versioning (question_key+version_number), classification (COMPETENCY/TECHNOLOGY), embedding generation stub logs "deferred to P9" via BackgroundTasks (6.3); question banks with item management (sort_order, mandatory, selection_weight), DRAFT→PUBLISHED→ARCHIVED workflow (6.4); evaluation rubrics with JSONB dimension validation (dimension_code, name, max_score, weight, evaluation_criteria required), publish/archive workflow, job-role and institution scoped (6.5); interview configurations with hierarchical resolution GLOBAL→INSTITUTION→SESSION (6.6); job descriptions with JD analysis stub → P9 (6.7); student job targets create/list-me (6.8); 45 new tests (6.9). Total: 134 tests passing, ruff+mypy clean. New files: schemas/interview_config.py, services/interview_config.py, routers/interview_config.py, tests/test_interview_config.py |
| 2026-12-14 | Server P7 implemented: interview assignments (create/list/get/patch with idempotency + group expansion) (7.1); interview attempt creation with eligibility check (assignment/membership/self-service credits), config resolution+snapshot, candidate context snapshot, plan generation (7.2); attempt state machine CREATED→READY→IN_PROGRESS→COMPLETED/PAUSED/FAILED/EXPIRED/CANCELLED with invalid-transition guard (7.3); interview plan generation with enabled sections + mandatory questions from published banks + AI_GENERATED slot counts (7.4); question management (deliver_next_question, record_response with idempotency, generate_follow_up with follow-up budget enforcement + P9 LLM stub) (7.5); InterviewStateManager Redis state (initialize/get_state/update_state/clear) (7.6); context checkpointing (checkpoint_context/restore_from_checkpoint) (7.7); interview events with idempotency (record_event/list_events) (7.8); credit debit enforced ONLY after first_question_delivered_at, never at CREATED/READY; get_redis dependency added to dependencies.py; context_checkpoint added to InterviewAttempt model; 49 new tests (7.9). Total: 183 tests passing, ruff+mypy clean. New files: schemas/interviews.py, services/interview_state.py, services/interviews.py, routers/interviews.py, tests/test_interviews.py |
Mon Dec 14 11:54:30 UTC 2026
Mon Dec 14 11:55:53 UTC 2026
Mon Dec 14 13:56:06 UTC 2026
Mon Dec 14 13:56:35 UTC 2026
| 2026-12-14 | Server P10 implemented: post-interview agentic pipeline — EvaluationAgent (tools: get_responses, get_coding_results, get_transcripts) writes EvaluationResult+EvaluationDimensionResult+EvaluationEvidence rows; ReportAgent (tools: get_evaluation_summary, search_learning_resources) writes InterviewReport+StudentRecommendation rows; AgentRunner multi-turn loop (max 12 turns, DB-tracked agent_tool_call rows); BaseLLMAdapter.complete_with_tools() with OpenAI-compatible + Gemini implementations; Alembic migration 0002 (parent_llm_run_id, agent_type, messages_history on llm_run; agent_tool_call table); pipeline triggered in _complete_interview via asyncio.create_task; 5 report endpoints (GET report/evaluations/recommendations, POST/DELETE consent); 18 new tests. 268 tests passing, ruff+mypy clean. |
| 2026-12-15 | Client P11 implemented: Tailwind v4 design system (12 base UI components: Button/Input/Select/TextArea/Card/Modal/Table/Badge/Toast/Spinner/EmptyState/ErrorState; 4 layout components: Sidebar/Header/PageContainer/BreadcrumbNav); Zustand authStore (access token in-memory only, never localStorage); Axios API client with 401 auto-refresh interceptor + concurrent-request queue; InterviewWsClient reconnecting WS (exponential backoff, 5 retries); React Query hooks (useAuth, useInterviews, useReports, useCredits); createBrowserRouter with 30+ routes + RequireAuth + RequireRole guards; 27 page components (LoginPage + RegisterPage functional, 25 placeholders); vitest test suite — 4 files, 15 tests passing; tsc + eslint + vitest all clean. |
| 2026-12-15 | transcription-service: 6 code-review fixes — WS auth bypass (pure ASGI middleware), raw PCM support (accepted_formats param), resample linspace off-by-one, lifecycle unload_all race, middleware LIFO order, BatchedInferencePipeline caching; 11 new security/correctness tests; 90 tests passing, ruff+mypy clean. |
| 2026-12-15 | Client P12 — Student Experience: StudentDashboard (profile completion, credits widget, job target, interview history, latest report summary, knowledge gap chips); StudentProfile (display_name edit, resume upload + extraction status accordion, group memberships + redeem key form, job target with optional JD); CreditsPage (balance display, paginated transaction history, credit request form, requests list); NewInterviewPage (2-step: select role, confirm credit cost); LiveInterviewPage/InterviewPage (WS messages QUESTION_DELIVER/TIMER_UPDATE/SECTION_TRANSITION/FOLLOW_UP/INTERVIEW_COMPLETE/ERROR/RECONNECTED, voice recording via MediaRecorder, proctoring events, section stepper, dual timers, completion screen); ReportPage (SVG gauge, score bars, dimension accordion, strengths/gaps, coding/speech metrics, consent toggle); RecommendationsPage (priority-sorted cards with accept/dismiss/complete actions + learning resource links); 5 new hooks; NewInterviewPage route added; 3 test files / 17 new tests; 32 total; tsc + eslint + vitest all clean. Sodak blue palette applied. |
| 2026-12-16 | Server code-review fixes (5 IMPORTANT + 1 NIT): start_interview CREATED→READY transition; token-type guard blocks refresh tokens as access; institution_id preserved on refresh via _resolve_institution_id; WS follow-up calls real LLM via generate_follow_up(); credit invalid-action → 400 ValidationError; WS close codes sent after accept(). 295 tests passing, ruff+mypy clean. |
| 2026-12-16 | Client P13 — Trainer Experience: TrainerDashboard, SessionsPage, SessionDetailPage (Groups/Enrollments/Schedules + CSV import), GroupDetailPage (Members/Keys), StudentsPage, InterviewsPage, CreditsPage, ReportsPage; useTrainer hook (15 hooks); 10 new tests; 42 total tests passing; tsc + eslint + vitest all clean. |
| 2026-12-16 | Client P14 — Super Admin Experience: AdminDashboard, InstitutionsPage, InstitutionDetailPage, TrainersPage, TrainerDetailPage, ConfigurationsPage, QuestionsPage, RubricsPage, TransfersPage, AnalyticsPage; useAdmin.ts hook (28 hooks); 10 admin tests; 52 total tests passing; tsc + eslint + vitest all clean. |
| 2026-12-16 | Client P13+P14 review — 8 bugs fixed: GroupKey interface/payload field names corrected to match server schema; handleImportExecute step-3 advance guarded; useAllUsers/useStudentsInScope server role-param bypass fixed with client-side filtering; StudentsPage broken cross-student attempt filter removed; missing-endpoint hooks set retry:false; REVOKED key status color added. 52 tests passing. |
| 2026-12-17 | Phase 15 hardening: AuditService, OutboxPublisher+worker, RequestLoggingMiddleware, RateLimitMiddleware (Redis sliding-window), ErrorHandlerMiddleware, DB pool tuning, Redis cache helper, migration 0006 indexes, 12 tenant isolation tests, 6 integration stubs, Playwright E2E (auth/student/trainer flows). PDF resume parser replaces LLM. xhigh code-review: WS protocol fixes (flatten payload, reconnect guard, proctoring key/case, timer fields, section field, audio frames removed), WS cross-instance Redis pub/sub kick, credit debit commit, JTI refresh token rotation, rubric prompt injection sanitization, search limit guard, question bank tenant scope, N+1 fix, JWT_SECRET_KEY prod guard. 313 server tests + 0 TS/ESLint errors. |
| 2026-12-17 | CI E2E pipeline: added `e2e` job to .github/workflows/ci.yml — postgres:16 + redis:7 services, Python 3.12, alembic migrate, seed_e2e_users.py (new script wraps seed.py + verifies 4 accounts via API login), Playwright Chromium install, Vite dev server, playwright test run, artifact upload on failure. E2E job `needs: [client, server]`. Fixed client job: added ESLint + unit tests. |
| 2026-12-18 | Security fix: redeem_group_key idempotency guard + IntegrityError recovery scoped to current_user.id via SessionEnrollment→StudentInstitutionMembership→StudentProfile join chain. Authenticated path: both guards now tenant-scoped. Unauthenticated/new-user path: guard skipped (DB unique constraint handles exactly-once). 345 tests passing. |
| 2026-12-18 | Adversarial audit fixes (4 bugs): (1) schemas/sessions.py idempotency_key max_length=160 — oversized string hit data-truncation IntegrityError not caught by narrow _IDEMPOTENCY_CONSTRAINT check → 500; (2) services/auth.py register_user commit=False kwarg — user creation is now atomic with group-membership creation in redeem_group_key, eliminating orphaned accounts when later validation fails; (3) StudentProfile.tsx UUID rotation on key change — prevents false 409 after network-dropped success when user switches to a different key; (4) useGroupMemberships.ts KeyRedeemResponse type + AxiosError detail extraction — was wrongly typed as GroupMembership, error messages now show server detail not generic axios string. 345 server tests, 0 TS/ESLint errors. |
| 2026-12-18 | Fix 5 client→server endpoint bugs found in live logs: (1) GET /credits/usage 422 — useAdmin now passes institution_id param, query disabled until institution selected; (2) GET /credits/policy 404 — retry:false added, UI shows empty state; (3) GET /users/me/memberships 404 — wrong URL, corrected to /groups/me (new endpoint); (4) GET /credits/requests 403 — removed trainer-only call from student CreditsPage; (5) memberships.map crash — added GET /groups/me backend endpoint (GroupMembership→StudentGroup→TrainingSession→Institution join) + MyGroupMembershipResponse schema. 345 server tests + 52 client tests passing. |
| 2026-12-18 | Three-phase security + reliability pipeline: Phase 1 (7 reliability fixes: atomic Lua state, atomic WS lock, SELECT FOR UPDATE on wallet/group-key, MIME allowlist, UUID sub validation, N+1 batch queries); Phase 2 (9 vulns documented); Phase 3 (8 security fixes: XFF spoofing via TRUSTED_PROXY_CIDRS, internal endpoint secret, JWT UUID validation, Whisper model allowlist, prompt injection guard, token param log redaction). File list pagination end-to-end: PaginatedAttachmentsResponse envelope + useFiles hook + FileList component with numbered/arrow pagination. Global cursor:pointer on all interactive elements. Test fixes: test_update_state_merges updated for Lua eval, 6 scan tests patched for INTERNAL_API_SECRET. docs/SECURITY_CONTROLS.md added. 345 tests passing, ruff+mypy+tsc all clean. |
| 2026-12-18 | fix(ci): test_student_cannot_access_admin_endpoint and test_cookie_auth_works_without_bearer_header failing with 500 — both tests mocked get_db but not get_redis; get_current_user now calls redis.exists() for JTI revocation (Phase 4), so without a Redis mock the tests crash before reaching the role check. Added get_redis mock (exists=0) to both tests. 347 passed, 8 skipped. |
| 2026-12-18 | 4-phase full-stack review pipeline: Phase 1 (backend reliability — WS DB session leak, unbounded WS payload, get_optional_user JTI revocation, Redis invalidate_pattern batching, mandatory question section assignment); Phase 2 (frontend/UI — hooks-rules violation fix, modal unique aria-labelledby, table stable keys, dark mode across 10 components, landing page no-op links); Phase 3 (red-team audit — 10 vulns identified); Phase 4 (security remediation — WS auth JTI+token-gen checks, cross-tenant credit IDOR, role guards on credits, cross-institution report consent, WS exception sanitization, in-memory rate-limit fallback, proctoring metadata cap, file download gated on scan_status==CLEAN, logout-all requires valid token, cookie-only auth — Bearer interceptor+accessToken removed). CI fix: added ENVIRONMENT=test+JWT_SECRET_KEY to server job, conftest.py setdefault+Redis pool cache_clear fixture. docs/SECURITY_CONTROLS.md updated with all fixes. 347 server + 59 client + 90 transcription tests passing. |
| 2026-12-21 | config: ENVIRONMENT default changed from "production" to "development" — JWT_SECRET_KEY and INTERNAL_API_SECRET validators now only enforce in production, unblocking local dev startup. 347 tests passing. |
| 2026-12-21 | fix: get_current_user JTI revocation check now catches Redis ConnectionError and fails open — matches existing get_optional_user behaviour; prevents 500 on GET /users/me when Redis is unavailable. 347 tests passing. |
