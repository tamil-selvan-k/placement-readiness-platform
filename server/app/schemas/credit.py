"""Pydantic request/response schemas for credit management (Phase 5)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

# ----- Wallet -----


class WalletResponse(BaseModel):
    id: uuid.UUID
    student_profile_id: uuid.UUID
    balance_credits: int
    ledger_version: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ----- Credit Transaction -----


class TransactionResponse(BaseModel):
    id: uuid.UUID
    wallet_id: uuid.UUID
    allocation_batch_id: uuid.UUID | None = None
    credit_request_id: uuid.UUID | None = None
    interview_attempt_id: uuid.UUID | None = None
    reversal_of_transaction_id: uuid.UUID | None = None
    transaction_type: str
    credit_delta: int
    balance_after: int
    originating_institution_id: uuid.UUID | None = None
    idempotency_key: str
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PaginatedTransactionsResponse(BaseModel):
    items: list[TransactionResponse]
    total: int
    offset: int
    limit: int


# ----- Credit Request -----


class CreditRequestCreate(BaseModel):
    amount: int = Field(..., gt=0, le=100)
    reason: str = Field(..., min_length=1, max_length=2000)
    idempotency_key: str = Field(..., min_length=1, max_length=160)


class CreditRequestResponse(BaseModel):
    id: uuid.UUID
    student_institution_membership_id: uuid.UUID
    requested_credits: int
    reason: str | None = None
    request_status: str
    reviewed_by_trainer_id: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    decision_note: str | None = None
    idempotency_key: str
    submitted_at: datetime

    model_config = {"from_attributes": True}


class CreditRequestDecision(BaseModel):
    action: str = Field(..., pattern="^(APPROVED|REJECTED)$")
    decision_note: str | None = None


# ----- Credit Allocation Batch -----


class CreditAllocateRequest(BaseModel):
    """Allocate credits to a student or a group."""
    student_profile_id: uuid.UUID | None = None
    student_group_id: uuid.UUID | None = None
    credits_per_student: int = Field(..., gt=0, le=1000)
    idempotency_key: str = Field(..., min_length=1, max_length=160)


class BatchResponse(BaseModel):
    id: uuid.UUID
    target_institution_id: uuid.UUID | None = None
    target_student_profile_id: uuid.UUID | None = None
    student_group_id: uuid.UUID | None = None
    batch_source: str
    allocated_by_user_id: uuid.UUID
    credits_per_student: int
    target_count: int
    batch_status: str
    idempotency_key: str
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


# ----- Credit Policy -----


class CreditPolicyCreate(BaseModel):
    initial_self_service_credits: int = Field(..., gt=0, le=100)
    effective_from: datetime
    effective_until: datetime | None = None
    change_reason: str | None = None


class CreditPolicyResponse(BaseModel):
    id: uuid.UUID
    version_number: int
    initial_self_service_credits: int
    effective_from: datetime
    effective_until: datetime | None = None
    created_by_user_id: uuid.UUID
    change_reason: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ----- Usage Stats -----


class UsageStatsResponse(BaseModel):
    total_credits_granted: int
    total_credits_debited: int
    total_credits_refunded: int
    active_wallets: int
