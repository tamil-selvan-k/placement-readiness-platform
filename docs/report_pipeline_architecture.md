# Post-Interview Report Generation — Architecture

The post-interview report pipeline is an asynchronous, multi-agent system that generates a personalised feedback report after every completed interview. The pipeline runs in a separate ARQ worker process backed by Redis, so it never blocks the WebSocket session or the web server. All intermediate outputs are persisted to a `report_payload` JSONB column, making every phase idempotent and resumable at phase granularity on retry.

The four agents run in two stages: Phase A (three agents in parallel) performs domain-specific analysis and writes scored `EvaluationResult` rows; a lightweight synthesis step combines those outputs; then Phase C's single agent writes the human-readable mentor feedback and learning roadmap that the student actually reads.

---

```mermaid
flowchart TD
    %% ── Styles ──────────────────────────────────────────────────────────────
    classDef trigger   fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    classDef queue     fill:#2d1b4e,stroke:#8b5cf6,color:#e2e8f0
    classDef worker    fill:#1a3a2a,stroke:#22c55e,color:#e2e8f0
    classDef agentA    fill:#1e3a5f,stroke:#60a5fa,color:#e2e8f0
    classDef agentC    fill:#3b1f1f,stroke:#f87171,color:#e2e8f0
    classDef formula   fill:#3d2e00,stroke:#fbbf24,color:#e2e8f0
    classDef db        fill:#1f2937,stroke:#6b7280,color:#9ca3af
    classDef client    fill:#1a2a1a,stroke:#4ade80,color:#e2e8f0
    classDef recovery  fill:#2a1a2a,stroke:#c084fc,color:#e2e8f0
    classDef status    fill:#111827,stroke:#374151,color:#9ca3af

    %% ── Interview completion (trigger) ──────────────────────────────────────
    WS["ws.py · _complete_interview()"]:::trigger
    STUB["INSERT interview_report stub\nstatus = PENDING\n(before WS message — never 404)"]:::db
    WS_MSG["INTERVIEW_COMPLETE →\nWebSocket to client"]:::trigger
    ENQ["ARQ enqueue\nrun_post_interview_pipeline\njob_id = pipeline:{attempt_id}"]:::queue

    WS --> STUB --> WS_MSG --> ENQ

    %% ── Redis down path ─────────────────────────────────────────────────────
    REDIS_DOWN["Redis unavailable?\nLog error — fail open\n(INTERVIEW_COMPLETE still sent)"]:::status
    ENQ -->|"Redis down"| REDIS_DOWN

    %% ── Recovery worker ─────────────────────────────────────────────────────
    RW["report_pipeline_worker\n(in-process, FastAPI lifespan)\npolls DB every 15 min"]:::recovery
    RW_FIND["Find: COMPLETED attempts\n• no report row  OR\n• stuck PENDING/GENERATING > 10 min"]:::recovery
    RW_ENQ["Re-enqueue via ARQ\n(ARQ deduplicates — no double-run)"]:::queue

    REDIS_DOWN --> RW
    RW --> RW_FIND --> RW_ENQ

    %% ── ARQ worker (separate process) ───────────────────────────────────────
    REDIS[("Redis\nARQ job queue")]:::queue
    ENQ --> REDIS
    RW_ENQ --> REDIS

    ARQ["ARQ Worker\narq app.workers.arq_worker.WorkerSettings\n(separate process)"]:::worker
    REDIS -->|"dequeue job"| ARQ

    DUP["SELECT FOR UPDATE\nSkip if GENERATING / READY\n/ FAILED / ARCHIVED"]:::status
    SET_GEN["report_status → GENERATING"]:::db
    ARQ --> DUP -->|"status = PENDING"| SET_GEN

    %% ── Phase A: parallel agents ─────────────────────────────────────────────
    GATHER["asyncio.gather — Phase A\neach agent has its OWN DB session"]:::worker

    SET_GEN --> GATHER

    subgraph PhaseA ["⚡ Phase A — Parallel Analysis"]
        direction TB

        subgraph TA ["TechnicalAnalysisAgent  (max 8 turns)"]
            TA_TOOLS["Tools\n• get_technical_responses\n• get_coding_results\n• get_question_bank_items"]:::agentA
            TA_READS["Reads\nInterviewQuestion · CandidateResponse\nCodingSubmission · CodingExecutionResult"]:::db
            TA_WRITES["Writes\nEvaluationResult (TECHNICAL)\nEvaluationDimensionResult rows\nreport_payload[technical_analysis]"]:::db
            TA_TOOLS --> TA_READS --> TA_WRITES
        end

        subgraph EA ["ExperienceAnalysisAgent  (max 6 turns)"]
            EA_TOOLS["Tools\n• get_behavioural_responses\n• get_resume_data"]:::agentA
            EA_READS["Reads\nInterviewQuestion · CandidateResponse\nStudentProfile · ResumeAnalysis"]:::db
            EA_WRITES["Writes\nEvaluationResult (BEHAVIOURAL)\nEvaluationDimensionResult rows\nreport_payload[experience_analysis]"]:::db
            EA_TOOLS --> EA_READS --> EA_WRITES
        end

        subgraph CA ["CommunicationAnalysisAgent  (max 5 turns)"]
            CA_TOOLS["Tools\n• get_transcripts"]:::agentA
            CA_READS["Reads\nTranscriptionJob · CandidateResponse\nInterviewQuestion"]:::db
            CA_WRITES["Writes\nEvaluationResult (COMMUNICATION)\nEvaluationDimensionResult rows\nreport_payload[communication_analysis]"]:::db
            CA_TOOLS --> CA_READS --> CA_WRITES
        end
    end

    GATHER --> TA_TOOLS
    GATHER --> EA_TOOLS
    GATHER --> CA_TOOLS

    PA_DONE["Phase A complete\n(partial results OK — synthesis\nhandles missing data gracefully)"]:::worker
    TA_WRITES --> PA_DONE
    EA_WRITES --> PA_DONE
    CA_WRITES --> PA_DONE

    %% ── Idempotency note ─────────────────────────────────────────────────────
    IDEM["Idempotency check (all phases)\nIf report_payload key already exists\n→ skip phase, resume from next"]:::status
    PA_DONE --> IDEM

    %% ── Phase B: synthesis ───────────────────────────────────────────────────
    subgraph PhaseB ["🔗 Phase B — Synthesis  (single LLM call, no tool loop)"]
        SYN_READ["Reads\nreport_payload[technical_analysis]\nreport_payload[experience_analysis]\nreport_payload[communication_analysis]"]:::db
        FORMULA["Python formula — never delegated to LLM\nOverall = Technical × 0.98 + Communication × 0.02"]:::formula
        SYN_WRITE["Writes\nreport_payload[candidate_profile]\n{ overall_weighted_score, primary_strengths,\n  primary_gaps, overall_assessment }"]:::db
        SYN_READ --> FORMULA --> SYN_WRITE
    end

    IDEM --> SYN_READ

    %% ── Phase C: roadmap + feedback ──────────────────────────────────────────
    subgraph PhaseC ["🎯 Phase C — RoadmapAndFeedbackAgent  (max 12 turns)"]
        RF_TOOLS["Tools\n• get_candidate_responses  (exact Q&A for quoting)\n• search_learning_resources  (DB-first)\n• fetch_web_resources  (fallback if < 2 DB hits)\n• store_fetched_resource  (cache → learning_resource, WEB_FETCHED)"]:::agentC
        RF_READS["Reads\nreport_payload[candidate_profile]\nInterviewQuestion · CandidateResponse\nLearningResource"]:::db
        RF_CONTRACT["Mentor feedback contract\nEvery item: 'When you answered [Q],\nyou said \"[exact quote]\" — this revealed [gap].\nHere is how to think about it differently: [fix]'"]:::agentC
        RF_WRITES["Writes\nreport_payload[mentor_feedback]\nreport_payload[roadmap]\nreport_payload[strengths]\nreport_payload[areas_for_improvement]\nreport_payload[executive_summary]\nStudentRecommendation rows"]:::db
        RF_TOOLS --> RF_READS --> RF_CONTRACT --> RF_WRITES
    end

    SYN_WRITE --> RF_TOOLS

    %% ── Pipeline outcome ─────────────────────────────────────────────────────
    READY["report_status → READY\n(snapshot_status → FINAL)"]:::worker
    RF_WRITES --> READY

    PIPELINE_EXC["Exception during pipeline\n(any phase A / B / C)"]:::status
    RETRY["ARQ retry (up to 3 total)\nreport reset to PENDING\nbefore each retry so\nduplicate guard lets it through"]:::status
    FAIL["report_status → FAILED\n(after 3rd retry)"]:::status

    PA_DONE -->|"exception"| PIPELINE_EXC
    SYN_WRITE -->|"exception"| PIPELINE_EXC
    RF_WRITES -->|"exception"| PIPELINE_EXC
    PIPELINE_EXC --> RETRY
    RETRY -->|"try 3 exhausted"| FAIL

    %% ── Observability ────────────────────────────────────────────────────────
    OBS["Observability (every agent)\n• LLMRun row: agent_type, operation_type,\n  messages_history JSONB, status, error_message\n• AgentToolCall row per tool use:\n  turn_number, tool_name, input_json,\n  output_json, latency_ms, status"]:::db

    PA_DONE -.->|"tracked"| OBS
    SYN_WRITE -.->|"tracked"| OBS
    RF_WRITES -.->|"tracked"| OBS

    %% ── Client polling ───────────────────────────────────────────────────────
    CLIENT["Client\nReceives INTERVIEW_COMPLETE"]:::client
    POLL["GET /reports/{attempt_id}\npoll until status = READY or FAILED\n(stub exists → never 404)"]:::client
    SHOW["Show report\nor error state"]:::client

    WS_MSG --> CLIENT --> POLL
    READY --> SHOW
    FAIL --> SHOW
```

