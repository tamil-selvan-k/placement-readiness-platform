Perform an exhaustive, multi-dimensional architectural and code review of this AI-powered application. Explore the repository systematically using your file reading and search tools—do not guess or assume behavior for files you have not read.

Analyze the codebase across the following 10 dimensions:

### 1. AI & LLM Pipeline Reliability
- **Prompt & Context Management:** Check for hardcoded prompts, lack of versioning, unbounded context window growth, missing token counting/truncation, and susceptibility to prompt injection (both direct and indirect via RAG/tool outputs).
- **Structured Outputs & Parsing:** Verify that LLM responses are validated against strict schemas (e.g., Pydantic, Zod, JSON Schema) with fallback/retry logic for malformed outputs or hallucinations.
- **Model & Provider Resilience:** Check for timeouts, fallback models, rate-limit handling (HTTP 429), and token-usage/cost tracking per request or user.

### 2. Security, Privacy & Secret Leaks
- **Secret Hygiene:** Scan for hardcoded API keys, tokens, credentials, or sensitive defaults across source files, tests, and config templates. Verify `.gitignore` coverage.
- **Injection & Execution Risks:** Audit SQL/NoSQL queries, shell executions, dynamic code evaluation (`eval`, `exec`), and SSRF risks (especially in AI tool-calling/web-browsing agents).
- **Data Exposure:** Check for PII leakage in application logs, error traces, LLM telemetry, and client-side API responses. Verify authentication and authorization boundaries (IDOR, broken access control) on every endpoint.

### 3. Concurrency, Threading & Async Execution
- **Event Loop & Thread Safety:** Identify blocking I/O calls inside async event loops (e.g., synchronous HTTP/DB calls in `async def` or JS `async` functions), race conditions on shared state, and missing locks/mutexes.
- **Resource & Task Lifecycle:** Check for fire-and-forget background tasks without exception handling, unbounded task spawning (`asyncio.gather` / `Promise.all` without semaphores), and memory leaks from unclosed streams or accumulating caches.

### 4. Connections, Reconnection & Network Resilience
- **Connection Pooling:** Verify proper reuse and lifecycle management of HTTP clients, database pools, Redis/cache clients, and vector DB connections (avoiding per-request client instantiation).
- **Streaming & Reconnection Strategy:** For SSE, WebSockets, or streaming LLM responses, audit disconnect detection, client abort propagation (canceling upstream LLM generation when a user disconnects), heartbeat/keep-alive mechanisms, and exponential backoff with jitter on reconnects.
- **Timeouts & Circuit Breaking:** Ensure every external network call has explicit connect and read timeouts, bounded retries, and circuit breakers where appropriate.

### 5. Idempotency & State Consistency
- **Retry Safety:** Evaluate state-mutating endpoints, background workers, webhooks, and AI tool calls for idempotency keys, deduplication, and safe retry semantics.
- **Data Integrity:** Check database transactions, optimistic/pessimistic locking, and partial-failure handling when an operation spans multiple systems (e.g., DB write + Vector DB upsert + LLM call).

### 6. API Design & Contract Integrity
- **REST/RPC/Streaming Standards:** Audit route naming, HTTP status codes, pagination, request payload validation, and consistent error response envelopes.
- **Versioning & Backward Compatibility:** Check for brittle response shapes, unvalidated external webhook payloads, and missing rate-limiting or payload-size limits.

### 7. End-to-End UI & Client Experience
- **State & Streaming UX:** Check how the frontend handles streaming tokens, partial states, optimistic updates, race conditions from rapid user inputs, and stale closures.
- **Error Boundaries & Resilience:** Verify graceful degradation on API timeouts, stream interruptions, empty states, and network drops.
- **Client Security & Performance:** Audit XSS vectors (especially when rendering LLM-generated Markdown/HTML), unnecessary re-renders, and exposed client-side environment variables.

### 8. Scalability & Performance Bottlenecks
- **Data & Query Efficiency:** Identify N+1 queries, missing database indexes, unpaginated list fetches, and heavy synchronous payloads.
- **Statelessness:** Check for local in-memory state (sessions, rate limiters, local file storage) that will break horizontal scaling across multiple instances.

### 9. Clean Code & Maintainability
- **Architecture & Modularity:** Flag god-files, tight coupling between business logic and LLM/framework SDKs, duplicated logic, and dead/commented-out code.
- **Type Safety & Error Handling:** Identify `any`/untyped boundaries, swallowed exceptions (`except: pass` / empty `catch`), and unclear error propagation.

### 10. Observability, Testing & Verification
- **Logging & Tracing:** Verify structured logging, correlation/request IDs across async boundaries, and latency/error instrumentation.
- **Test Coverage Gaps:** Highlight critical paths (especially auth, concurrency, error recovery, and AI tool execution) lacking unit or integration tests.

---

### Output Format
Organize your findings strictly in this structure:
1. **Executive Summary:** High-level architectural health, strengths, and top systemic risks.
2. **Findings by Severity (`CRITICAL` → `HIGH` → `MEDIUM` → `LOW`):**
   For each issue, provide:
   - **[Category]** Short descriptive title
   - **Location:** Exact `file_path:line_number`
   - **Impact:** Concrete failure mode in production
   - **Fix:** Actionable remediation with a brief code snippet where helpful
3. **Verification Checklist:** Specific shell commands (linters, typecheckers, security scanners, test suites) I should run in this repo to validate fixes.

Do not modify any files yet. Begin by mapping the repository structure and identifying the tech stack, entry points, and core AI/API flows.
