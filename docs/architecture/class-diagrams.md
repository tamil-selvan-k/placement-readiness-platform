# Class Diagrams — Low-Level Design

> Source: Mermaid class diagrams from the platform's LLD specification.
> These diagrams define the entity relationships across all 61 tables in the schema.

---

## 1. Profiles & Institutions

```mermaid
classDiagram
direction LR

class app_user {
  +UUID id
  +varchar email
  +text password_hash
  +varchar display_name
  +account_status account_status
}

class user_role {
  +UUID id
  +UUID user_id
  +user_role_code role_code
  +timestamptz assigned_at
  +timestamptz revoked_at
}

class student_profile {
  +UUID id
  +UUID user_id
  +profile_status profile_status
  +jsonb resume_data
  +int resume_schema_version
}

class trainer_profile {
  +UUID id
  +UUID user_id
  +profile_status profile_status
}

class institution {
  +UUID id
  +varchar name
  +varchar slug
  +institution_status institution_status
}

class student_institution_membership {
  +UUID id
  +UUID student_profile_id
  +UUID institution_id
  +membership_status membership_status
  +membership_source membership_source
}

class institution_transfer_request {
  +UUID id
  +UUID from_membership_id
  +UUID target_institution_id
  +transfer_status transfer_status
  +UUID resulting_membership_id
}

class transfer_evidence {
  +UUID id
  +UUID transfer_request_id
  +UUID file_asset_id
  +varchar evidence_label
}

class file_asset {
  +UUID id
  +UUID uploaded_by_user_id
  +varchar storage_provider
  +varchar object_key
  +varchar mime_type
  +bigint size_bytes
}

class trainer_scope_grant {
  +UUID id
  +UUID trainer_profile_id
  +trainer_scope_type scope_type
  +UUID institution_id
  +UUID training_session_id
  +UUID student_group_id
  +trainer_scope_role scope_role
}

app_user "1" --> "0..*" user_role : has roles
app_user "1" --> "0..1" student_profile : student profile
app_user "1" --> "0..1" trainer_profile : trainer profile
app_user "1" --> "0..*" file_asset : uploads
student_profile "1" --> "0..*" student_institution_membership : memberships
institution "1" --> "0..*" student_institution_membership : contains
student_institution_membership "1" --> "0..*" institution_transfer_request : transfer source
institution "1" --> "0..*" institution_transfer_request : target
institution_transfer_request "1" --> "0..*" transfer_evidence : evidence
file_asset "1" --> "0..*" transfer_evidence : attached file
trainer_profile "1" --> "0..*" trainer_scope_grant : receives grants
institution "1" --> "0..*" trainer_scope_grant : institution scope
```

---

## 2. Sessions & Groups

```mermaid
classDiagram
direction LR

class training_session {
  +UUID id
  +UUID institution_id
  +varchar name
  +timestamptz starts_at
  +timestamptz ends_at
  +session_status session_status
}

class student_group {
  +UUID id
  +UUID training_session_id
  +varchar name
  +group_status group_status
  +timestamptz access_starts_at
  +timestamptz access_ends_at
  +access_status access_status
}

class session_enrollment {
  +UUID id
  +UUID training_session_id
  +UUID student_institution_membership_id
  +membership_status membership_status
}

class group_membership {
  +UUID id
  +UUID student_group_id
  +UUID session_enrollment_id
  +membership_status membership_status
  +UUID joined_via_key_id
  +timestamptz access_override_starts_at
  +timestamptz access_override_ends_at
}

class temporary_group_key {
  +UUID id
  +UUID student_group_id
  +UUID issued_by_trainer_id
  +varchar key_hash
  +int redemption_limit
  +int redemption_count
  +key_status key_status
}

class student_account_entitlement {
  +UUID id
  +UUID student_profile_id
  +entitlement_type entitlement_type
  +access_status access_status
  +timestamptz starts_at
  +timestamptz ends_at
}

class session_schedule {
  +UUID id
  +UUID training_session_id
  +UUID student_group_id
  +schedule_type schedule_type
  +schedule_status schedule_status
  +timestamptz starts_at
  +timestamptz ends_at
}

class schedule_attendee {
  +UUID id
  +UUID session_schedule_id
  +UUID session_enrollment_id
  +attendance_status attendance_status
  +timestamptz marked_at
}

class student_import_job {
  +UUID id
  +UUID training_session_id
  +UUID student_group_id
  +UUID uploaded_file_asset_id
  +import_status import_status
  +int total_rows
  +int succeeded_rows
  +int failed_rows
}

training_session "1" --> "0..*" student_group : contains
training_session "1" --> "0..*" session_enrollment : enrolments
student_institution_membership "1" --> "0..*" session_enrollment : enrolled student
student_group "1" --> "0..*" group_membership : memberships
session_enrollment "1" --> "0..*" group_membership : group participation
student_group "1" --> "0..*" temporary_group_key : join keys
student_profile "1" --> "0..*" student_account_entitlement : entitlements
training_session "1" --> "0..*" session_schedule : schedules
student_group "1" --> "0..*" session_schedule : group schedules
session_schedule "1" --> "0..*" schedule_attendee : attendees
session_enrollment "1" --> "0..*" schedule_attendee : attendance
training_session "1" --> "0..*" student_import_job : imports
student_group "1" --> "0..*" student_import_job : group imports
```

