"""Institution, membership, transfer, and trainer scope grant endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user, require_role
from app.models.identity import TrainerProfile
from app.schemas.institutions import (
    InstitutionCreate,
    InstitutionPatch,
    InstitutionResponse,
    MembershipResponse,
    ScopeGrantCreate,
    ScopeGrantResponse,
    TransferCreate,
    TransferPatch,
    TransferResponse,
)
from app.services.institutions import (
    create_institution,
    create_transfer_request,
    get_institution,
    grant_trainer_scope,
    list_institutions,
    list_trainer_scopes,
    list_transfer_requests,
    patch_institution,
    review_transfer_request,
    revoke_trainer_scope,
)
from app.services.users import get_student_profile

router = APIRouter(tags=["institutions"])


# ----- Institutions -----


@router.post("/institutions", response_model=InstitutionResponse, status_code=201)
async def create(
    data: InstitutionCreate,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    return await create_institution(db, data)


@router.get("/institutions", response_model=list[InstitutionResponse])
async def list_all(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    return await list_institutions(db, limit=limit, offset=offset)


@router.get("/institutions/{institution_id}", response_model=InstitutionResponse)
async def get_one(
    institution_id: uuid.UUID,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    return await get_institution(db, institution_id)


@router.patch("/institutions/{institution_id}", response_model=InstitutionResponse)
async def update(
    institution_id: uuid.UUID,
    data: InstitutionPatch,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    return await patch_institution(db, institution_id, data)


# ----- Memberships -----


@router.get("/memberships/me", response_model=MembershipResponse | None)
async def get_my_membership(
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get the current student's active institution membership."""
    from app.services.institutions import get_active_membership

    sp = await get_student_profile(db, current_user.id)
    return await get_active_membership(db, sp.id)


# ----- Transfers -----


@router.post("/transfers", response_model=TransferResponse, status_code=201)
async def submit_transfer(
    data: TransferCreate,
    current_user: Any = Depends(require_active_user),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Student submits an institution transfer request."""
    sp = await get_student_profile(db, current_user.id)
    return await create_transfer_request(db, sp.id, data)


@router.get("/transfers", response_model=list[TransferResponse])
async def list_transfers(
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List all transfer requests (Super Admin only)."""
    return await list_transfer_requests(db)


@router.patch("/transfers/{transfer_id}", response_model=TransferResponse)
async def review_transfer(
    transfer_id: uuid.UUID,
    data: TransferPatch,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Approve or reject a transfer request (Super Admin only)."""
    return await review_transfer_request(db, transfer_id, current_user.id, data)


# ----- Trainer scope grants -----


@router.post(
    "/trainers/{trainer_user_id}/scopes",
    response_model=ScopeGrantResponse,
    status_code=201,
)
async def grant_scope(
    trainer_user_id: uuid.UUID,
    data: ScopeGrantCreate,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Grant a scope to a trainer (Super Admin only)."""
    # Resolve trainer_profile from user_id
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == trainer_user_id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        from app.exceptions import NotFoundError

        raise NotFoundError("TrainerProfile", str(trainer_user_id))
    return await grant_trainer_scope(db, tp.id, current_user.id, data)


@router.get(
    "/trainers/{trainer_user_id}/scopes",
    response_model=list[ScopeGrantResponse],
)
async def list_scopes(
    trainer_user_id: uuid.UUID,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """List active scope grants for a trainer (Super Admin only)."""
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == trainer_user_id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        from app.exceptions import NotFoundError

        raise NotFoundError("TrainerProfile", str(trainer_user_id))
    return await list_trainer_scopes(db, tp.id)


@router.delete("/trainers/{trainer_user_id}/scopes/{scope_id}", status_code=200)
async def revoke_scope(
    trainer_user_id: uuid.UUID,
    scope_id: uuid.UUID,
    current_user: Any = Depends(require_role("SUPER_ADMIN")),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Revoke a trainer scope grant (Super Admin only)."""
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == trainer_user_id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        from app.exceptions import NotFoundError

        raise NotFoundError("TrainerProfile", str(trainer_user_id))
    grant = await revoke_trainer_scope(db, tp.id, scope_id)
    return {"id": str(grant.id), "grant_status": grant.grant_status.value}