---

## Legend

| Colour | Meaning |
|--------|---------|
| Dark blue | Trigger / WebSocket layer (`ws.py`) |
| Purple | Redis / ARQ queue |
| Green | ARQ worker process |
| Light blue | Phase A agents (parallel) |
| Red | Phase C agent |
| Amber | Hardcoded Python scoring formula (never LLM) |
| Grey | Database reads/writes |
| Dark green | Client |
| Muted purple | Recovery worker |
| Dark grey | Status transitions / idempotency |

## Key design decisions

**Stub before message.** The `InterviewReport` row is created synchronously *before* `INTERVIEW_COMPLETE` is sent over the WebSocket. The client can navigate to `/reports/{attempt_id}` immediately with no risk of a 404.

**Fail-open enqueue.** If Redis is down when the interview completes, the error is logged but `INTERVIEW_COMPLETE` is still delivered. The recovery worker re-enqueues within 15 minutes.

**Phase-granular idempotency.** Each agent checks for its own key in `report_payload` before running. A pipeline that crashes mid-way resumes from the failed phase on retry, not from scratch.

**Session isolation in Phase A.** Each parallel agent opens its own SQLAlchemy `AsyncSession`. Sharing a session across `asyncio.gather` is not safe with SQLAlchemy's async driver.

**Formula in Python.** `Overall = Technical × 0.98 + Communication × 0.02` is computed in Python code. The LLM never sees the weights and cannot influence the final score.

**ARQ retry with PENDING reset.** On a non-final retry, the report is reset to `PENDING` before re-raising the exception. Without this, the duplicate guard would see `GENERATING` on the next try and silently skip the job, leaving the report stuck forever.
