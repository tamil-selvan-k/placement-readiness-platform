# Security Controls Inventory

## 1. Authentication & Token Management

| Control | Scope | Location |
|---|---|---|
| JWT access tokens (HS256, 15-min TTL) with `type: access` claim prevent token reuse across token types | All API endpoints | `server/app/services/auth.py` |
| JWT refresh tokens (7-day TTL) include a UUID JTI; Redis `SET NX EX` atomically consumes JTI on use — replay attacks return 401 | `/auth/refresh` | `server/app/services/auth.py`, `server/app/routers/auth.py` |
| Token rotation on refresh: a new refresh token is issued and both cookies updated on every successful refresh call | Session lifecycle | `server/app/routers/auth.py` |
| `get_current_user` validates token signature, expiry, `type=access`, JTI revocation (`access:revoked:{jti}` in Redis), and that the subject UUID maps to a live DB user | All authenticated routes | `server/app/dependencies.py` |
| `get_optional_user` performs the same JTI revocation check as `get_current_user` — prevents revoked tokens from being accepted on optional-auth routes | Public routes with optional auth | `server/app/dependencies.py` |
| `logout-all` requires a currently valid, non-revoked token (via `require_active_user` → `get_current_user`) — expired or revoked tokens cannot trigger session invalidation | `/auth/logout-all` | `server/app/routers/auth.py` |
| WebSocket auth (`_authenticate_ws_token`) runs full JWT decode + UUID subject validation + JTI revocation check (`access:revoked:{jti}`) + token-generation-timestamp check (`user:token_gen:{sub}`) before the connection is accepted — mirrors `get_current_user` checks | WS `/interviews/{id}/ws` | `server/app/routers/ws.py` |
| bcrypt (passlib) password hashing with auto-upgrade of deprecated schemes | User registration & login | `server/app/services/auth.py` |
| Account-status check (`ACTIVE`) at login and on each token refresh blocks suspended accounts | Login, token refresh | `server/app/services/auth.py` |
| Transcription service uses pure-ASGI `ServiceAuthMiddleware` that covers WebSocket upgrade requests as well as HTTP | Transcription service (all routes) | `transcription-service/app/middleware.py` |

## 2. Authorization & Access Control

| Control | Scope | Location |
|---|---|---|
| `require_role()` dependency factory checks active (non-revoked) `user_role` rows against required role codes before allowing access | Per-route role enforcement | `server/app/dependencies.py` |
| `require_active_user()` dependency verifies `account_status == ACTIVE` before any action requiring an active account | Sensitive routes | `server/app/dependencies.py` |
| `require_scope()` dependency verifies an active `trainer_scope_grant` matches the requested institution/session/group; Super Admin bypasses the check | Trainer-scoped routes | `server/app/dependencies.py` |
| All file operations (presign, confirm, list, get, delete) enforce ownership by comparing `uploaded_by_user_id` to the current user | File asset endpoints | `server/app/routers/files.py` |
| Credit allocation verifies `StudentInstitutionMembership` is ACTIVE for the target institution before granting credits — prevents cross-tenant IDOR | Credit allocation | `server/app/services/credit.py` |
| Credit review (`PATCH`) and allocation (`POST`) endpoints enforce `require_role("ADMIN", "SUPER_ADMIN")` at the router level — implicit profile-existence checks are defense-in-depth, not the primary gate | Credit management endpoints | `server/app/routers/credits.py` |
| Report consent (`grant_consent`) verifies the target `TrainerProfile` has an active `TrainerScopeGrant` for the student's institution — prevents cross-institutional data sharing | Report consent | `server/app/routers/reports.py` |
| Credit debit is refused for `funding_source == INSTITUTION` attempts and before `first_question_delivered_at` is set | Credit wallet | `server/app/services/credit.py` |
| Wallet ownership verified: `wallet.student_profile_id` must match `attempt.student_profile_id` before any debit | Credit debit | `server/app/services/credit.py` |
| Every credit-request list and review is scoped to `institution_id` via a join through `student_institution_membership` | Credit request workflow | `server/app/services/credit.py` |
| Group-key generation validates the target group belongs to the caller's institution before issuing a key | Group key issuance | `server/app/services/keys.py` |
| `RequireAuth` route guard redirects unauthenticated users to `/login` before any protected page renders | Frontend SPA routing | `client/src/components/guards/RequireAuth.tsx` |
| `RequireRole` route guard redirects users to their role-specific dashboard when their role does not match the route | Frontend role-gating | `client/src/components/guards/RequireRole.tsx` |
| LLM agentic pipeline is post-interview only; all tool functions are read-only except `EvaluationResult` writes after the agent finishes | Agentic pipeline | `server/app/services/agent.py` (CLAUDE.md §Post-Interview) |

