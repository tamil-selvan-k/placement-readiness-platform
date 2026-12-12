"""Student account entitlement service."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError, ValidationError
from app.models.enums import AccessStatus
from app.models.session import StudentAccountEntitlement
from app.schemas.sessions import EntitlementPatch


async def get_my_entitlements(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
) -> list[StudentAccountEntitlement]:
    """Get all entitlements for a student."""
    result = await db.execute(
        select(StudentAccountEntitlement)
        .where(StudentAccountEntitlement.student_profile_id == student_profile_id)
        .order_by(StudentAccountEntitlement.starts_at.desc())
    )
    return list(result.scalars().all())


async def patch_entitlement(
    db: AsyncSession,
    entitlement_id: uuid.UUID,
    student_profile_id: uuid.UUID,
    data: EntitlementPatch,
) -> StudentAccountEntitlement:
    """Admin: extend/reduce an entitlement (audit tracked)."""
    result = await db.execute(
        select(StudentAccountEntitlement).where(
            StudentAccountEntitlement.id == entitlement_id,
            StudentAccountEntitlement.student_profile_id == student_profile_id,
        )
    )
    ent = result.scalar_one_or_none()
    if ent is None:
        raise NotFoundError("Entitlement", str(entitlement_id))

    if data.ends_at is not None:
        ent.ends_at = data.ends_at
    if data.access_status is not None:
        try:
            ent.access_status = AccessStatus(data.access_status)
        except ValueError as err:
            raise ValidationError(f"Invalid access_status: {data.access_status}") from err

    await db.commit()
    await db.refresh(ent)
    return ent
