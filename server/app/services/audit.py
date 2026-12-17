"""Audit logging service — records every state-changing operation.

Usage::

    await AuditService.record(
        db=db,
        actor_user_id=current_user.id,
        event_name="interview.completed",
        entity_type="interview_attempt",
        entity_id=str(attempt.id),
        before={"status": "IN_PROGRESS"},
        after={"status": "COMPLETED"},
        institution_id=str(attempt.institution_id),
    )
"""

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)


class AuditService:
    """Write audit_log rows for every significant state change.

    All methods are designed to never raise — errors are logged and swallowed
    so that an audit failure never disrupts the main request flow.
    """

    @staticmethod
    async def record(
        db: AsyncSession,
        actor_user_id: str | None,
        event_name: str,
        entity_type: str,
        entity_id: str | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        institution_id: str | None = None,
        request_id: str | None = None,
        actor_ip: str | None = None,
    ) -> None:
        """Insert a single audit_log row.

        Never raises — logs the error and returns silently on failure.
        """
        try:
            from app.models.audit import AuditLog

            entry = AuditLog(
                actor_user_id=actor_user_id,
                institution_id=institution_id,
                event_name=event_name,
                entity_type=entity_type,
                entity_id=entity_id,
                request_id=request_id,
                before_values=before,
                after_values=after,
                metadata_=metadata,
                actor_ip=actor_ip,
                occurred_at=datetime.now(UTC),
            )
            db.add(entry)
            await db.flush()
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "AuditService.record failed — event=%s entity=%s/%s: %s",
                event_name,
                entity_type,
                entity_id,
                exc,
            )