---

## 3. Interview Configuration

```mermaid
classDiagram
direction LR

class job_role {
  +UUID id
  +varchar role_key
  +varchar display_name
  +varchar seniority_level
}

class student_job_target {
  +UUID id
  +UUID student_profile_id
  +UUID job_role_id
  +UUID job_description_id
  +boolean is_primary
  +job_target_status target_status
}

class job_description {
  +UUID id
  +UUID uploaded_by_user_id
  +UUID file_asset_id
  +text raw_text
  +jsonb analysis_result
  +varchar analysis_version
  +varchar analysis_status
}

class interview_configuration {
  +UUID id
  +configuration_scope scope_type
  +UUID institution_id
  +UUID training_session_id
  +UUID parent_configuration_id
  +int revision_number
  +int default_duration_minutes
  +jsonb question_distribution
  +jsonb additional_settings
  +numeric technical_weight
  +numeric communication_weight
}

class technology {
  +UUID id
  +varchar technology_key
  +varchar display_name
  +UUID parent_technology_id
}

class competency_framework {
  +UUID id
  +UUID job_role_id
  +varchar name
  +int version_number
}

class competency {
  +UUID id
  +UUID competency_framework_id
  +UUID parent_competency_id
  +varchar competency_code
  +varchar name
}

class competency_technology {
  +UUID competency_id
  +UUID technology_id
  +numeric relevance_weight
}

class question_bank {
  +UUID id
  +varchar bank_key
  +int version_number
  +UUID job_role_id
  +question_bank_scope scope_type
  +bank_status bank_status
}

class question {
  +UUID id
  +varchar question_key
  +int version_number
  +question_type question_type
  +text question_text
  +difficulty_level difficulty_level
  +vector embedding
}

class question_bank_item {
  +UUID id
  +UUID question_bank_id
  +UUID question_id
  +int sort_order
  +boolean is_mandatory
  +numeric selection_weight
}

class question_classification {
  +UUID id
  +UUID question_id
  +question_classification_type classification_type
  +UUID competency_id
  +UUID technology_id
}

class evaluation_rubric {
  +UUID id
  +UUID job_role_id
  +UUID institution_id
  +int revision_number
  +jsonb dimensions
  +varchar evaluation_logic_version
}

job_role "1" --> "0..*" student_job_target : selected role
student_profile "1" --> "0..*" student_job_target : targets
job_description "1" --> "0..*" student_job_target : selected JD
job_role "1" --> "0..*" competency_framework : frameworks
competency_framework "1" --> "0..*" competency : defines
competency "1" --> "0..*" competency : parent hierarchy
competency "1" --> "0..*" competency_technology : technology mapping
technology "1" --> "0..*" competency_technology : competency mapping
job_role "1" --> "0..*" question_bank : role banks
question_bank "1" --> "0..*" question_bank_item : contains
question "1" --> "0..*" question_bank_item : bank placement
question "1" --> "0..*" question_classification : classification
competency "1" --> "0..*" question_classification : competency target
technology "1" --> "0..*" question_classification : technology target
job_role "1" --> "0..*" evaluation_rubric : role rubric
```

---

## 5. Interview Questions, Answers & Attempts

