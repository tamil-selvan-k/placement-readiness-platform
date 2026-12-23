# AI Placement Readiness & Interview Platform

## Software Requirements Specification (SRS)

**Version:** 1.3\
**Status:** Updated Draft\
**Product type:** Multi-tenant AI-powered placement-readiness and interview platform

---

# 1. Introduction

## 1.1 Purpose

Evaluates and improves students' placement readiness through structured AI-powered interviews. Trainers manage assigned sessions and students; Super Admin manages institutions and institution-wide operations.

Students create and attend interviews using credits. Trainers create and assign interviews to students or groups. Institution-assigned interviews are institution-funded and do not consume student credits.

Evaluates: technical fundamentals, practical knowledge, problem-solving, coding, projects, internships, work experience, system design, behavioural competencies, communication.

Generates evidence-backed reports, scores, knowledge-gap analysis, and personalised learning recommendations.

## 1.2 Product objectives

1. Conduct structured AI-powered interviews.
2. Maintain consistent technical question coverage.
3. Evaluate understanding rather than memorisation.
4. Support bounded AI-generated questions and follow-ups.
5. Integrate an external coding assessment platform.
6. Evaluate technical and communication capabilities separately.
7. Generate actionable performance reports.
8. Support trainers working across multiple institutions.
9. Support multiple trainers conducting different classes concurrently.
10. Track student progress across multiple interviews.
11. Provide institution-level management and reporting to Super Admin.
12. Improve placement readiness through personalised recommendations.

---

# 2. User roles and access control

Three primary roles: Super Admin, Admin / Trainer, Student.

## 2.1 Super Admin

Complete platform-level and institution-level access.

Responsibilities: create/update/suspend trainers; create/manage institutions; associate trainers with institutions; manage institution memberships and student transfers; manage all students, groups, sessions; view institution-wide information and reports; view platform-wide and institution-level analytics; configure global interview settings; manage technical question banks; manage role-specific competency frameworks; configure evaluation rubrics and scoring weights; monitor platform usage and credit allocation; review and approve institution-transfer requests and supporting evidence; view and export all reports; manage platform-wide configurations.

**Institution-level management and reporting are Super Admin-only.** Trainers must not access institution-wide dashboards, reports, or administration functions.

## 2.2 Admin / Trainer

A trainer may work with multiple institutions and conduct multiple sessions for different groups.

Responsibilities: create interview/training sessions for authorised institutions; create and manage named groups; generate temporary group-specific keys supporting first-time registration and existing-student group joining; configure key validity and group access periods; extend or reduce authorised students' access periods; associate sessions with an institution; manage enrolled students; assign interviews individually or to groups; configure permitted interview settings; schedule and conduct classes or interviews; run multiple concurrent sessions; view individual and group-level reports for authorised sessions; approve or reject additional credit requests; allocate credits individually or to groups; bulk-import students via CSV; monitor attendance, interview completion, and student progress within scope.

Trainers must not: view institution-wide reports; manage institution-wide settings; access groups or students outside authorised sessions; approve institution transfers; view another trainer's private session data unless explicitly granted.

## 2.3 Student

