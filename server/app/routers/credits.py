"""Credit management endpoints (Phase 5)."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user, require_role
from app.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.enums import (
    CreditRequestStatus,
    MembershipStatus,
    UserRoleCode,
)
from app.models.identity import StudentProfile, TrainerProfile, UserRole
from app.models.institution import StudentInstitutionMembership, TrainerScopeGrant
from app.schemas.credit import (
    BatchResponse,
    CreditAllocateRequest,
    CreditPolicyCreate,
    CreditPolicyResponse,
    CreditRequestCreate,
    CreditRequestDecision,
    CreditRequestResponse,
    PaginatedTransactionsResponse,
    TransactionResponse,
    UsageStatsResponse,
    WalletResponse,
)
from app.services.credit import (
    allocate_credits,
    create_credit_policy,
    create_credit_request,
    get_active_policy,
    get_usage_stats,
    get_wallet_with_transactions,
    list_credit_requests,
    list_transactions,
    review_credit_request,
)

router = APIRouter(prefix="/credits", tags=["credits"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_student_profile(db: AsyncSession, user_id: uuid.UUID) -> StudentProfile:
    """Resolve the StudentProfile for the current user."""
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    sp = result.scalar_one_or_none()
    if sp is None:
        raise NotFoundError("StudentProfile", str(user_id))
    return sp


async def _get_student_institution_id(
    db: AsyncSession, student_profile_id: uuid.UUID
) -> uuid.UUID:
    """Get the institution_id for a student's active membership."""
    result = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == student_profile_id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    mem = result.scalar_one_or_none()
    if mem is None:
        raise ValidationError("No active institution membership found for student")
    return mem.institution_id


async def _resolve_trainer_and_institution(
    db: AsyncSession, current_user: Any, institution_id: uuid.UUID | None = None
) -> tuple[TrainerProfile | None, uuid.UUID]:
    """Resolve trainer profile and institution. Super Admin bypasses scope check."""
    role_result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == current_user.id,
            UserRole.revoked_at.is_(None),
        )
    )
    roles = {r.role_code for r in role_result.scalars().all()}

    if UserRoleCode.SUPER_ADMIN in roles:
        if institution_id is None:
            raise ValidationError("institution_id required for Super Admin")
        return None, institution_id

    # Regular trainer
    tp_result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == current_user.id)
    )
    tp = tp_result.scalar_one_or_none()
    if tp is None:
        raise ForbiddenError("No trainer profile found")

    # Resolve institution from scope grant
    grant_result = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.trainer_profile_id == tp.id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
            TrainerScopeGrant.institution_id.isnot(None),
        )
        .limit(1)
    )
    grant = grant_result.scalar_one_or_none()
    if grant is None:
        raise ForbiddenError("No active institution scope grant")

    resolved_inst_id: uuid.UUID = grant.institution_id  # type: ignore[assignment]
    if institution_id is not None and institution_id != resolved_inst_id:
        raise ForbiddenError("No scope grant for this institution")

    return tp, resolved_inst_id


# ---------------------------------------------------------------------------
# 5.3  Credit request workflow
# ---------------------------------------------------------------------------


@router.post("/request", response_model=CreditRequestResponse, status_code=201)
async def submit_credit_request(
    data: CreditRequestCreate,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Student submits a credit request."""
    sp = await _get_student_profile(db, current_user.id)
    inst_id = await _get_student_institution_id(db, sp.id)
    result = await create_credit_request(
        db, sp.id, inst_id, data.amount, data.reason, data.idempotency_key
    )
    await db.commit()
    return result


@router.get("/requests", response_model=list[CreditRequestResponse])
async def list_requests(
    institution_id: uuid.UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Trainer views pending credit requests (scoped to their institution)."""
    _, resolved_inst_id = await _resolve_trainer_and_institution(
        db, current_user, institution_id
    )
    req_status = CreditRequestStatus(status) if status else None
    return await list_credit_requests(
        db, resolved_inst_id, status=req_status, limit=limit, offset=offset
    )


@router.patch("/requests/{request_id}", response_model=CreditRequestResponse)
async def review_request(
    request_id: uuid.UUID,
    data: CreditRequestDecision,
    institution_id: uuid.UUID | None = Query(default=None),
    current_user: Any = Depends(require_role("ADMIN", "SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Trainer approves or rejects a credit request."""
    tp, resolved_inst_id = await _resolve_trainer_and_institution(
        db, current_user, institution_id=institution_id
    )
    trainer_profile_id = tp.id if tp else None
    result = await review_credit_request(
        db,
        request_id,
        resolved_inst_id,
        trainer_profile_id,
        data.action,
        data.decision_note,
        reviewer_user_id=current_user.id,
    )
    await db.commit()
    return result


# ---------------------------------------------------------------------------
# 5.4  Credit allocation batches
# ---------------------------------------------------------------------------


@router.post("/allocate", response_model=BatchResponse, status_code=201)
async def allocate(
    data: CreditAllocateRequest,
    institution_id: uuid.UUID | None = Query(default=None),
    current_user: Any = Depends(require_role("ADMIN", "SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Trainer/admin grants credits to individual student or entire group."""
    _, resolved_inst_id = await _resolve_trainer_and_institution(
        db, current_user, institution_id
    )
    batch = await allocate_credits(
        db,
        institution_id=resolved_inst_id,
        allocated_by_user_id=current_user.id,
        student_profile_id=data.student_profile_id,
        student_group_id=data.student_group_id,
        credits_per_student=data.credits_per_student,
        idempotency_key=data.idempotency_key,
    )
    await db.commit()
    return batch


# ---------------------------------------------------------------------------
# 5.5  Credit policy (Super Admin)
# ---------------------------------------------------------------------------


@router.post("/policy", response_model=CreditPolicyResponse, status_code=201)
async def create_policy(
    data: CreditPolicyCreate,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a new credit policy version (Super Admin only)."""
    policy = await create_credit_policy(
        db,
        created_by_user_id=current_user.id,
        initial_self_service_credits=data.initial_self_service_credits,
        effective_from=data.effective_from,
        effective_until=data.effective_until,
        change_reason=data.change_reason,
    )
    await db.commit()
    return policy


@router.get("/policy", response_model=CreditPolicyResponse)
async def get_policy(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get the active credit policy."""
    return await get_active_policy(db)


# ---------------------------------------------------------------------------
# 5.6  Credit endpoints
# ---------------------------------------------------------------------------


@router.get("/wallet", response_model=WalletResponse)
async def get_wallet(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Student views their credit wallet balance."""
    sp = await _get_student_profile(db, current_user.id)
    wallet, _txns = await get_wallet_with_transactions(db, sp.id, recent_limit=0)
    return wallet


@router.get("/transactions", response_model=PaginatedTransactionsResponse)
async def get_transactions(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Paginated transaction ledger for the current student."""
    sp = await _get_student_profile(db, current_user.id)
    wallet, _txns = await get_wallet_with_transactions(db, sp.id, recent_limit=0)
    items, total = await list_transactions(db, wallet.id, offset=offset, limit=limit)
    return PaginatedTransactionsResponse(
        items=[TransactionResponse.model_validate(t) for t in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/usage", response_model=UsageStatsResponse)
async def usage_stats(
    institution_id: uuid.UUID | None = Query(default=None),
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Trainer/admin usage statistics for an institution."""
    _, resolved_inst_id = await _resolve_trainer_and_institution(
        db, current_user, institution_id
    )
    stats = await get_usage_stats(db, resolved_inst_id)
    return UsageStatsResponse(**stats)
