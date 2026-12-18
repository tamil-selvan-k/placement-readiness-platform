"""Pydantic schemas for institution endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class InstitutionCreate(BaseModel):
    name: str
    slug: str
    institution_type: str | None = None


class InstitutionPatch(BaseModel):
    name: str | None = None
    institution_status: str | None = None
    institution_type: str | None = None


class InstitutionResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    institution_type: str | None
    institution_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MembershipResponse(BaseModel):
    id: uuid.UUID
    student_profile_id: uuid.UUID
    institution_id: uuid.UUID
    student_number: str | None
    starts_at: datetime
    ends_at: datetime | None
    membership_status: str
    membership_source: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TransferCreate(BaseModel):
    target_institution_id: uuid.UUID
    reason: str


class TransferPatch(BaseModel):
    transfer_status: str  # APPROVED or REJECTED
    decision_note: str | None = None


class TransferResponse(BaseModel):
    id: uuid.UUID
    from_membership_id: uuid.UUID
    target_institution_id: uuid.UUID
    reason: str
    transfer_status: str
    submitted_at: datetime
    reviewed_at: datetime | None
    decision_note: str | None
    resulting_membership_id: uuid.UUID | None
    updated_at: datetime

    model_config = {"from_attributes": True}


class ScopeGrantCreate(BaseModel):
    scope_type: str  # INSTITUTION | SESSION | GROUP
    institution_id: uuid.UUID | None = None
    training_session_id: uuid.UUID | None = None
    student_group_id: uuid.UUID | None = None
    scope_role: str
    staff_number: str | None = None


class ScopeGrantResponse(BaseModel):
    id: uuid.UUID
    trainer_profile_id: uuid.UUID
    scope_type: str
    institution_id: uuid.UUID | None
    training_session_id: uuid.UUID | None
    student_group_id: uuid.UUID | None
    scope_role: str
    grant_status: str
    starts_at: datetime
    ends_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