## 3. Transport & Cookie Security

| Control | Scope | Location |
|---|---|---|
| `access_token` and `refresh_token` set as `HttpOnly; SameSite=Strict` cookies preventing JavaScript access and CSRF via cross-origin requests | Auth cookies | `server/app/routers/auth.py` |
| `SECURE_COOKIES=True` env var adds the `Secure` flag so cookies are never sent over plain HTTP in production | Production cookie delivery | `server/app/config.py`, `server/app/routers/auth.py` |
| Axios client configured with `withCredentials: true` to send HTTP-only cookies on all API calls | Frontend API layer | `client/src/lib/api.ts` |
| CORS `allow_headers` restricted to `["Authorization", "Content-Type", "X-Request-Id"]` — not wildcard | CORS preflight | `server/app/main.py` (CLAUDE.md §Security) |
| CORS origins validated against `CORS_ORIGINS` list and optional `CORS_ORIGIN_REGEX` | CORS origin check | `server/app/config.py` |
| `refresh_token` is never returned in the JSON body — only in the HTTP-only cookie | Refresh token | `server/app/routers/auth.py` |
| Axios 401 interceptor transparently refreshes the access token (using the HTTP-only refresh cookie) and replays queued requests; logs out on second failure | Frontend session handling | `client/src/lib/api.ts` |

## 4. HTTP Security Headers

| Control | Scope | Location |
|---|---|---|
| `X-Content-Type-Options: nosniff` prevents MIME-type sniffing attacks | All HTTP responses | `server/app/middleware/__init__.py` |
| `X-Frame-Options: DENY` prevents clickjacking by blocking iframe embedding | All HTTP responses | `server/app/middleware/__init__.py` |
| `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` blocks resource loading and iframe embedding | All HTTP responses | `server/app/middleware/__init__.py` |
| `Referrer-Policy: strict-origin-when-cross-origin` limits referrer leakage on cross-origin navigations | All HTTP responses | `server/app/middleware/__init__.py` |
| `Cross-Origin-Opener-Policy: same-origin` isolates the browsing context to prevent cross-origin window attacks | All HTTP responses | `server/app/middleware/__init__.py` |
| `Cross-Origin-Resource-Policy: same-origin` restricts resource loading to same-origin requests | All HTTP responses | `server/app/middleware/__init__.py` |
| `Permissions-Policy: camera=(), microphone=(), geolocation=()` disables browser feature APIs | All HTTP responses | `server/app/middleware/__init__.py` |
| `SecurityHeadersMiddleware` uses `setdefault` so route-level overrides are preserved | Header injection | `server/app/middleware/__init__.py` |

## 5. Rate Limiting & Abuse Prevention

