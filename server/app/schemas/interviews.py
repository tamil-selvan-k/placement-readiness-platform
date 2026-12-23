"""Pydantic request/response schemas for Phase 7 — Interview Orchestration Core."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 7.1  Interview assignments
# ---------------------------------------------------------------------------


class AssignmentCreate(BaseModel):
    session_enrollment_id: uuid.UUID
    student_profile_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None
    configuration_overrides: dict[str, Any] | None = None
    scheduled_start_at: datetime | None = None
    scheduled_end_at: datetime | None = None
    available_until: datetime | None = None
    idempotency_key: str = Field(..., min_length=1, max_length=160)


class AssignmentStatusPatch(BaseModel):
    assignment_status: str


class AssignmentResponse(BaseModel):
    id: uuid.UUID
    session_enrollment_id: uuid.UUID
    student_profile_id: uuid.UUID
    group_membership_id: uuid.UUID | None = None
    assigned_by_trainer_id: uuid.UUID
    configuration_overrides: dict[str, Any] | None = None
    assignment_status: str
    scheduled_start_at: datetime | None = None
    scheduled_end_at: datetime | None = None
    available_until: datetime | None = None
    idempotency_key: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 7.2  Interview attempt creation
# ---------------------------------------------------------------------------


class InterviewStartRequest(BaseModel):
    interview_assignment_id: uuid.UUID | None = None
    student_job_target_id: uuid.UUID | None = None
    configuration_scope: str = Field(default="GLOBAL")
    training_session_id: uuid.UUID | None = None


class InterviewStartResponse(BaseModel):
    attempt_id: uuid.UUID
    attempt_status: str
    current_section: str
    current_sequence: int
    plan_sections: list[str]
    created_at: datetime


# ---------------------------------------------------------------------------
# 7.3  Attempt state
# ---------------------------------------------------------------------------


class AttemptStatusPatch(BaseModel):
    attempt_status: str
    failure_category: str | None = None


class AttemptResponse(BaseModel):
    id: uuid.UUID
    student_profile_id: uuid.UUID
    interview_assignment_id: uuid.UUID | None = None
    student_job_target_id: uuid.UUID | None = None
    interview_configuration_id: uuid.UUID
    funding_source: str
    attempt_number: int
    attempt_status: str
    started_at: datetime | None = None
    first_question_delivered_at: datetime | None = None
    completed_at: datetime | None = None
    failure_category: str | None = None
    plan_generated_at: datetime | None = None
    created_at: datetime
    report_status: str | None = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 7.5  Questions
# ---------------------------------------------------------------------------


class QuestionResponse(BaseModel):
    id: uuid.UUID
    interview_attempt_id: uuid.UUID
    question_id: uuid.UUID | None = None
    question_bank_id: uuid.UUID | None = None
    parent_interview_question_id: uuid.UUID | None = None
    source_type: str
    question_text_snapshot: str
    difficulty_level: str
    sequence_number: int
    follow_up_index: int
    is_mandatory: bool
    question_status: str
    delivered_at: datetime | None = None
    answered_at: datetime | None = None
    created_at: datetime
    section_code: str

    model_config = {"from_attributes": True}


class ResponseSubmit(BaseModel):
    input_mode: str = Field(..., pattern="^(TEXT|VOICE)$")
    response_text: str | None = Field(default=None, max_length=50_000)
    audio_asset_id: uuid.UUID | None = None
    response_language: str | None = Field(default=None, max_length=10)
    is_final: bool = True
    idempotency_key: str = Field(..., min_length=1, max_length=180)


class CandidateResponseResponse(BaseModel):
    id: uuid.UUID
    interview_question_id: uuid.UUID
    revision_number: int
    input_mode: str
    response_text: str | None = None
    audio_asset_id: uuid.UUID | None = None
    response_language: str | None = None
    is_final: bool
    idempotency_key: str
    submitted_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


class FollowUpRequest(BaseModel):
    response_summary: str | None = Field(None, max_length=50_000)


# ---------------------------------------------------------------------------
# 7.8  Interview events
# ---------------------------------------------------------------------------


class EventCreate(BaseModel):
    event_category: str
    event_type: str
    occurred_at: datetime
    idempotency_key: str | None = None
    event_metadata: dict[str, Any] | None = None


class EventResponse(BaseModel):
    id: uuid.UUID
    interview_attempt_id: uuid.UUID
    event_category: str
    event_type: str
    actor_user_id: uuid.UUID | None = None
    occurred_at: datetime
    idempotency_key: str | None = None
    event_metadata: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