```mermaid
classDiagram
direction LR

class interview_attempt {
  +UUID id
  +UUID student_profile_id
  +UUID interview_assignment_id
  +UUID student_job_target_id
  +UUID interview_configuration_id
  +funding_source funding_source
  +attempt_status attempt_status
  +jsonb resolved_configuration_snapshot
  +jsonb interview_plan_snapshot
  +jsonb candidate_context_snapshot
  +jsonb context_checkpoint
  +timestamptz first_question_delivered_at
}

class interview_question {
  +UUID id
  +UUID interview_attempt_id
  +UUID question_id
  +UUID parent_interview_question_id
  +varchar source_type
  +text question_text_snapshot
  +int sequence_number
  +int follow_up_index
  +varchar section_code
  +question_status question_status
}

class candidate_response {
  +UUID id
  +UUID interview_question_id
  +int revision_number
  +varchar input_mode
  +text response_text
  +boolean is_final
  +UUID supersedes_response_id
  +vector context_embedding
  +varchar context_embedding_model
}

class interview_event {
  +UUID id
  +UUID interview_attempt_id
  +varchar event_category
  +varchar event_type
  +UUID actor_user_id
  +varchar idempotency_key
  +jsonb event_metadata
  +varchar provider_event_status
}

student_profile "1" --> "0..*" interview_attempt : attempts
interview_assignment "1" --> "0..*" interview_attempt : assigned attempts
student_job_target "1" --> "0..*" interview_attempt : target
interview_configuration "1" --> "0..*" interview_attempt : configuration
interview_attempt "1" --> "0..*" interview_question : questions
question "0..1" --> "0..*" interview_question : bank source
interview_question "0..1" --> "0..*" interview_question : parent follow-up
interview_question "1" --> "0..*" candidate_response : responses
candidate_response "0..1" --> "0..*" candidate_response : superseded response
interview_attempt "1" --> "0..*" interview_event : event history
```

---

## 6. AI Interview & Observability

```mermaid
classDiagram
direction LR

class llm_run {
  +UUID id
  +varchar operation_type
  +UUID interview_attempt_id
  +UUID candidate_response_id
  +UUID student_profile_id
  +UUID job_description_id
  +varchar run_status
  +jsonb result_summary
}

class llm_call_attempt {
  +UUID id
  +UUID llm_run_id
  +int attempt_number
  +varchar provider
  +varchar model_name
  +varchar attempt_status
  +int input_tokens
  +int output_tokens
  +numeric total_cost
  +int latency_ms
  +jsonb request_payload_json
  +jsonb response_payload_json
}

class transcription_job {
  +UUID id
  +UUID candidate_response_id
  +varchar provider
  +varchar model_name
  +varchar transcription_status
  +text transcript_text
  +varchar detected_language
  +numeric overall_confidence
  +varchar speech_analysis_status
  +jsonb speech_feedback
}

class transcription_attempt {
  +UUID id
  +UUID transcription_job_id
  +int attempt_number
  +varchar provider_request_id
  +varchar attempt_status
}

class coding_submission {
  +UUID id
  +UUID interview_question_id
  +int revision_number
  +varchar programming_language
  +text source_code
  +varchar submission_status
  +varchar external_submission_id
}

class coding_execution_result {
  +UUID id
  +UUID coding_submission_id
  +int execution_number
  +varchar execution_status
  +int passed_test_cases
  +int total_test_cases
  +int runtime_ms
  +int memory_kb
  +jsonb raw_result
}

llm_run "1" --> "0..*" llm_call_attempt : provider attempts
interview_attempt "0..1" --> "0..*" llm_run : attempt processing
candidate_response "0..1" --> "0..*" llm_run : evaluated response
candidate_response "1" --> "0..*" transcription_job : transcription
transcription_job "1" --> "0..*" transcription_attempt : retries
interview_question "1" --> "0..*" coding_submission : submissions
coding_submission "1" --> "0..*" coding_execution_result : executions
```

---

## 8. Backend Overview (Service Layer)