| Control | Scope | Location |
|---|---|---|
| Redis sliding-window rate limiter (sorted sets + pipeline transaction) enforces `RATE_LIMIT_DEFAULT_RPM` (default 100 req/min) per client IP | All HTTP endpoints | `server/app/middleware/rate_limit.py` |
| WebSocket interview path uses a lower `RATE_LIMIT_WS_RPM` (default 10/min) keyed to the authenticated user ID, not IP | WS `/interviews/{id}/ws` | `server/app/middleware/rate_limit.py` |
| `_client_ip()` trusts `X-Forwarded-For` only when the peer IP falls within `TRUSTED_PROXY_CIDRS` — empty default means XFF is never trusted, preventing bypass via spoofed headers | IP-based rate limiting | `server/app/middleware/rate_limit.py` |
| Rate limiting returns `429` with `Retry-After: 60` header; in-memory fallback limiter (20 RPM per IP) activates on Redis unavailability with `logger.error` alerting — never fails fully open | Rate limit enforcement | `server/app/middleware/rate_limit.py` |
| Rate limiting disabled in `ENVIRONMENT=test` with an explicit warning log — not silently skipped | Test environment | `server/app/middleware/rate_limit.py` |
| WS single-active-connection enforced via `_active_ws` dict + Redis lock (`ws:lock:{attempt_id}`) using atomic `SET GET` to prevent cross-instance races | WS session management | `server/app/routers/ws.py` |
| Cross-instance WS kick published to Redis pub/sub when a new connection supersedes an existing one | WS multi-instance | `server/app/routers/ws.py` |
| Transcription service limits WS audio buffer to `ws_max_audio_bytes` (default 50 MB) | WS audio streaming | `transcription-service/app/config.py` |
| WS idle timeout (`ws_idle_timeout_seconds`, default 300 s) closes inactive transcription sessions | Transcription WS | `transcription-service/app/routers/ws.py` |

## 6. Input Validation & File Upload Safety

| Control | Scope | Location |
|---|---|---|
| MIME type allowlist (`ALLOWED_MIME_TYPES`) enforced at both presign and server-side upload; unknown types raise 422 | File uploads | `server/app/services/files.py` |
| File size capped at `AV_MAX_FILE_BYTES` (settings) at presign, and 50 MB hard limit at server-side upload | File uploads | `server/app/services/files.py` |
| Presign-expiry check in `confirm_upload` rejects stale confirms so a presign window that has closed cannot silently promote a file to `UPLOADED` | File confirm | `server/app/services/files.py` |
| S3 `HEAD` object verification in `confirm_upload` ensures the object actually exists before transitioning status | File confirm (S3) | `server/app/services/files.py` |
| SHA-256 checksum computed on server-side upload and stored with the asset for integrity verification | Server-side file upload | `server/app/services/files.py` |
| `MagicBytesScanner` (AV) validates file content by magic bytes, not by declared MIME type, to catch content-spoofing | Uploaded files | `server/app/workers/scan_worker.py` |
| Download URLs only issued for files with `scan_status == CLEAN` — PENDING, FAILED, and QUARANTINED files all return an error; prevents serving unscanned content | File downloads | `server/app/services/files.py` |
| Outbox-event `asset_id` validated as a UUID before invoking the scan callback to guard against injection | Scan worker | `server/app/workers/scan_worker.py` |
| Audio format validated via `AudioValidator.validate_format` against `audio_accepted_formats` allowlist before transcription | Transcription inputs | `transcription-service/app/routers/http.py`, `ws.py` |
| Whisper model selection restricted to `allowed_model_ids` allowlist; requests for disallowed models return 400 | Transcription model selection | `transcription-service/app/routers/http.py`, `ws.py` |
| `initial_prompt` to Whisper disabled by default (`allow_initial_prompt=False`) to prevent prompt-injection attacks | Transcription HTTP & WS | `transcription-service/app/routers/http.py`, `ws.py` |
| Pydantic v2 request schema validation on all API endpoints rejects malformed or unexpected payloads | All API inputs | FastAPI + Pydantic (platform-wide) |

## 7. Cryptography & Secret Management

| Control | Scope | Location |
|---|---|---|
| `JWT_SECRET_KEY` validated at startup: a default development value raises `ValueError` when `SECURE_COOKIES=True` (production) | JWT signing | `server/app/config.py` |
| Group keys generated with `secrets.token_urlsafe(32)` (256-bit CSPRNG); only the SHA-256 hash is stored in the database | Group key storage | `server/app/services/keys.py` |
| LLM API key sent in `Authorization: Bearer` header — never embedded in a URL or query parameter | LLM calls | `server/app/services/llm.py` |
| `INTERNAL_API_SECRET` checked via `X-Internal-Token` header on all internal endpoints; empty value disables the check for local dev only | Internal API | `server/app/routers/internal.py` |
| `TRANSCRIPTION_SERVICE_AUTH_TOKEN` sent as `Authorization: Bearer` from server to transcription service | Service-to-service auth | `server/app/services/transcription_bridge.py` |
| `AV_INTERNAL_BASE_URL` validated to be a loopback address at startup, preventing SSRF via misconfiguration | AV callback URL | `server/app/config.py` |
| `SECURE_COOKIES` env var acts as a production mode gate — misconfigured defaults fail fast rather than silently degrading | Production hardening | `server/app/config.py` |

