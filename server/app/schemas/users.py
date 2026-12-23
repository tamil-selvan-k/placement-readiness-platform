"""Pydantic schemas for user and profile endpoints."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class UserMeResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    account_status: str
    roles: list[str]
    institution_id: uuid.UUID | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PatchUserMeRequest(BaseModel):
    display_name: str | None = None
    phone_number: str | None = None


class UserStatusPatch(BaseModel):
    account_status: str


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    account_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class StudentProfileResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    phone_number: str | None
    profile_status: str
    resume_file_asset_id: uuid.UUID | None = None
    resume_extraction_status: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TrainerProfileResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    phone_number: str | None
    profile_status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