Responsibilities: register using a valid trainer-generated key (automatically assigns to key's group); use a valid group key to join an additional group while signed in without creating a duplicate account; view group memberships and access-expiry dates; belong to only one institution at a time; attend trainer-assigned interviews; independently create and attend interviews using credits; upload and manage resumes; select or confirm a target job role; optionally provide a target job description; view available credits; request additional credits; request an institution change with supporting evidence; view interview history and reports; track progress; access personalised improvement recommendations; download reports.

## 2.4 Permission matrix

  -----------------------------------------------------------------------
  Capability         Super Admin     Trainer              Student
  ------------------ --------------- -------------------- ---------------
  Manage trainers    All             No                   No

  Manage             All             No                   No
  institutions

  Institution-wide   All             No                   No
  reports

  Associate trainers Yes             No                   No
  with institutions

  Create sessions    Yes             Yes, authorised      Yes,
                                     institutions         self-service

  Generate group     Yes             Yes, authorised      No
  keys                               groups

  Set signup access  Yes             Yes, within          No
  duration                           policy/scope

  Modify access      Yes             Authorised students/ No
  periods                            groups only

  Manage students    All             Assigned sessions    Own profile
                                     only

  Manage groups      All             Assigned groups      No

  Assign interviews  Yes             Yes                  No

  Create independent If enabled      Yes                  Yes
  interviews

  Attend interviews  If enabled      If enabled           Yes

  Request credits    No              No                   Yes

  Approve credits    Yes             Yes, within          No
                                     authority

  Approve            Yes             No                   No
  institution
  transfer

  View reports       All             Assigned scope       Own

  Export reports     All             Assigned scope       Own

  Global settings    Yes             No                   No
  -----------------------------------------------------------------------

All access determined by role, institution membership, session association, and explicit permissions.

---

# 3. Institution, trainer and session management

## 3.1 Core business rules

- Trainers are not permanently restricted to one institution.
- A trainer can work with multiple institutions; an institution can have multiple trainers.
- A trainer can manage multiple sessions and groups.
- A student can belong to only one institution at a time.
- A student can participate in multiple sessions within their institution.
- Students are mapped through institution membership and session enrolment, not permanently owned by a trainer.
- Institution-wide management and reporting are reserved for Super Admin.
- Trainers access only their authorised sessions, groups, and students.

## 3.2 Institution structure

An institution can have multiple trainers, student groups, interview/training sessions, and student memberships. Institution-level analytics accessible only to Super Admin.

## 3.3 Concurrent sessions and classes

Multiple trainers conducting different classes or interview sessions at the same time within one institution must be supported.

Example:

  ---------------------------------------------------------------------
  Institution   Session       Trainer       Group         Schedule
  ------------- ------------- ------------- ------------- -------------
  ABC           Full Stack    Trainer A     Group A       7 Nov, 10:00
  Engineering   Preparation
  College

  ABC           Java          Trainer B     Group B       7 Nov, 10:00
  Engineering   Preparation
  College

  ABC           Aptitude      Trainer C     Group C       7 Nov, 10:00
  Engineering   Preparation
  College
  ---------------------------------------------------------------------

Requirements: multiple sessions may run concurrently; each session has its own trainer, group, schedule, and configuration; temporary group keys are managed separately and explicitly associated with their group; students must be in the correct session; one trainer's session state must not interfere with another's; attendance, interviews, reports, and credits tracked independently; prevent accidental assignment to conflicting sessions; trainers see only their authorised sessions; Super Admin views institution-wide schedule and reports. The architecture must not assume one active class per institution.

## 3.4 Named groups, temporary group keys and access periods

### Group creation and identity

- Trainers create groups within authorised training sessions.
- Every group must have a trainer-provided name, required and displayed consistently in dashboards, attendance, reports, exports, and student views.
- Group names must be unique within the session; the same name may reuse in different sessions or institutions.
- Each group is linked to its session, institution, and responsible trainer(s).
- A group represents the student cohort for that training session; it must not be treated as an interview or separate user account.
- Group identity and membership history must be retained after the group or session becomes inactive.

### Temporary group-key purpose

A trainer-generated key is associated with one specific group and supports both first-time student registration and adding an already-registered student to that group. It is not a general-purpose account credential and does not create a new account for an existing student.

### Key creation and validity

1. An authorised trainer creates a named group within an authorised session.
2. The trainer generates a temporary key specifically for that group.
3. The key is associated with the group, session, institution, and issuing trainer.
4. The key has a configurable validity period (default may be one day; Super Admin policy may permit another duration).
5. Admin/Trainer can configure or adjust key validity within their scope; Super Admin can override globally.
6. The key may have a configurable redemption limit and can be revoked before expiry.
7. The key becomes invalid after expiry or revocation. Expiry prevents future registrations/group joins only.
8. Key expiry must not remove existing group memberships, terminate group access, or shorten any student's platform access entitlement.

### Student registration and automatic group assignment

- **First-time student:** enters temporary group key during registration; after validation and account creation, system automatically creates group membership.
- **Existing student:** signs in and redeems temporary key; after validation, added to group without creating a duplicate account.
- System must verify institution eligibility and trainer authority before creating membership.
- A student may belong to no more than **three groups at the same time**. Enforced transactionally on the server, not only in the UI.
- If the student is at the maximum, the new membership must be rejected with a clear explanation; the system must not silently remove another membership.
- Duplicate membership in the same group must be prevented.
- A student may belong to groups across multiple sessions where institution and access rules permit, while still respecting the three-group maximum.
- The one-institution-at-a-time rule remains in force; a group key cannot bypass institution-transfer approval.
- Group membership must record: student, group, key redemption (where applicable), join timestamp, membership status, and relevant access-period reference.

### Group access period and student access management

- Each group has its own configurable access period, independent of the temporary key's validity.
- The access period is configured by an authorised Admin/Trainer or Super Admin with an explicit start and end date/time or configured duration.
- Access periods may differ between groups, including groups under the same trainer or institution.
- Students who join a group receive access to that group's permitted activities for the applicable access period, subject to their account-level entitlement and role permissions.
- The temporary key's expiry has no effect on the group access period.
- Admin/Trainer may extend or reduce access for students and groups within their scope; Super Admin may manage or override all.
- Group-wide changes must not erase the audit history of individual overrides.
- When a group access period expires, access to that group's restricted activities ends; the student's account and historical data remain per their separate account-level entitlement and retention policy.
- Where the business uses the group access period as the student's overall platform access end date, it must be recorded as an explicit account-entitlement change — not inferred from key expiry.
- Changes take effect per the configured effective time and must be auditable.
- Record: original configured period, current effective period, actor, timestamp, reason, and whether group-wide or student-specific.
- Expired access must never delete accounts, group membership history, interviews, reports, credits, or audit history.

### Separate concepts that must not be conflated

1. **Temporary group key validity:** how long the key can be used to register or join the associated group.
2. **Group access period:** how long members can access that group's permitted activities.
3. **Student account/platform entitlement:** how long the student's account can access platform features.
4. **Group membership:** the durable, auditable relationship between a student and a group, with active/inactive status and join/leave history.

Expiry or modification of one must not silently modify the others. Any intentional cascading effect must be explicit, authorised, and audited.

### Group membership management

- Trainers or Super Admin can view and manage group members within their authority.
- Trainers can remove or deactivate a student from a group within their scope; historical membership records must be retained.
- A student may leave a group only if configured business rules permit; leaving does not delete assessment history.
- Prevent duplicate active memberships; enforce the maximum of three concurrent group memberships.
- Session schedules, attendance, assignments, interview records, and group reports must reference the correct group and session.
- Group reports must use the group membership applicable at the time of the activity.

## 3.5 Institution-level data isolation

Mandatory:
- Students of one institution must not access another institution's restricted records.
- Trainers access only their authorised institutional sessions and students.
- Cross-institution trainer access must be explicitly authorised.
- Institution-specific reports must not expose another institution's student information.
- API queries must enforce tenant boundaries.
- Reports and exports must preserve access restrictions.
- Institution-wide reports and management available only to Super Admin.

## 3.6 Student institution changes

A student can belong to only one institution at a time.

Process:
1. Student submits institution-change request with reason and supporting evidence.
2. Super Admin reviews.
3. Super Admin approves or rejects.
4. If approved, institution membership is transferred.
5. Transfer is recorded in audit log.

Trainers cannot approve institution transfers. Historical interview records remain available per retention and access policies. A transfer must not expose the previous institution's restricted data to the new institution.

---

# 4. Student onboarding and profile management

## 4.1 Registration

Students can: register and log in; complete profile information; register with a valid temporary key (automatically joins that group); redeem a valid key while signed in to join another group without a duplicate account; view each group's name, membership status and access period plus account-level entitlement; view institution association; request an institution change through the formal approval process.

## 4.2 Resume management

If a resume exists: reuse it, extract relevant information, allow update.

If no resume exists: request upload. If student has no resume, ask for target job role directly.

## 4.3 Resume intelligence

Extract: programming languages, frameworks and libraries, databases, technical skills, projects, internship experience, work experience, education, achievements, technologies used, measurable accomplishments, technical and architectural claims.

Resume information personalises interview questions and helps verify the candidate's actual understanding.

---

# 5. Interview credits and usage management

## 5.1 Default student credits

Each student receives **5 self-service interview credits by default**. The initial credit allowance is configurable by Super Admin. Students can independently create and attend interviews while they have sufficient credits.

## 5.2 Credit deduction

One credit is deducted when the first interview question is successfully delivered.

Must not consume a credit: opening the interview page, loading the editor, entering the waiting room, previewing interview settings, failing before the first question is delivered.

Credit deduction must be idempotent to prevent duplicate charges.

## 5.3 Trainer-assigned interviews are institution-funded

- Assigned interviews do not consume the student's self-service credits.
- The platform must distinguish self-service from assigned interviews.
- Funding source must be stored with each interview.
- Assigned interview usage tracked for institutional reporting.
- A student must not be charged a self-service credit for an institution-funded assignment.

## 5.4 Platform failure handling

Credits restored when an interview cannot proceed due to a confirmed platform-side failure.

Examples: internal server failure, interview orchestration failure, platform-side AI integration failure, platform-side transcription failure preventing continuation.

Must distinguish platform failures from: student voluntarily leaving, student-side network disconnection, candidate abandoning the interview, normal interview completion.

Credit restoration must be recorded in an auditable transaction ledger.

## 5.5 Additional credit requests

Workflow:
1. Student views remaining credits.
2. Student submits a credit request.
3. Trainer receives the request.
4. Trainer approves or rejects within their authority.
5. Approved credits added to student's balance.
6. Student receives updated balance.

Trainers can: grant credits individually; grant credits to a group; view credit usage; view pending requests; review credit allocation history.

Super Admin retains complete credit management access.

## 5.6 Credit records

Maintain: initial credit allocation, used credits, available credits, additional credits, credit requests, approval/rejection history, restored credits, credit transaction timestamps, allocating trainer, interview funding source. Every credit change must be auditable.

---

# 6. Interview creation, assignment and configuration

## 6.1 Interview creation

**Student-created:** self-service, consume one credit when first question delivered, use student's selected job role and resume information, follow platform-defined configurations.

**Trainer-created:** can be assigned to individual students or groups, institution-funded when assigned as institutional assessments, can be scheduled, can use institution/session-specific configurations, must be associated with the trainer and relevant session.

## 6.2 Interview configuration

  Configuration             Default                     Customisable
  ------------------------- --------------------------- --------------
  Duration                  30 minutes                  Yes
  Target job role           Selected role               Yes
  Difficulty                Medium                      Yes
  Interview type            Technical + Communication   Yes
  Core-concept assessment   Enabled                     Yes
  Coding assessment         Enabled where applicable    Yes
  Follow-up limits          Platform-defined            Yes
  Question distribution     Role-specific template      Yes
  Assignment                Individual / Group          Yes
  Scheduling                Trainer-controlled          Yes

Interview configurations must be stored with each attempt so historical reports preserve the original settings.

---

# 7. Job description analysis and role calibration

## 7.1 Job description analysis

Optionally accepts a target job description. Analyse: required technical skills, preferred technologies, experience requirements, role responsibilities, required competencies, expected seniority, important domain knowledge.

## 7.2 Role calibration

Generate a role-specific competency plan using: selected job role, job description, resume information, candidate experience, configured difficulty, relevant question-bank coverage.

Example (Full Stack Developer): JavaScript, React, Node.js, backend architecture, databases, API design, coding and problem-solving, project understanding.

Role calibration determines the interview plan without allowing the AI to change the assigned role during the interview.

---

# 8. AI interview pipeline

Two question-generation mechanisms:

**A. Predefined:** technical fundamentals, core concepts, role-specific questions, coding assessment selection, configured system-design questions.

**B. AI-generated:** self-introduction follow-ups, project discussions, internship discussions, work experience discussions, behavioural questions, contextual follow-ups.

## 8.1 Self-introduction

Start with a predefined opening question. Allow AI-generated follow-ups. Explore relevant education and experience. Identify technical claims for later evaluation. Enforce a strict follow-up limit.

## 8.2 Project discussion

Analyse resume projects, generate questions based on project details, explore architecture and implementation, examine technology choices, evaluate individual contributions, discuss technical challenges, verify performance claims. Allow contextual follow-ups with a strict limit.

## 8.3 Internship and experience discussion

If experience exists: explore responsibilities, evaluate technologies used, verify individual contributions, discuss challenges and solutions, evaluate practical experience, assess ownership and decision-making, allow limited AI-generated follow-ups.

If experience is unavailable, skip without penalising the student.

## 8.4 Technical fundamentals and core concepts

Use predefined, role-specific question banks. Evaluate actual understanding, not memorised definitions.

Question styles:
1. Explain: Describe a concept in your own words.
2. Compare: Differentiate related concepts.
3. Apply: Explain where and why a concept is used.
4. Scenario: Solve a real-world situation.
5. Debug: Identify incorrect assumptions or implementation mistakes.
6. Trade-offs: Discuss advantages, disadvantages and alternatives.

Example — Node.js: explain the event loop; async execution; CPU-intensive blocking; worker threads vs. clustering; handling CPU-intensive workloads.

Example — Database systems: explain indexing; unnecessary indexes; diagnosing slow queries; transaction isolation; consistency and concurrency.

Each question associated with: question ID, technology, core concept, difficulty, expected answer criteria, evaluation rubric, common misconceptions, competency mapping.

## 8.5 Post-interview agentic pipeline

After the interview reaches COMPLETED status, a five-agent pipeline runs asynchronously to produce the report. Agentic behaviour is **only used post-interview** — never during an active session.

**Three phases:**

**Phase A — Parallel analysis (three agents run concurrently):**

- **TechnicalAnalysisAgent** — calls tools to retrieve technical responses, coding results, and expected-answer criteria from the question bank. Performs multi-turn reasoning to identify per-topic knowledge gaps, surface specific response excerpts that reveal each gap, and assign evidence-backed depth scores. Does not assign a final numeric score — analysis only. Max 8 turns.
- **ExperienceAnalysisAgent** — retrieves project, internship, and behavioural responses alongside resume data. Evaluates quality of ownership claimed versus demonstrated, specificity of contributions, and flags inconsistencies between stated experience and interview answers. Max 6 turns.
- **CommunicationAnalysisAgent** — retrieves transcripts and raw speech feedback. Assesses clarity, structured thinking, filler-word rate, confidence versus hedging, and identifies specific sentence examples of each finding. Max 5 turns.

Each Phase A agent writes its structured output into `interview_report.report_payload` JSONB under its analysis key.

**Phase B — Synthesis (single LLM call, no tool loop):**

**SynthesisAgent** reads all three Phase A outputs from `report_payload` and constructs a holistic `CandidateProfile` — a unified picture of where knowledge is strong and weak, how experience quality relates to technical gaps, and whether communication masks or amplifies technical issues. Writes the profile back to `report_payload["candidate_profile"]`. Runs as a single LLM completion, not an agent loop, since no tool calls are needed.

**Phase C — Roadmap and feedback (one agent):**

**RoadmapAndFeedbackAgent** reads the `CandidateProfile` and the role's competency framework. It performs DB-first resource lookup (`search_learning_resources`); if fewer than two results exist for a knowledge gap it calls `fetch_web_resources`; internet-fetched results are written back to the `learning_resource` table (tagged `source=WEB_FETCHED`, institution-scoped) so future students benefit. It produces:

- An ordered roadmap of improvement steps with resources per step
- Human mentor feedback — written as a senior engineer who conducted this specific interview, not a generic summary

**Mentor feedback contract:** Every feedback item must reference a specific moment from the interview using the candidate's exact words. The pattern is: *"When you answered [question], you said '[exact quote]' — this revealed [gap]. Here is how to think about it differently: [correction]. This matters because [consequence]."* Generic observations, unanchored to a specific interview exchange, are not permitted. The feedback must tell the candidate precisely where they failed, why it matters, and what to do next.

The pipeline produces the following `report_payload` structure:

```json
{
  "candidate_profile": { ... },
  "mentor_feedback": [
    {
      "gap_title": "Event loop understanding",
      "moment": "When asked about async execution you said 'it runs in background threads'",
      "why_wrong": "...",
      "correct_mental_model": "...",
      "how_to_fix": "...",
      "resources": [{ "title": "...", "url": "..." }]
    }
  ],
  "roadmap": [ ... ],
  "executive_summary": "...",
  "strengths": [ ... ],
  "areas_for_improvement": [ ... ]
}
```

**Report status lifecycle:** A stub `interview_report` row is created synchronously in the same database transaction that transitions the attempt to COMPLETED, **before** the `INTERVIEW_COMPLETE` WebSocket message is sent to the client. This guarantees the client never receives a 404 when it navigates to the report page. Status progresses: `PENDING` (stub created) → `GENERATING` (worker picks it up) → `READY` or `FAILED`.

**Worker model:** The pipeline runs inside an in-process `report_pipeline_worker` background asyncio task, registered in the FastAPI lifespan alongside `scan_worker` and `outbox_worker`. It polls the database every 10 seconds with `SELECT FOR UPDATE SKIP LOCKED` to pick up PENDING reports. On startup and every 15 minutes it also runs a recovery query to re-queue any COMPLETED attempts that have no report row or are stuck in PENDING/GENERATING — this covers reports dropped by a previous server restart.

## 8.6 Coding assessment

Provided through the company's internal coding platform. Requirements: retrieve role-appropriate questions, display problem statements and constraints, provide supported languages, provide integrated coding editor, submit code through external API, execute code, evaluate test cases, return execution results, record coding performance, include coding evidence in final report. The coding platform remains independent.

## 8.7 System design

Initial release: ask predefined or controlled AI-generated system-design questions; evaluate architectural understanding, database selection, caching and scalability, API design, fault tolerance, trade-offs and reasoning.

Phase 2: introduce interactive system-design canvas for drawing and designing systems; allow components and connections; evaluate architecture diagrams; allow candidates to explain design decisions.

## 8.8 Behavioural evaluation

Evaluate: ownership, collaboration, conflict resolution, decision-making, problem handling, situational reasoning, STAR response structure, lessons learned.

Reported separately. Contribution to overall score must be explicitly defined in the scoring rubric.

## 8.9 Final evaluation

Consolidate: technical fundamentals, core concepts, practical technical knowledge, coding results, projects and internships, system design, behavioural assessment, communication. Generate final evidence-backed report.

---

# 9. Adaptive questioning and multi-turn memory

## 9.1 Adaptive questioning

AI adapts question difficulty and follow-up depth based on candidate responses:
- Strong answer → more challenging follow-up.
- Partially correct → probe the missing concept.
- Incorrect → clarifying or diagnostic question.
- Unclear → request explanation or example.

Adaptive questioning must not remove mandatory question coverage.

## 9.2 Multi-turn memory

AI retains relevant information from earlier turns.

Example — candidate says "I implemented Redis caching in my project." Later: Why did you choose Redis? How did you manage cache invalidation? What happened when Redis became unavailable?

Maintain: candidate claims, previous answers, relevant technical details, unresolved questions, previously identified misconceptions, project and internship context, follow-up history.

## 9.3 Strict interview direction control

The AI must never independently control the interview plan. The backend maintains authoritative interview state.

Before the interview: generate a fixed plan — mandatory questions, section durations, question priorities, follow-up limits.

During the interview:
1. Ask the current planned question.
2. Receive the response.
3. Evaluate the response.
4. Generate a permitted follow-up if appropriate.
5. Enforce the follow-up limit.
6. Advance to the next mandatory question.

The AI must not spend the remaining interview time exploring unrelated topics.

Example — Full Stack Developer mandatory sections: Introduction, Project discussion, JavaScript, React, Node.js, Database concepts, Coding, Final evaluation.

If the student starts discussing DevOps, the AI can briefly acknowledge it but must return to the assigned Full Stack interview.

Backend state must include: current section, current question ID, mandatory questions remaining, follow-ups used, remaining time, section time allocation, candidate responses, coding status, evaluation status, interview completion status.

The LLM controls conversational wording but must not own the authoritative interview state.

---

# 10. External coding platform integration

## 10.1 Integration architecture

The company's internal coding platform remains an independent application with its own frontend, backend, database, question management, and code execution infrastructure. The placement platform integrates through an API.

## 10.2 Required operations

Question retrieval: target role, difficulty, category, problem ID, problem statement, constraints, sample inputs/outputs, supported languages, starter code if available.

Code execution: interview session ID, problem ID, programming language, source code, execution status, compilation errors, passed test cases, total test cases, runtime, memory usage, evaluation result.

The exact integration contract follows the internal coding platform's available API; the integration layer must support a single combined endpoint if that is the provider's chosen contract.

## 10.3 Coding evaluation rules

Evaluate: correctness, test-case performance, edge-case handling, problem decomposition, time complexity, space complexity, code clarity, problem-solving approach, ability to explain implementation decisions.

Actual execution results are authoritative for test-case correctness. AI must not override execution results. Hidden test cases must never be exposed to the student.

Code-editing history can only be evaluated if the external provider exposes appropriate events or snapshots. Final submission data alone cannot establish how the candidate developed the solution.

---

# 11. Interview scoring and evaluation

## 11.1 Overall score formula

**Overall Readiness Score = (Technical Readiness × 0.98) + (Communication Score × 0.02)**

Example: Technical 80, Communication 90 → (80 × 0.98) + (90 × 0.02) = 80.2

Communication must also be displayed separately.

## 11.2 Technical readiness components

May combine: fundamentals and core-concept understanding, practical technical knowledge, coding and problem-solving, project and internship understanding, system-design competency where assessed, role-specific technical competency.

Internal component weights defined in role-specific evaluation rubrics and must total 100%.

## 11.3 Communication evaluation

Evaluate: clarity, relevance, structured explanations, technical articulation, fluency and comprehensibility. Communication contributes 2% to the overall score.

## 11.4 Behavioural evaluation

Report behavioural competency separately. Its contribution to the final score must be explicitly defined in the scoring rubric rather than allowing the LLM to introduce an arbitrary weight.

## 11.5 Evidence-backed scoring

Every important score must be supported by evidence.

Evidence sources: question IDs, candidate responses, transcript excerpts, interview timestamps, expected answer criteria, coding submission IDs, execution results, test-case summaries, system-design artefacts when available.

If sufficient evidence is unavailable, mark a competency as insufficiently assessed instead of inventing a score.

Scoring rubrics must be versioned to preserve historical consistency.

---

# 12. Speech feedback

Generate separate speech and communication feedback.

Possible metrics: speaking rate, long pauses, filler words, response clarity, speech-to-text completeness, answer relevance.

Present as coaching guidance. Accent, voice pitch, and speaking style must not be treated as proxies for technical ability.

---

# 13. Proctoring and interview integrity

## 13.1 Initial release

No webcam monitoring, screen recording, video recording, or image-processing-based proctoring.

Monitor lightweight session-integrity events only: tab switching, browser visibility changes, fullscreen exits, copy/paste events, suspicious session events, interview interruption and reconnection.

## 13.2 Proctoring rules

- Inform students about monitored events.
- Record timestamps.
- Associate events with interview sessions.
- Display event summaries only to authorised users.
- Do not automatically classify a student as cheating based on one event.
- Use event information as contextual evidence only.

## 13.3 Future extension

Phase 2 or later: optional webcam monitoring, optional screen monitoring, explicit student consent, institution-level controls, clear retention and privacy policies. Not part of the initial implementation.

---

# 14. Reports and downloads

## 14.1 Individual student report

Report generation is asynchronous. When an interview ends, a stub report row is created immediately (status `PENDING`) before the platform notifies the client. A background worker then runs the five-agent analysis pipeline and transitions the status through `GENERATING` to `READY` (or `FAILED` after three unsuccessful attempts). The platform displays a "Your report is being prepared" screen while status is `PENDING` or `GENERATING`, and loads the full report once status is `READY`. If generation fails, the platform shows a failure message and advises the student to contact support.

Include: student information, institution and session references, interview information, target job role, overall readiness score, technical readiness score, communication score, technology-wise breakdown, core-concept evaluation, coding performance, project and internship evaluation, system-design evaluation where applicable, behavioural assessment, strengths, weaknesses, knowledge gaps, evidence references, improvement recommendations, recommended learning resources, mentor feedback (anchored to specific interview moments — see §8.5), speech feedback, interview date and duration.

## 14.2 Downloadable reports

Preferred format: Excel (.xlsx).

Suggested sheets:
1. Overall Summary
2. Student-wise Scores
3. Technology-wise Breakdown
4. Core Concept Assessment
5. Coding Assessment
6. Communication Assessment
7. Project and Internship Evaluation
8. Behavioural Assessment
9. Knowledge Gaps
10. Improvement Recommendations

Also support: PDF individual reports, downloadable interview summaries, downloadable group reports.

## 14.3 Group reports

Trainers can view reports only for their authorised groups.

Include: group average technical readiness, group average communication score, technology-wise averages, strongest and weakest competencies, student-wise comparison, students requiring improvement, interview completion statistics, progress across multiple assessments.

Institution-wide aggregated reports are reserved for Super Admin.

---

# 15. Dashboards

## 15.1 Super Admin dashboard

Display: total trainers, institutions, students, groups, interview sessions; completed and pending interviews; institution-wise performance; platform-wide performance; institution-wide schedules; credit usage; trainer activity; institution-level analytics; exportable institution and platform reports; pending institution-transfer requests.

## 15.2 Trainer dashboard

Display: associated institutions, own active sessions, own student groups, total students in authorised sessions, upcoming classes and interviews, completed interviews, pending interviews, credit requests, individual performance, own group performance, students requiring attention.

Must not contain institution-wide management or institution-wide reports.

## 15.3 Student dashboard

Display: profile completion, institution association, resume status, target job role, available self-service credits, upcoming assigned interviews, self-service interview creation, interview history, latest report (if status is `PENDING` or `GENERATING` show "Report being prepared" with the interview date; link to the report page once status is `READY`), technical readiness trends, communication progress, knowledge gaps, recommended learning resources, credit requests and their status.

---

# 16. Bulk onboarding and interview assignment

## 16.1 Bulk student onboarding

Trainers import students into authorised sessions using CSV.

Requirements: upload CSV, validate required columns, detect duplicate records, preview student information, associate students with correct institution and group, generate invitations or joining instructions, display import success and failure summaries.

Bulk onboarding must not bypass the one-institution-per-student rule.

## 16.2 Interview assignment

Trainers can: assign interviews individually or to entire groups, schedule interviews, select target job roles, configure difficulty, select assessment categories, set interview duration, monitor assignment status, view completion status, export assignment results.

Assigned interviews must be institution-funded and must not consume student self-service credits.

---

# 17. Personalised learning and improvement

After each interview, the post-interview pipeline (§8.5) identifies specific areas requiring improvement and constructs a personalised roadmap.

For every identified gap: identify the weak concept, explain precisely why it was marked weak by referencing the candidate's exact words from the interview, recommend learning material, recommend relevant practice questions, suggest a suitable next assessment.

**Resource selection:** The platform first searches its curated `learning_resource` library filtered by the relevant competency IDs and difficulty level. If fewer than two suitable resources exist for a gap, the `RoadmapAndFeedbackAgent` fetches resources from the internet, validates each URL is reachable, and stores valid results back into the `learning_resource` table tagged as `WEB_FETCHED` and scoped to the student's institution (or platform-wide if institution-agnostic). This means the resource library grows automatically over time and future students benefit from resources found for earlier cohorts.

Track whether the student improves in previously weak areas across multiple interview attempts. Recommendations must be relevant to the target role and grounded in actual assessment evidence from the specific interview — generic advice not tied to an observed answer is not permitted.

---

# 18. Technology architecture

## 18.1 Technology stack

  -----------------------------------------------------------------------
  Component               Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Frontend                Next.js / React         Platform interfaces

  Backend                 Python + FastAPI        APIs and interview
                                                  orchestration

  Transcription           Whisper                 Speech-to-text
                          (openai/whisper-large-v3)

  LLM                     DeepSeek V4.1 Flash     Question generation,
                                                  follow-ups and
                                                  evaluation

  Database                PostgreSQL              Structured application
                                                  records

  Vector storage          pgvector                Semantic retrieval

  Cache                   Redis                   Active interview state
                                                  and timers

  Coding execution        External company coding Question retrieval and
                          platform                code evaluation
  -----------------------------------------------------------------------

## 18.2 PostgreSQL

Stores: users and roles, trainers, institutions, trainer-institution associations, institution memberships, student profiles, groups, group memberships, temporary group keys and redemptions, group access periods and student account entitlements, sessions and schedules, interview assignments, credit accounts and transactions, credit requests, resumes and extracted information, job descriptions, competency frameworks, question banks, interview configurations, interview attempts and answers, coding submissions and results, evaluation results, reports, institution-transfer requests and decisions, audit logs.

## 18.3 pgvector

Use vector search for: resume and project context retrieval, relevant technical question retrieval, semantic matching against competencies, learning resource retrieval, relevant multi-turn interview context.

## 18.4 Redis

Use for: active interview state, interview timers, temporary session data, real-time coordination, frequently accessed cache data.

PostgreSQL remains the durable source of truth. Redis must not be the only place where interview progress is stored.

## 18.5 AI responsibilities

Whisper (openai/whisper-large-v3): transcribe candidate speech, provide transcription for evaluation, support voice-based interview interaction.

DeepSeek V4.1 Flash: generate contextual questions, generate controlled follow-ups, analyse candidate responses, evaluate technical understanding, evaluate communication, generate improvement recommendations, generate report summaries.

The backend orchestrator controls: interview state, mandatory questions, follow-up limits, interview timing, section transitions, credit consumption, interview funding source, interview completion.

---

# 19. Suggested database entities

Entities to consider during database design:

1. User 2. Role 3. TrainerProfile 4. StudentProfile 5. Institution 6. TrainerInstitution 7. InstitutionMembership 8. InstitutionTransferRequest 9. StudentGroup 10. GroupMembership 11. TrainingSession 12. SessionTrainer 13. SessionGroup 14. SessionEnrollment 15. SessionSchedule 16. JoiningCode 17. InterviewAssignment 18. InterviewConfiguration 19. CreditAccount 20. CreditTransaction 21. CreditRequest 22. Resume 23. ExtractedSkill 24. JobDescription 25. CompetencyFramework 26. QuestionBank 27. Question 28. QuestionConcept 29. InterviewAttempt 30. InterviewStage 31. InterviewQuestion 32. CandidateResponse 33. FollowUpRecord 34. CodingAssessment 35. CodingSubmission 36. CodingExecutionResult 37. SystemDesignAssessment 38. BehaviouralAssessment 39. EvaluationRubric 40. EvaluationResult 41. EvidenceRecord 42. SpeechFeedback 43. ProctoringEvent 44. LearningResource 45. Recommendation 46. InterviewReport 47. AuditLog

The final schema must preserve tenant boundaries, concurrent session relationships, and historical interview records.

## 19.1 Database design and normalization requirements

Normalize to **Third Normal Form (3NF)** for transactional/core business data.

- Avoid repeating groups, multi-value columns, and comma-separated identifiers.
- Each entity must have a stable primary key.
- Every non-key attribute must depend on the key, the whole key, and nothing but the key.
- Separate independently managed concepts into their own entities (users, role assignments, trainer profiles, institutions, trainer-institution associations, student institution memberships, signup keys, key redemptions, access entitlements, sessions, groups, session enrolments).
- Model many-to-many relationships through junction/association entities.
- Do not duplicate institution, trainer, student, or session descriptive data across unrelated records; use foreign keys.
- Store time-limited access in a dedicated entitlement/access-grant concept rather than embedding expiry fields in multiple profile/session records.
- Store temporary group-key configuration separately from each key redemption, group membership, group access period, and student account entitlement. Key expiry must not control ongoing access.
- Store credit transactions, interview attempts, evaluations, and audit events as independently identifiable records.
- Use foreign keys, unique constraints, check constraints, and transactions to enforce integrity.
- Enforce the maximum of three concurrent group memberships per student through a transaction-safe mechanism; do not rely on a simple UI validation or unsafe count-then-insert sequence.
- Enforce uniqueness of a group's name within its session and prevent duplicate active student-group memberships.
- Use explicit status fields and timestamps for lifecycle management; avoid encoding business state in loosely interpreted text fields.
- Preserve historical records when memberships, keys, access entitlements, or trainer associations change.
- Use JSON only for genuinely variable/unstructured payloads (raw provider responses or versioned configuration snapshots), not as a substitute for relational modelling.
- Apply tenant-aware constraints and query filters so a trainer cannot cross institution boundaries through an indirect relationship.
- Keep modules loosely coupled: authentication/identity, institutions and memberships, signup/access management, sessions and enrolments, credits, interview orchestration, coding integration, evaluation and reporting must interact through clear service/API boundaries.
- A module must not directly depend on another module's internal implementation.
- Avoid circular foreign-key dependencies and circular service dependencies.
- Use database transactions for atomic operations: temporary group-key redemption plus account creation and group membership, three-group maximum enforcement, credit deduction, institution transfer.
- Add indexes for foreign keys and common filters including institution, trainer, student, session, entitlement status/expiry, and interview attempt identifiers.
- Enforce uniqueness and idempotency for signup-key redemption, access changes, credit transactions, and external coding submissions.

### Conceptual data areas

- Identity and access: User, Role, UserRole, TrainerProfile, StudentProfile
- Institution relationships: Institution, TrainerInstitution, InstitutionMembership, InstitutionTransferRequest
- Signup and access: TemporaryGroupKey, GroupKeyRedemption, GroupMembership, GroupAccessPeriod, StudentAccessEntitlement, AccessPeriodChange
- Learning operations: StudentGroup, GroupMembership, TrainingSession, SessionTrainer, SessionGroup, SessionEnrollment, SessionSchedule
- Credits and assessments: CreditAccount, CreditTransaction, CreditRequest, InterviewAssignment, InterviewAttempt and assessment/evaluation records
- Audit and reporting: AuditLog, ReportSnapshot and export records where required

The conceptual list is not a mandate to create one table per noun. Validate against 3NF during detailed design; avoid both under-normalisation and unnecessary fragmentation.

---

# 20. Functional requirements

  FR-001: Support Super Admin, Trainer and Student roles.
  FR-002: Trainers can associate with multiple institutions.
  FR-003: Institutions can have multiple trainers and groups.
  FR-004: Multiple trainers can conduct different sessions concurrently within one institution.
  FR-005: Each session maintains independent trainer, group, schedule, enrolment and interview state.
  FR-006: Trainers can create named groups within authorised sessions.
  FR-007: Every group must have a required, user-defined name, unique within its session.
  FR-008: A temporary group key supports first-time registration and existing-student group joining.
  FR-009: First-time registration with a valid group key automatically creates the account and group membership.
  FR-010: Existing students can redeem a valid group key without creating duplicate accounts.
  FR-011: Temporary key validity is configurable and independent of group/student access periods.
  FR-012: Each group has its own configurable access period.
  FR-013: Authorised Admin/Trainer and Super Admin can extend or reduce group/student access periods.
  FR-014: A student may have no more than three concurrent group memberships.
  FR-015: Group-limit and duplicate-membership checks are enforced transactionally.
  FR-008: A student can belong to only one institution at a time.
  FR-009: Institution changes require Super Admin approval and supporting evidence/documents.
  FR-010: Institution-level data isolation must be enforced.
  FR-011: Institution-wide reports and management are Super Admin-only.
  FR-012: Trainers can view only their authorised sessions, groups and students.
  FR-013: Students receive five default self-service interview credits.
  FR-014: One credit is deducted after successful delivery of the first question in a self-service interview.
  FR-015: Platform-side failures support credit restoration.
  FR-016: Trainer-assigned interviews are institution-funded and do not consume student credits.
  FR-017: Students can request additional credits.
  FR-018: Trainers can allocate credits individually or to groups within their authority.
  FR-019: Students can independently create interviews using available credits.
  FR-020: Trainers can create and assign interviews individually or by group.
  FR-021: Interview duration defaults to 30 minutes and is configurable.
  FR-022: Support resume-based interview personalisation.
  FR-023: Support job description analysis.
  FR-024: Support role calibration.
  FR-025: Use predefined technical question banks.
  FR-026: Evaluate technical fundamentals and core concepts.
  FR-027: Generate contextual AI follow-up questions.
  FR-028: Enforce configurable follow-up limits.
  FR-029: Maintain mandatory question coverage through backend orchestration.
  FR-030: Support multi-turn interview memory.
  FR-031: Adapt question difficulty within the assigned interview plan.
  FR-032: Integrate with the external coding platform.
  FR-033: Support live coding assessment.
  FR-034: Support system-design questions in Phase 1.
  FR-035: Introduce interactive system-design canvas in Phase 2.
  FR-036: Evaluate behavioural competencies.
  FR-037: Communication contributes 2% to overall readiness.
  FR-038: Technical readiness contributes 98% to overall readiness.
  FR-039: Scores must be supported by evidence.
  FR-040: Generate speech feedback.
  FR-041: Initial proctoring monitors lightweight session events only.
  FR-042: Initial release does not use webcam or screen recording.
  FR-043: Generate individual interview reports.
  FR-044: Generate group analytics within trainer permissions.
  FR-045: Generate institution-wide analytics for Super Admin.
  FR-046: Support Excel report downloads.
  FR-047: Support PDF report downloads.
  FR-048: Students can view historical interview performance.
  FR-049: Generate personalised learning recommendations.
  FR-050: Support CSV bulk onboarding.
  FR-051: Trainers can schedule and monitor interviews.
  FR-052: Support concurrent sessions without cross-session state interference.

---

# 21. Non-functional requirements

## Security
Role-based access control; institution-level data isolation; secure authentication; secure resume storage; protected external API credentials; audit logging; secure report access; tenant-aware database queries.

## Performance
Low-latency interview responses; reliable transcription; efficient report generation; responsive dashboards; efficient vector retrieval; support concurrent classes and interviews.

## Reliability
Interview state persistence; network interruption handling; reconnection support; duplicate submission prevention; idempotent credit transactions; AI failure handling; transcription failure handling; coding execution timeout handling; isolation between concurrent sessions.

## Scalability
Support concurrent interviews, multiple institutions, multiple trainers per institution, trainers across multiple institutions, multiple simultaneous sessions within one institution; scale interview processing independently.

## Privacy
Clear interview consent; configurable transcript retention; secure resume and report access; no webcam or screen recording in initial release; transparent proctoring event disclosures; controlled institution-transfer records.

## User experience and visual design

- Polished, premium, modern SaaS interface — not a generic admin template.
- Consistent design system: typography, spacing, colour, elevation, borders, icons, buttons, forms, tables, charts, status indicators.
- Clear information hierarchy, uncluttered layouts, purposeful whitespace, readable data visualisations.
- Role-specific dashboards: Super Admin, Trainer/Admin, and Student see only actions and information relevant to their permissions.
- Cohesive responsive experience across desktop, tablet, and mobile.
- Interview screens prioritise focus, readability, and low-distraction interaction; administrative screens may use denser layouts.
- Clear loading, empty, success, validation, error, offline/reconnection, and expired-access states.
- Signup and onboarding must clearly explain the signup-key purpose, access duration, and expiry date before or immediately after account creation.
- Temporary-key expiry, group-access expiry, and student account-entitlement expiry must be displayed as separate statuses without requiring account recreation.
- Accessible colour contrast, keyboard navigation, visible focus states, semantic controls, screen-reader-friendly labels.
- WCAG 2.1 AA target accessibility baseline.
- Subtle, purposeful animations that respect reduced-motion preferences.
- Consistent terminology: "temporary group key" for registration/group joining; "group access period" for access to group activities; "student account entitlement" for general platform access. Do not imply that key expiry ends an existing student's access.

## Maintainability
Modular backend architecture; versioned evaluation rubrics; versioned question banks; versioned interview configurations; external coding platform adapter; structured audit logs.

---

# 22. Development phases

## Phase 1 — Core platform

Super Admin/Trainer/Student roles; institution and trainer associations; multiple concurrent sessions and classes; named groups; temporary group keys; independent key-validity/group-access/student-account entitlement periods; server-enforced maximum of three concurrent groups per student; institution-level data isolation; one-institution-per-student rule; institution-transfer approval workflow; student onboarding; resume processing; student credit management; institution-funded assigned interviews; student-created self-service interviews; interview configuration; AI interview orchestration; predefined technical question bank; core-concept evaluation; bounded AI follow-ups; multi-turn memory; job description analysis; role calibration; live coding integration; system-design questions without interactive canvas; behavioural evaluation; technical and communication scoring; evidence-backed reports; speech feedback; lightweight proctoring events; Super Admin institution dashboard; trainer session/group dashboard; student dashboard; bulk onboarding; interview assignment and scheduling; Excel and PDF exports.

## Phase 2 — Advanced assessment

Interactive system-design canvas; candidate architecture diagrams; diagram-based evaluation; advanced student progress tracking; advanced learning recommendations; optional shareable reports; optional webcam/screen monitoring with explicit consent and institution controls.

## Phase 3 — Advanced placement intelligence

Advanced skill-gap analysis; longitudinal competency tracking; placement-readiness predictions; advanced system-design assessments; expanded role-specific assessment frameworks; advanced institution benchmarking for Super Admin.

---

# 23. Core business rules

1. The backend, not the LLM, controls the interview plan.
2. Mandatory questions must not be skipped because of unrelated discussions.
3. AI-generated follow-ups must have strict limits.
4. Resume-based questions must examine actual candidate contributions.
5. Core-concept evaluation must test understanding and application.
6. Coding correctness must be based on actual execution results.
7. Technical readiness contributes 98% to the overall score.
8. Communication contributes 2% to the overall score.
9. Behavioural evaluation must use an explicit scoring rubric.
10. Scores must have supporting evidence.
11. Student credits must be managed through an auditable transaction ledger.
12. Trainer-assigned interviews are institution-funded.
13. Self-service interviews consume student credits.
14. Trainers can work across multiple institutions.
15. A student can belong to only one institution at a time.
16. Institution transfers require Super Admin approval and supporting evidence.
17. Students are associated through institution membership and session enrolment, not permanent trainer ownership.
18. Multiple trainers can conduct different classes simultaneously within one institution.
19. Trainers cannot access institution-wide reports or management.
20. Institution-wide reports and management are Super Admin-only.
21. Initial proctoring must not use webcam or screen recording.
22. System-design canvas belongs to Phase 2.
23. Historical reports must preserve the configuration and rubric used during the original interview.

---

# 24. Acceptance criteria

The initial release is functionally complete when:

- Super Admin can manage trainers and institutions.
- Trainers can operate across multiple institutions.
- Multiple trainers can manage authorised sessions within one institution.
- Multiple classes can run concurrently without state interference.
- Trainers can access only their authorised sessions, groups, and students.
- Institution-wide reports and management available only to Super Admin.
- Trainers can create named groups within authorised sessions.
- Every group has a required name appearing consistently in UI and reports.
- A temporary key is associated with exactly the intended group and supports first-time registration and existing-student group joining.
- First-time registration with a valid key automatically creates the account and adds the student to the associated group.
- An existing student can redeem a valid key to join the associated group without creating a duplicate account.
- Temporary group-key validity is configurable and independent of group/student access periods.
- Key expiry or revocation does not remove existing memberships or shorten access periods.
- Each group has its own configurable access period.
- Authorised Admin/Trainer and Super Admin can extend or reduce group/student access periods with audit history.
- A student cannot have more than three concurrent group memberships; enforced server-side and transactionally.
- A student can belong to only one institution at a time; group keys cannot bypass institution-transfer approval.
- Institution changes require Super Admin approval and supporting documents.
- Students receive five initial self-service interview credits.
- Credits are deducted only after the first question is successfully delivered.
- Trainer-assigned interviews are institution-funded and do not consume student credits.
- Additional credit requests and approvals work.
- Students can independently create interviews using available credits.
- Trainers can create and assign individual and group interviews.
- Interview duration is configurable with a 30-minute default.
- Resume and job-role onboarding works.
- Core technical concepts are evaluated.
- Project and internship discussions support limited AI follow-ups.
- Mandatory question coverage is maintained.
- AI cannot derail the assigned role or interview plan.
- Multi-turn memory supports relevant follow-ups.
- Job descriptions inform role calibration.
- Coding questions and execution results are integrated from the external coding platform.
- System-design questions are supported.
- Technical and behavioural evaluations are generated.
- Communication contributes only 2% to the overall score.
- Evidence-backed reports are generated.
- Speech feedback is available.
- Lightweight proctoring events are captured.
- No webcam or screen recording in the initial release.
- Students and trainers can access authorised reports.
- Excel and PDF downloads work.
- Trainer group analytics and Super Admin institution analytics work.

---

# 25. Core product principle

The platform is a structured placement-readiness assessment and improvement system — not simply an AI mock interview application.

**The AI controls the conversation. The backend controls the interview. The evidence controls the score.**

The platform tells each student: what they know; what they do not understand; where their technical weaknesses exist; how effectively they solve problems; how well they communicate; what they should learn next; whether they are improving over time.

The ultimate objective is to make placement readiness measurable, explainable and improvable.