```mermaid
classDiagram
direction TB

class FastAPIApplication {
  +register_routers()
  +register_middleware()
  +register_exception_handlers()
}

class AuthRouter {
  +login()
  +refresh_token()
  +logout()
}

class InstitutionRouter {
  +manage_institutions()
  +manage_memberships()
  +process_transfers()
}

class SessionRouter {
  +manage_sessions()
  +manage_groups()
  +manage_enrolments()
  +manage_schedules()
}

class ConfigurationRouter {
  +get_effective_configuration()
  +publish_configuration()
}

class InterviewRouter {
  +create_attempt()
  +connect_websocket()
  +submit_response()
  +complete_attempt()
}

class CreditRouter {
  +get_wallet()
  +request_credits()
  +allocate_credits()
}

class ReportRouter {
  +get_report()
  +request_export()
  +manage_consent()
}

class AuthService {
  +authenticate()
  +authorize_role()
  +validate_scope()
}

class InstitutionService {
  +transfer_student()
  +validate_tenant_access()
}

class ConfigurationService {
  +resolve_configuration()
  +create_configuration_snapshot()
}

class CreditService {
  +debit_idempotently()
  +refund_confirmed_failure()
  +allocate_credits()
}

class InterviewOrchestrator {
  +initialize_attempt()
  +deliver_first_question()
  +process_answer()
  +recover_attempt()
  +finalize_attempt()
}

class TranscriptionService {
  +stream_audio()
  +receive_transcript()
  +retry_transcription()
}

class LLMService {
  +evaluate_response()
  +generate_followup()
  +generate_next_question()
}

class CodingService {
  +submit_code()
  +execute_submission()
}

class EvaluationService {
  +evaluate_attempt()
  +calculate_scores()
  +persist_evidence()
}

class RecommendationService {
  +generate_recommendations()
}

class ReportService {
  +build_report_snapshot()
  +generate_export()
  +validate_share_consent()
}

class AuditService {
  +record_change()
  +record_security_event()
}

class OutboxPublisher {
  +publish_pending_events()
  +retry_failed_events()
}

class PostgreSQL {
  +persist_entities()
  +load_attempt_checkpoint()
  +execute_transactions()
}

class Redis {
  +store_live_attempt_state()
  +manage_locks()
  +store_timers()
  +publish_websocket_events()
}

class WhisperTranscriptionProvider {
  +stream_transcription()
}

class DeepSeekProvider {
  +generate_completion()
}

class CodingPlatformProvider {
  +submit_execution()
  +fetch_execution_result()
}

class RQWorker {
  +process_final_analysis()
  +process_report_generation()
  +process_export()
}

class ReactFrontend {
  +call_rest_api()
  +maintain_websocket()
  +render_interview_ui()
}

FastAPIApplication --> AuthRouter
FastAPIApplication --> InstitutionRouter
FastAPIApplication --> SessionRouter
FastAPIApplication --> ConfigurationRouter
FastAPIApplication --> InterviewRouter
FastAPIApplication --> CreditRouter
FastAPIApplication --> ReportRouter

AuthRouter --> AuthService
InstitutionRouter --> InstitutionService
SessionRouter --> InstitutionService
ConfigurationRouter --> ConfigurationService
InterviewRouter --> InterviewOrchestrator
CreditRouter --> CreditService
ReportRouter --> ReportService

InterviewOrchestrator --> CreditService
InterviewOrchestrator --> TranscriptionService
InterviewOrchestrator --> LLMService
InterviewOrchestrator --> CodingService
InterviewOrchestrator --> PostgreSQL
InterviewOrchestrator --> Redis

TranscriptionService --> WhisperTranscriptionProvider
LLMService --> DeepSeekProvider
CodingService --> CodingPlatformProvider

EvaluationService --> LLMService
EvaluationService --> PostgreSQL
RecommendationService --> EvaluationService
RecommendationService --> PostgreSQL
ReportService --> EvaluationService
ReportService --> PostgreSQL

AuditService --> PostgreSQL
OutboxPublisher --> PostgreSQL
OutboxPublisher --> Redis

RQWorker --> EvaluationService
RQWorker --> RecommendationService
RQWorker --> ReportService

ReactFrontend --> AuthRouter
ReactFrontend --> InterviewRouter
ReactFrontend --> ReportRouter
ReactFrontend --> CreditRouter
```

> **Note:** The original diagram referenced `DeepgramProvider` for transcription. This has been updated to `WhisperTranscriptionProvider` to reflect the architecture decision to use self-hosted faster-whisper (CTranslate2) via the transcription-service on port 8001.

---

## Use Case Diagram

```mermaid
flowchart LR
    SA[Super Admin]
    AD[Admin / Trainer]
    ST[Student]

    subgraph SYS["AI Placement Readiness Platform"]
        U1([Manage institutions and users])
        U2([Manage sessions and groups])
        U3([Configure interviews and rubrics])
        U4([Manage question banks])
        U5([Manage admin and trainer access])
        U6([Manage credit allocation])
        U7([Assign interviews])
        U8([Manage schedules and attendance])
        U9([Take AI interview])
        U10([Manage personal resume and job targets])
        U11([View authorized interview reports])
        U12([View learning recommendations])
        U13([Set or revoke report-sharing consent])
        U14([View analytics])
    end

    SA --- U1
    SA --- U2
    SA --- U3
    SA --- U4
    SA --- U5
    SA --- U6
    SA --- U7
    SA --- U8
    SA --- U11
    SA --- U14

    AD --- U2
    AD --- U3
    AD --- U6
    AD --- U7
    AD --- U8
    AD --- U11
    AD --- U14

    ST --- U9
    ST --- U10
    ST --- U11
    ST --- U12
    ST --- U13
```

---

## Diagrams Not Decoded

The following diagrams had encoding truncation in the pasted URLs and could not be decoded:

- **4. Credits & Interview** — covers credit_wallet, credit_transaction, interview_assignment, and their relationships
- **7. Evaluations & Learning Recommendations** — covers attempt_evaluation, dimension_score, response_evaluation, learning_recommendation, and report entities
- **Sequence Diagram** — shows the full interview flow from student login through interview completion

These should be re-exported and added when the original Mermaid source is available.