## 8. Data Integrity & Concurrency Controls

| Control | Scope | Location |
|---|---|---|
| Optimistic locking via `ledger_version` on `StudentCreditWallet` detects concurrent debit/grant races; returns 409 on version mismatch | Credit wallet | `server/app/services/credit.py` |
| Idempotency key scoped to `(idempotency_key, wallet_id)` prevents cross-wallet key collisions for credit transactions | Credit debit & grant | `server/app/services/credit.py` |
| `SELECT … FOR UPDATE` row-level lock on `TemporaryGroupKey` during redemption prevents overselling past `redemption_limit` | Group key redemption | `server/app/services/keys.py` |
| Wallet `SELECT … FOR UPDATE` in `_check_eligibility` closes the TOCTOU window between eligibility check and credit debit | Interview eligibility | `server/app/services/interviews.py` |
| Atomic Lua script (`_UPDATE_STATE_LUA`) merges interview state in Redis server-side, eliminating read-modify-write races | Interview state | `server/app/services/interview_state.py` |
| Outbox worker uses `WITH FOR UPDATE SKIP LOCKED` to claim batches exclusively, preventing duplicate event processing across replicas | Event publishing | `server/app/workers/outbox_worker.py`, `scan_worker.py` |
| Transactional outbox pattern ensures file-upload events survive worker crashes — the DB row is durable until `scan_processed_at` is set | File scan pipeline | `server/app/workers/scan_worker.py` |
| Outbox event `idempotency_key` unique index with `ON CONFLICT DO NOTHING` prevents duplicate scan events even when outbox publishing is retried or backfilled | Outbox event deduplication | `server/app/services/outbox.py` |
| `IntegrityError` race recovery in key redemption re-queries the winning `GroupMembership` and verifies email scope to prevent cross-user leakage | Group key redemption | `server/app/services/keys.py` |
| `consume_refresh_jti` uses Redis `SET NX EX` — a single atomic command — to atomically detect and block JTI replay | Refresh token | `server/app/services/auth.py` |
| File deletion is atomic: `SELECT … FOR UPDATE` locks the row, S3 object is deleted first, DB soft-delete is committed only after S3 confirms removal — if S3 fails the DB row remains intact and 500 is returned so the client can retry; `NoSuchKey` is treated as already-deleted (idempotent) | File deletion | `server/app/routers/files.py` |

## 9. Error Handling & Information Disclosure

| Control | Scope | Location |
|---|---|---|
| `ErrorHandlerMiddleware` (outermost) catches all unhandled exceptions and returns a uniform JSON envelope; stack traces are suppressed when `SECURE_COOKIES=True` | All requests | `server/app/middleware/error_handler.py` |
| Login returns the same `"Invalid email or password"` message regardless of whether the email exists, preventing user enumeration | `/auth/login` | `server/app/services/auth.py` |
| `request_id` is included in every error response to enable log correlation without exposing internals | All 5xx errors | `server/app/middleware/error_handler.py` |
| Domain exceptions (`AppException` subclasses) bubble up to FastAPI's registered handlers, ensuring consistent HTTP status codes | Application errors | `server/app/middleware/error_handler.py` |

## 10. Logging & Audit Trail

