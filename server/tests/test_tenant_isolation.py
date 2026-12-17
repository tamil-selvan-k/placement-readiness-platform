"""Tenant isolation verification tests (Phase 15.6).

These unit tests verify that tenant isolation is correctly enforced at the
service layer, without requiring a live PostgreSQL database.  The database
session is mocked using :mod:`unittest.mock`.

Scenarios covered:
1. Trainer A cannot read Trainer B's interview attempts (wrong institution).
2. Student from institution X cannot see institution Y's data.
3. Scope grant correctly restricts trainer access to authorised resources.
4. Super Admin bypasses the scope filter entirely.
5. ``get_attempt`` with institution_id raises NotFoundError for cross-tenant access.
6. ``require_scope`` dependency raises ForbiddenError when no matching grant exists.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_uuid() -> uuid.UUID:
    return uuid.uuid4()


def _make_attempt(
    attempt_id: uuid.UUID,
    student_profile_id: uuid.UUID,
    attempt_status: str = "COMPLETED",
) -> MagicMock:
    """Return a mock InterviewAttempt object."""
    attempt = MagicMock()
    attempt.id = attempt_id
    attempt.student_profile_id = student_profile_id
    attempt.attempt_status = attempt_status
    attempt.created_at = datetime.now(UTC)
    return attempt


def _make_student_profile(
    profile_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> MagicMock:
    profile = MagicMock()
    profile.id = profile_id
    profile.institution_id = institution_id
    return profile


def _make_trainer_profile(
    profile_id: uuid.UUID,
    institution_id: uuid.UUID,
) -> MagicMock:
    profile = MagicMock()
    profile.id = profile_id
    profile.institution_id = institution_id
    return profile


# ---------------------------------------------------------------------------
# 15.6.1 — Trainer A cannot read Trainer B's attempt (wrong institution)
# ---------------------------------------------------------------------------

class TestCrossTenantAttemptAccess:
    """get_attempt with institution_id filter must reject cross-institution access."""

    @pytest.mark.asyncio
    async def test_attempt_invisible_to_wrong_institution(self) -> None:
        """When no StudentInstitutionMembership row exists for the given institution,
        get_attempt should raise NotFoundError (the join returns nothing)."""
        from app.exceptions import NotFoundError
        from app.services.interviews import get_attempt

        attempt_id = _make_uuid()
        institution_a = _make_uuid()

        db = AsyncMock()
        # Simulate the query returning no rows (cross-institution attempt invisible)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        db.execute.return_value = mock_result

        with pytest.raises(NotFoundError):
            await get_attempt(db, attempt_id, institution_id=institution_a)

    @pytest.mark.asyncio
    async def test_attempt_visible_within_correct_institution(self) -> None:
        """When the StudentInstitutionMembership matches, get_attempt returns the attempt."""
        from app.services.interviews import get_attempt

        attempt_id = _make_uuid()
        student_id = _make_uuid()
        institution_a = _make_uuid()

        attempt = _make_attempt(attempt_id, student_id)

        db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = attempt
        db.execute.return_value = mock_result

        result = await get_attempt(db, attempt_id, institution_id=institution_a)
        assert result.id == attempt_id

    @pytest.mark.asyncio
    async def test_attempt_without_institution_scope_bypasses_check(self) -> None:
        """get_attempt with institution_id=None performs no tenant filter (Super Admin use)."""
        from app.services.interviews import get_attempt

        attempt_id = _make_uuid()
        student_id = _make_uuid()

        attempt = _make_attempt(attempt_id, student_id)

        db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = attempt
        db.execute.return_value = mock_result

        result = await get_attempt(db, attempt_id, institution_id=None)
        assert result.id == attempt_id
        # Only one query executed (no join with StudentInstitutionMembership)
        db.execute.assert_called_once()


# ---------------------------------------------------------------------------
# 15.6.2 — Student from institution X cannot see institution Y data
# ---------------------------------------------------------------------------

class TestStudentInstitutionIsolation:
    """Student-scoped service calls must be gated by their institution membership."""

    @pytest.mark.asyncio
    async def test_student_cannot_read_other_institution_attempt(self) -> None:
        """A student from institution X querying an attempt belonging to institution Y
        (a different student's membership) gets a NotFoundError."""
        from app.exceptions import NotFoundError
        from app.services.interviews import get_attempt

        attempt_id = _make_uuid()
        institution_y = _make_uuid()

        db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None  # no matching join
        db.execute.return_value = mock_result

        with pytest.raises(NotFoundError):
            await get_attempt(db, attempt_id, institution_id=institution_y)

    @pytest.mark.asyncio
    async def test_student_can_read_own_attempt(self) -> None:
        """A student can read their own attempt when institution_id matches."""
        from app.services.interviews import get_attempt

        attempt_id = _make_uuid()
        student_id = _make_uuid()
        institution_x = _make_uuid()

        attempt = _make_attempt(attempt_id, student_id)
        db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = attempt
        db.execute.return_value = mock_result

        result = await get_attempt(db, attempt_id, institution_id=institution_x)
        assert result.id == attempt_id


# ---------------------------------------------------------------------------
# 15.6.3 — Scope grant restricts trainer access
# ---------------------------------------------------------------------------

class TestTrainerScopeGrant:
    """require_scope dependency must raise ForbiddenError when no matching grant."""

    @pytest.mark.asyncio
    async def test_trainer_without_scope_grant_is_forbidden(self) -> None:
        """When a trainer has no active scope grant for the requested entity,
        require_scope raises ForbiddenError."""
        from app.dependencies import require_scope
        from app.exceptions import ForbiddenError

        trainer_user_id = _make_uuid()
        session_id = _make_uuid()

        # Build the dependency check closure
        check_fn = require_scope("SESSION", session_id)

        # Mock current_user
        mock_user = MagicMock()
        mock_user.id = trainer_user_id

        db = AsyncMock()

        # First execute: UserRole query — returns no SUPER_ADMIN roles
        mock_role_result = MagicMock()
        mock_role_result.scalars.return_value.all.return_value = []

        # Second execute: TrainerProfile query — returns a profile
        mock_trainer_profile = MagicMock()
        mock_trainer_profile.id = _make_uuid()
        mock_tp_result = MagicMock()
        mock_tp_result.scalar_one_or_none.return_value = mock_trainer_profile

        # Third execute: TrainerScopeGrant query — returns no grant
        mock_grant_result = MagicMock()
        mock_grant_result.scalar_one_or_none.return_value = None

        db.execute.side_effect = [mock_role_result, mock_tp_result, mock_grant_result]

        with pytest.raises(ForbiddenError, match="scope grant"):
            await check_fn(current_user=mock_user, db=db)

    @pytest.mark.asyncio
    async def test_trainer_with_valid_scope_grant_is_allowed(self) -> None:
        """A trainer with an active scope grant for the requested entity passes."""
        from app.dependencies import require_scope
        from app.models.enums import MembershipStatus, TrainerScopeType

        trainer_user_id = _make_uuid()
        session_id = _make_uuid()

        check_fn = require_scope("SESSION", session_id)

        mock_user = MagicMock()
        mock_user.id = trainer_user_id

        db = AsyncMock()

        # UserRole query: empty list (not super admin)
        mock_role_result = MagicMock()
        mock_role_result.scalars.return_value.all.return_value = []

        # TrainerProfile query
        mock_trainer_profile = MagicMock()
        mock_trainer_profile.id = _make_uuid()
        mock_tp_result = MagicMock()
        mock_tp_result.scalar_one_or_none.return_value = mock_trainer_profile

        # TrainerScopeGrant query: returns a valid grant
        mock_grant = MagicMock()
        mock_grant.scope_type = TrainerScopeType.SESSION
        mock_grant.grant_status = MembershipStatus.ACTIVE
        mock_grant_result = MagicMock()
        mock_grant_result.scalar_one_or_none.return_value = mock_grant

        db.execute.side_effect = [mock_role_result, mock_tp_result, mock_grant_result]

        result = await check_fn(current_user=mock_user, db=db)
        assert result == mock_user


# ---------------------------------------------------------------------------
# 15.6.4 — Super Admin bypasses scope filter
# ---------------------------------------------------------------------------

class TestSuperAdminBypass:
    """Super Admin must bypass scope grant checks entirely."""

    @pytest.mark.asyncio
    async def test_super_admin_bypasses_scope_check(self) -> None:
        """When the user has SUPER_ADMIN role, require_scope returns immediately
        without checking trainer_scope_grant."""
        from app.dependencies import require_scope
        from app.models.enums import UserRoleCode

        super_admin_id = _make_uuid()
        session_id = _make_uuid()

        check_fn = require_scope("SESSION", session_id)

        mock_user = MagicMock()
        mock_user.id = super_admin_id

        db = AsyncMock()

        # UserRole query: returns a SUPER_ADMIN role
        mock_sa_role = MagicMock()
        mock_sa_role.role_code = UserRoleCode.SUPER_ADMIN
        mock_role_result = MagicMock()
        mock_role_result.scalars.return_value.all.return_value = [mock_sa_role]

        db.execute.return_value = mock_role_result

        result = await check_fn(current_user=mock_user, db=db)
        assert result == mock_user
        # Should stop after the first execute (role check) and NOT query trainer profile
        db.execute.assert_called_once()


# ---------------------------------------------------------------------------
# 15.6.5 — AuditService never raises
# ---------------------------------------------------------------------------

class TestAuditServiceRobustness:
    """AuditService.record must silently swallow all errors."""

    @pytest.mark.asyncio
    async def test_audit_record_does_not_raise_on_db_error(self) -> None:
        """Even when db.flush() raises, AuditService.record completes silently."""
        from app.services.audit import AuditService

        db = AsyncMock()
        db.flush.side_effect = Exception("DB connection lost")

        # Must not raise
        await AuditService.record(
            db=db,
            actor_user_id=str(_make_uuid()),
            event_name="test.event",
            entity_type="test_entity",
        )

    @pytest.mark.asyncio
    async def test_audit_record_adds_entry_on_success(self) -> None:
        """When db operations succeed, an AuditLog instance is added."""
        from app.services.audit import AuditService

        db = AsyncMock()
        db.flush.return_value = None

        await AuditService.record(
            db=db,
            actor_user_id=str(_make_uuid()),
            event_name="interview.completed",
            entity_type="interview_attempt",
            entity_id=str(_make_uuid()),
            institution_id=str(_make_uuid()),
        )

        db.add.assert_called_once()
        db.flush.assert_called_once()


# ---------------------------------------------------------------------------
# 15.6.6 — OutboxPublisher never raises
# ---------------------------------------------------------------------------

class TestOutboxPublisherRobustness:
    """OutboxPublisher.publish must silently swallow all errors."""

    @pytest.mark.asyncio
    async def test_publish_does_not_raise_on_db_error(self) -> None:
        """Even when db.flush() raises, OutboxPublisher.publish completes silently."""
        from app.services.outbox import OutboxPublisher

        db = AsyncMock()
        db.flush.side_effect = RuntimeError("unexpected DB failure")

        await OutboxPublisher.publish(
            db=db,
            event_type="interview.completed",
            payload={"attempt_id": str(_make_uuid())},
        )

    @pytest.mark.asyncio
    async def test_publish_adds_outbox_event_on_success(self) -> None:
        """On success, an OutboxEvent row is added and flushed."""
        from app.services.outbox import OutboxPublisher

        db = AsyncMock()
        db.flush.return_value = None

        entity_id = str(_make_uuid())
        await OutboxPublisher.publish(
            db=db,
            event_type="interview.completed",
            payload={"attempt_id": entity_id},
            entity_id=entity_id,
            aggregate_type="interview_attempt",
        )

        db.add.assert_called_once()
        db.flush.assert_called_once()
