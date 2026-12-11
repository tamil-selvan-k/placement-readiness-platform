"""All enum types from the DBML schema (65 enums)."""

import enum


class UserRoleCode(enum.StrEnum):
    SUPER_ADMIN = "SUPER_ADMIN"
    ADMIN = "ADMIN"
    STUDENT = "STUDENT"


class AccountStatus(enum.StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DISABLED = "DISABLED"


class ProfileStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class InstitutionStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class MembershipStatus(enum.StrEnum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    ENDED = "ENDED"
    REVOKED = "REVOKED"


class KeyStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"
    EXHAUSTED = "EXHAUSTED"


class RedemptionContext(enum.StrEnum):
    INITIAL_REGISTRATION = "INITIAL_REGISTRATION"
    EXISTING_ACCOUNT = "EXISTING_ACCOUNT"


class AccessStatus(enum.StrEnum):
    SCHEDULED = "SCHEDULED"
    ACTIVE = "ACTIVE"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class EntitlementType(enum.StrEnum):
    PLATFORM_ACCESS = "PLATFORM_ACCESS"
    INTERVIEW_ACCESS = "INTERVIEW_ACCESS"
    REPORT_ACCESS = "REPORT_ACCESS"


class ScheduleType(enum.StrEnum):
    CLASS = "CLASS"
    PRACTICE = "PRACTICE"
    ASSESSMENT = "ASSESSMENT"


class ScheduleStatus(enum.StrEnum):
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class AttendanceStatus(enum.StrEnum):
    EXPECTED = "EXPECTED"
    PRESENT = "PRESENT"
    LATE = "LATE"
    ABSENT = "ABSENT"
    EXCUSED = "EXCUSED"


class JobTargetStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class ConfigurationScope(enum.StrEnum):
    GLOBAL = "GLOBAL"
    INSTITUTION = "INSTITUTION"
    SESSION = "SESSION"


class ConfigurationStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class DifficultyLevel(enum.StrEnum):
    BEGINNER = "BEGINNER"
    EASY = "EASY"
    MEDIUM = "MEDIUM"
    HARD = "HARD"
    EXPERT = "EXPERT"


class QuestionStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    RETIRED = "RETIRED"


class QuestionType(enum.StrEnum):
    FUNDAMENTAL = "FUNDAMENTAL"
    SCENARIO = "SCENARIO"
    DEBUGGING = "DEBUGGING"
    TRADE_OFF = "TRADE_OFF"
    CODING = "CODING"
    SYSTEM_DESIGN = "SYSTEM_DESIGN"
    BEHAVIOURAL = "BEHAVIOURAL"
    INTRODUCTION = "INTRODUCTION"
    PROJECT = "PROJECT"
    EXPERIENCE = "EXPERIENCE"


class BankStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class CreditBatchSource(enum.StrEnum):
    INITIAL_ALLOWANCE = "INITIAL_ALLOWANCE"
    TRAINER_GRANT = "TRAINER_GRANT"
    SUPER_ADMIN_GRANT = "SUPER_ADMIN_GRANT"
    GROUP_GRANT = "GROUP_GRANT"
    TRANSFER_ADJUSTMENT = "TRANSFER_ADJUSTMENT"


class CreditBatchStatus(enum.StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    PARTIALLY_FAILED = "PARTIALLY_FAILED"
    FAILED = "FAILED"


class CreditTransactionType(enum.StrEnum):
    INITIAL_GRANT = "INITIAL_GRANT"
    GRANT = "GRANT"
    INTERVIEW_DEBIT = "INTERVIEW_DEBIT"
    PLATFORM_FAILURE_REFUND = "PLATFORM_FAILURE_REFUND"
    MANUAL_ADJUSTMENT = "MANUAL_ADJUSTMENT"
    TRANSFER_ADJUSTMENT = "TRANSFER_ADJUSTMENT"
    REVERSAL = "REVERSAL"


class CreditRequestStatus(enum.StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class AssignmentStatus(enum.StrEnum):
    ASSIGNED = "ASSIGNED"
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class FundingSource(enum.StrEnum):
    SELF_SERVICE = "SELF_SERVICE"
    INSTITUTION = "INSTITUTION"


class AttemptStatus(enum.StrEnum):
    CREATED = "CREATED"
    READY = "READY"
    IN_PROGRESS = "IN_PROGRESS"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class FailureCategory(enum.StrEnum):
    PLATFORM_INTERNAL = "PLATFORM_INTERNAL"
    LLM_PROVIDER = "LLM_PROVIDER"
    TRANSCRIPTION_PROVIDER = "TRANSCRIPTION_PROVIDER"
    CODING_PROVIDER = "CODING_PROVIDER"
    STUDENT_NETWORK = "STUDENT_NETWORK"
    CANDIDATE_ABANDONMENT = "CANDIDATE_ABANDONMENT"
    UNKNOWN = "UNKNOWN"


class InterviewQuestionSource(enum.StrEnum):
    QUESTION_BANK = "QUESTION_BANK"
    AI_GENERATED = "AI_GENERATED"
    SYSTEM_GENERATED = "SYSTEM_GENERATED"


class InterviewQuestionStatus(enum.StrEnum):
    PLANNED = "PLANNED"
    DELIVERED = "DELIVERED"
    ANSWERED = "ANSWERED"
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"


class ResponseInputMode(enum.StrEnum):
    TEXT = "TEXT"
    VOICE = "VOICE"


class InterviewEventCategory(enum.StrEnum):
    WORKFLOW = "WORKFLOW"
    INTEGRITY = "INTEGRITY"
    CONVERSATION = "CONVERSATION"
    SYSTEM = "SYSTEM"


class PromptStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class LLMOperationType(enum.StrEnum):
    RESUME_EXTRACTION = "RESUME_EXTRACTION"
    JOB_DESCRIPTION_ANALYSIS = "JOB_DESCRIPTION_ANALYSIS"
    INTERVIEW_PLAN = "INTERVIEW_PLAN"
    INTERVIEW_TURN = "INTERVIEW_TURN"
    FOLLOW_UP = "FOLLOW_UP"
    EVALUATION = "EVALUATION"
    RECOMMENDATION = "RECOMMENDATION"
    REPORT_GENERATION = "REPORT_GENERATION"


class AsyncStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class LLMProvider(enum.StrEnum):
    DEEPSEEK = "DEEPSEEK"
    OPENAI = "OPENAI"
    ANTHROPIC = "ANTHROPIC"
    OTHER = "OTHER"


class TranscriptionProvider(enum.StrEnum):
    WHISPER = "WHISPER"
    OTHER = "OTHER"


class TranscriptionStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class ResumeExtractionStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class CodingSubmissionStatus(enum.StrEnum):
    CREATED = "CREATED"
    SUBMITTED = "SUBMITTED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class CodingExecutionStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    ACCEPTED = "ACCEPTED"
    WRONG_ANSWER = "WRONG_ANSWER"
    COMPILE_ERROR = "COMPILE_ERROR"
    RUNTIME_ERROR = "RUNTIME_ERROR"
    TIME_LIMIT_EXCEEDED = "TIME_LIMIT_EXCEEDED"
    MEMORY_LIMIT_EXCEEDED = "MEMORY_LIMIT_EXCEEDED"
    SYSTEM_ERROR = "SYSTEM_ERROR"


class CodingEventStatus(enum.StrEnum):
    RECEIVED = "RECEIVED"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"
    IGNORED = "IGNORED"


class RubricStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class EvaluationType(enum.StrEnum):
    TECHNICAL = "TECHNICAL"
    COMMUNICATION = "COMMUNICATION"
    BEHAVIOURAL = "BEHAVIOURAL"


class EvaluationStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    FAILED = "FAILED"


class EvidenceType(enum.StrEnum):
    CANDIDATE_RESPONSE = "CANDIDATE_RESPONSE"
    TRANSCRIPT_SEGMENT = "TRANSCRIPT_SEGMENT"
    CODING_EXECUTION = "CODING_EXECUTION"
    INTERVIEW_EVENT = "INTERVIEW_EVENT"
    FILE_ARTIFACT = "FILE_ARTIFACT"


class RecommendationStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    ACCEPTED = "ACCEPTED"
    DISMISSED = "DISMISSED"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"


class ResourceType(enum.StrEnum):
    ARTICLE = "ARTICLE"
    VIDEO = "VIDEO"
    COURSE = "COURSE"
    DOCUMENTATION = "DOCUMENTATION"
    PRACTICE = "PRACTICE"
    OTHER = "OTHER"


class ReportStatus(enum.StrEnum):
    PENDING = "PENDING"
    GENERATING = "GENERATING"
    READY = "READY"
    FAILED = "FAILED"
    ARCHIVED = "ARCHIVED"


class ReportSnapshotStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    FINAL = "FINAL"
    SUPERSEDED = "SUPERSEDED"


class ExportFormat(enum.StrEnum):
    XLSX = "XLSX"
    PDF = "PDF"


class ExportScope(enum.StrEnum):
    INDIVIDUAL = "INDIVIDUAL"
    GROUP = "GROUP"
    INSTITUTION = "INSTITUTION"


class ExportStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    GENERATING = "GENERATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class ConsentStatus(enum.StrEnum):
    GRANTED = "GRANTED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


class ImportStatus(enum.StrEnum):
    UPLOADED = "UPLOADED"
    VALIDATING = "VALIDATING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    PARTIALLY_FAILED = "PARTIALLY_FAILED"
    FAILED = "FAILED"


class TransferStatus(enum.StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class FileScanStatus(enum.StrEnum):
    PENDING = "PENDING"
    CLEAN = "CLEAN"
    QUARANTINED = "QUARANTINED"
    FAILED = "FAILED"


class QuestionRelevance(enum.StrEnum):
    PRIMARY = "PRIMARY"
    SECONDARY = "SECONDARY"
    CONTEXTUAL = "CONTEXTUAL"


class SessionStatus(enum.StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    ARCHIVED = "ARCHIVED"
    CANCELLED = "CANCELLED"


class GroupStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"


class MembershipSource(enum.StrEnum):
    REGISTRATION = "REGISTRATION"
    APPROVED_TRANSFER = "APPROVED_TRANSFER"
    SUPER_ADMIN_ADJUSTMENT = "SUPER_ADMIN_ADJUSTMENT"


class QuestionBankScope(enum.StrEnum):
    GLOBAL = "GLOBAL"
    INSTITUTION = "INSTITUTION"


class ConsentScope(enum.StrEnum):
    VIEW = "VIEW"
    VIEW_AND_EXPORT = "VIEW_AND_EXPORT"


class TrainerScopeType(enum.StrEnum):
    INSTITUTION = "INSTITUTION"
    SESSION = "SESSION"
    GROUP = "GROUP"


class TrainerScopeRole(enum.StrEnum):
    INSTITUTION_MEMBER = "INSTITUTION_MEMBER"
    VIEW = "VIEW"
    MANAGE = "MANAGE"
    OWNER = "OWNER"
    LEAD = "LEAD"
    SUPPORTING = "SUPPORTING"
    OBSERVER = "OBSERVER"


class QuestionClassificationType(enum.StrEnum):
    COMPETENCY = "COMPETENCY"
    TECHNOLOGY = "TECHNOLOGY"