| Control | Scope | Location |
|---|---|---|
| `RequestLoggingMiddleware` logs method, path, status code, and duration for every non-health request with a correlated `request_id` | All HTTP requests | `server/app/middleware/request_logging.py` |
| `_redact_url()` strips `token=` and `access_token=` query parameters from logged URLs before writing to the log | Access logs | `server/app/middleware/request_logging.py` |
| `X-Request-Id` header sanitised with a regex to strip control characters before being stored or echoed, preventing log injection | Request ID propagation | `server/app/middleware/request_logging.py` |
| Every LLM call logged in the `llm_run` table including `messages_history`; every agentic tool call logged in `agent_tool_call` | LLM & agentic pipeline | CLAUDE.md §Post-Interview Agentic Architecture |
| AV scan quarantine events logged at WARNING level with reason; scan failures at ERROR level | File AV scanning | `server/app/routers/internal.py`, `server/app/workers/scan_worker.py` |
| Outbox worker logs published and failed event counts per batch | Event pipeline | `server/app/workers/outbox_worker.py` |

## 11. Service-to-Service Security

| Control | Scope | Location |
|---|---|---|
| Internal AV callback endpoint (`/internal/…`) protected by `X-Internal-Token` shared secret; rejected with 401 when secret is wrong | Internal API | `server/app/routers/internal.py` |
| `AV_INTERNAL_BASE_URL` validated at startup to be a loopback address (127.x.x.x / ::1) — misconfiguration raises `ValueError` | SSRF prevention | `server/app/config.py` |
| Transcription bridge sends `Authorization: Bearer {TRANSCRIPTION_SERVICE_AUTH_TOKEN}` to authenticate server→transcription calls | Server → transcription service | `server/app/services/transcription_bridge.py` |
| Transcription `ServiceAuthMiddleware` is a pure ASGI middleware (not `BaseHTTPMiddleware`) so WebSocket upgrade requests are also authenticated — not just HTTP | Transcription service | `transcription-service/app/middleware.py` |
| `/health` and `/health/ready` paths are exempt from service auth to allow load-balancer probes without credentials | Transcription health checks | `transcription-service/app/middleware.py` |
| Scan worker sends `X-Internal-Token: {INTERNAL_API_SECRET}` on every `POST /internal/files/{asset_id}/scan-result` callback — without this header the internal endpoint rejects the callback with 401 | Scan worker → internal API auth | `server/app/workers/scan_worker.py` |
| Outbox worker calls only `AV_INTERNAL_BASE_URL` (loopback-validated) and never writes `FileAsset` rows directly — all mutations go through the authenticated internal endpoint | Scan worker isolation | `server/app/workers/scan_worker.py` |

## 12. Frontend Security

| Control | Scope | Location |
|---|---|---|
| Authentication relies entirely on HTTP-only cookies — no access token is stored in JavaScript memory, `localStorage`, or `sessionStorage` | Token storage | `client/src/stores/authStore.ts`, `client/src/lib/api.ts` |
| `RequireAuth` guard blocks rendering of any protected route and redirects to `/login` while preserving the intended destination | SPA route protection | `client/src/components/guards/RequireAuth.tsx` |
| `RequireRole` guard redirects users whose role does not match the route to their own role dashboard, preventing privilege escalation via URL manipulation | Role-based routing | `client/src/components/guards/RequireRole.tsx` |
| Axios `withCredentials: true` sends HTTP-only cookies (including access and refresh tokens) automatically on all requests | API authentication | `client/src/lib/api.ts` |
| Axios 401 interceptor serialises concurrent token-refresh requests into a single queue — prevents multiple simultaneous refresh calls | Token refresh | `client/src/lib/api.ts` |
| `logout()` clears user and authentication state atomically from the Zustand store and relies on the server to invalidate HTTP-only cookie tokens | Session termination | `client/src/stores/authStore.ts` |
| `localStorage` contains only `pr-theme-dark` (`'true'`/`'false'` string — the user's dark-mode preference); no tokens, user data, session state, or any sensitive value is ever written there | Client-side storage | `client/src/stores/themeStore.ts` |
| Theme store uses manual `localStorage.getItem/setItem` with no Zustand `persist` middleware — eliminates the mount-time `forceStoreRerender` side-effect that could be triggered by external storage writes | Client-side storage | `client/src/stores/themeStore.ts` |
