"""Pydantic schemas for session, group, key, enrollment, entitlement, schedule endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

# ----- Training sessions -----

class SessionCreate(BaseModel):
    institution_id: uuid.UUID
    name: str
    description: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    timezone: str = "Asia/Kolkata"


class SessionPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    session_status: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None


class SessionResponse(BaseModel):
    id: uuid.UUID
    institution_id: uuid.UUID
    name: str
    description: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    session_status: str
    timezone: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ----- Student groups -----

class GroupCreate(BaseModel):
    name: str
    description: str | None = None
    access_starts_at: datetime | None = None
    access_ends_at: datetime | None = None


class GroupPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    group_status: str | None = None
    access_starts_at: datetime | None = None
    access_ends_at: datetime | None = None


class GroupResponse(BaseModel):
    id: uuid.UUID
    training_session_id: uuid.UUID
    name: str
    description: str | None
    group_status: str
    access_starts_at: datetime | None
    access_ends_at: datetime | None
    access_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Temporary group keys -----

class GroupKeyCreate(BaseModel):
    key_label: str | None = None
    valid_hours: int = 72  # validity period in hours from now
    redemption_limit: int | None = None


class GroupKeyResponse(BaseModel):
    id: uuid.UUID
    student_group_id: uuid.UUID
    key_value: str  # plaintext, only returned on creation
    key_label: str | None
    valid_from: datetime
    expires_at: datetime
    redemption_limit: int | None
    redemption_count: int
    key_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class KeyRedeemRequest(BaseModel):
    key_value: str
    # Optional: new user registration data (if not logged in)
    email: str | None = None
    password: str | None = None
    display_name: str | None = None
    # Optional idempotency key — if provided, a duplicate redemption by the same
    # client returns the original result instead of raising ConflictError.
    # Must be ≤ 160 chars to match the DB column size (String(160)).
    idempotency_key: str | None = Field(default=None, max_length=160)


class KeyRedeemResponse(BaseModel):
    group_membership_id: uuid.UUID
    session_enrollment_id: uuid.UUID
    student_group_id: uuid.UUID
    training_session_id: uuid.UUID
    is_new_user: bool


# ----- Session enrollments -----

class EnrollmentResponse(BaseModel):
    id: uuid.UUID
    training_session_id: uuid.UUID
    student_institution_membership_id: uuid.UUID
    membership_status: str
    enrolled_at: datetime
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Student account entitlements -----

class EntitlementResponse(BaseModel):
    id: uuid.UUID
    student_profile_id: uuid.UUID
    entitlement_type: str
    starts_at: datetime
    ends_at: datetime | None
    access_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class EntitlementPatch(BaseModel):
    ends_at: datetime | None = None
    access_status: str | None = None


# ----- Session schedules -----

class ScheduleCreate(BaseModel):
    student_group_id: uuid.UUID | None = None
    title: str
    schedule_type: str
    starts_at: datetime
    ends_at: datetime


class ScheduleResponse(BaseModel):
    id: uuid.UUID
    training_session_id: uuid.UUID
    student_group_id: uuid.UUID | None
    title: str
    schedule_type: str
    starts_at: datetime
    ends_at: datetime
    schedule_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AttendanceMarkRequest(BaseModel):
    session_enrollment_id: uuid.UUID
    attendance_status: str
    notes: str | None = None


class AttendanceResponse(BaseModel):
    id: uuid.UUID
    session_schedule_id: uuid.UUID
    session_enrollment_id: uuid.UUID
    attendance_status: str
    marked_at: datetime | None
    notes: str | None

    model_config = {"from_attributes": True}


# ----- Student import -----

class ImportJobResponse(BaseModel):
    id: uuid.UUID
    training_session_id: uuid.UUID
    student_group_id: uuid.UUID | None
    import_status: str
    total_rows: int
    succeeded_rows: int
    failed_rows: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ImportPreviewRow(BaseModel):
    row_number: int
    email: str
    display_name: str
    is_valid: bool
    error: str | None = None


class ImportPreviewResponse(BaseModel):
    job_id: uuid.UUID
    total_rows: int
    valid_rows: int
    invalid_rows: int
    rows: list[ImportPreviewRow]


class GroupMembershipDeactivateResponse(BaseModel):
    group_membership_id: uuid.UUID
    membership_status: str
    left_at: datetime


class MyGroupMembershipResponse(BaseModel):
    id: uuid.UUID
    group_name: str
    session_name: str
    institution_name: str
    access_starts_at: datetime | None
    access_ends_at: datetime | None
    status: str
