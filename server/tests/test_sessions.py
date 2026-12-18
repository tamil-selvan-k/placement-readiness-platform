"""Tests for Phase 3 (institutions/transfers) and Phase 4 (sessions, groups, keys, schedules).

Covers P4.9 requirements:
- Group key redemption: new user path, existing user path, limit reached, expired key, duplicate
- 3-group membership limit
- Session schedule + attendance workflow
- Group membership deactivation with and without active interviews

Also covers Phase 3.7:
- Institution CRUD
- Institution transfer pre-approval guard (active attempts block approval)
- Trainer scope grant grant/revoke
"""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.enums import (
    AttemptStatus,
    GroupStatus,
    KeyStatus,
    MembershipStatus,
    SessionStatus,
    TransferStatus,
)

# ============================================================
# Shared helpers
# ============================================================


def _make_key(
    plain_hash: str,
    group_id: uuid.UUID | None = None,
    status: KeyStatus = KeyStatus.ACTIVE,
    redemption_limit: int | None = None,
    redemption_count: int = 0,
    expires_at: datetime | None = None,
) -> MagicMock:
    key = MagicMock()
    key.id = uuid.uuid4()
    key.key_hash = plain_hash
    key.student_group_id = group_id or uuid.uuid4()
    key.key_status = status
    key.redemption_limit = redemption_limit
    key.redemption_count = redemption_count
    key.expires_at = expires_at or (datetime.now(UTC) + timedelta(hours=24))
    return key


def _make_group(session_id: uuid.UUID | None = None) -> MagicMock:
    g = MagicMock()
    g.id = uuid.uuid4()
    g.training_session_id = session_id or uuid.uuid4()
    g.name = "Test Group"
    g.group_status = GroupStatus.ACTIVE
    g.access_starts_at = None
    g.access_ends_at = None
    g.created_at = datetime.now(UTC)
    return g


def _make_session(institution_id: uuid.UUID | None = None) -> MagicMock:
    s = MagicMock()
    s.id = uuid.uuid4()
    s.institution_id = institution_id or uuid.uuid4()
    s.name = "Test Session"
    s.session_status = SessionStatus.ACTIVE
    s.created_at = datetime.now(UTC)
    s.updated_at = datetime.now(UTC)
    return s


def _make_student_profile(user_id: uuid.UUID | None = None) -> MagicMock:
    sp = MagicMock()
    sp.id = uuid.uuid4()
    sp.user_id = user_id or uuid.uuid4()
    return sp


def _make_membership(
    student_profile_id: uuid.UUID | None = None,
    institution_id: uuid.UUID | None = None,
) -> MagicMock:
    mb = MagicMock()
    mb.id = uuid.uuid4()
    mb.student_profile_id = student_profile_id or uuid.uuid4()
    mb.institution_id = institution_id or uuid.uuid4()
    mb.membership_status = MembershipStatus.ACTIVE
    return mb


def _found(obj: object) -> MagicMock:
    """Return a result mock whose scalar_one_or_none returns obj."""
    r = MagicMock()
    r.scalar_one_or_none.return_value = obj
    return r


def _count(n: int) -> MagicMock:
    """Return a result mock whose scalar_one returns n."""
    r = MagicMock()
    r.scalar_one.return_value = n
    return r


def _scalars_all(items: list[object]) -> MagicMock:
    """Return a result mock whose scalars().all() returns items."""
    r = MagicMock()
    r.scalars.return_value.all.return_value = items
    return r


@pytest.fixture
def mock_db() -> AsyncMock:
    db = AsyncMock()
    db.commit = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.get = AsyncMock()
    return db


# ============================================================
# Phase 3 — Institutions
# ============================================================


@pytest.mark.asyncio
async def test_create_institution_success(mock_db: AsyncMock) -> None:
    """create_institution should commit and return the institution."""
    from app.schemas.institutions import InstitutionCreate
    from app.services.institutions import create_institution

    # No existing institution with that slug
    mock_db.execute = AsyncMock(return_value=_found(None))

    async def _refresh(obj: object) -> None:
        obj.id = uuid.uuid4()  # type: ignore[attr-defined]
        obj.created_at = datetime.now(UTC)  # type: ignore[attr-defined]
        obj.updated_at = datetime.now(UTC)  # type: ignore[attr-defined]

    mock_db.refresh = AsyncMock(side_effect=_refresh)

    data = InstitutionCreate(name="Test University", slug="test-uni")
    await create_institution(mock_db, data)
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_create_institution_duplicate_slug_raises(mock_db: AsyncMock) -> None:
    """create_institution should raise ConflictError for duplicate slug."""
    from app.exceptions import ConflictError
    from app.schemas.institutions import InstitutionCreate
    from app.services.institutions import create_institution

    existing = MagicMock()
    mock_db.execute = AsyncMock(return_value=_found(existing))

    data = InstitutionCreate(name="Another Uni", slug="test-uni")
    with pytest.raises(ConflictError):
        await create_institution(mock_db, data)


# ============================================================
# Phase 3.5 — Institution transfer pre-approval guard
# ============================================================


@pytest.mark.asyncio
async def test_transfer_approval_blocked_by_active_attempts(mock_db: AsyncMock) -> None:
    """Approving a transfer should raise ValidationError when student has active attempts."""
    from app.exceptions import ValidationError
    from app.schemas.institutions import TransferPatch
    from app.services.institutions import review_transfer_request

    transfer_id = uuid.uuid4()
    reviewer_id = uuid.uuid4()
    membership_id = uuid.uuid4()
    student_profile_id = uuid.uuid4()

    transfer = MagicMock()
    transfer.id = transfer_id
    transfer.from_membership_id = membership_id
    transfer.transfer_status = TransferStatus.PENDING

    from_mb = MagicMock()
    from_mb.student_profile_id = student_profile_id

    active_attempt = MagicMock()
    active_attempt.id = uuid.uuid4()

    mock_db.execute = AsyncMock(
        side_effect=[_found(transfer), _scalars_all([active_attempt])]
    )
    mock_db.get = AsyncMock(return_value=from_mb)

    data = TransferPatch(transfer_status="APPROVED", decision_note=None)
    with pytest.raises(ValidationError, match="active interview"):
        await review_transfer_request(mock_db, transfer_id, reviewer_id, data)


@pytest.mark.asyncio
async def test_transfer_approval_blocked_by_created_attempt(mock_db: AsyncMock) -> None:
    """Active status CREATED also blocks transfer approval."""
    from app.exceptions import ValidationError
    from app.schemas.institutions import TransferPatch
    from app.services.institutions import review_transfer_request

    transfer_id = uuid.uuid4()
    reviewer_id = uuid.uuid4()
    membership_id = uuid.uuid4()

    transfer = MagicMock()
    transfer.id = transfer_id
    transfer.from_membership_id = membership_id
    transfer.transfer_status = TransferStatus.PENDING

    from_mb = MagicMock()
    from_mb.student_profile_id = uuid.uuid4()

    created_attempt = MagicMock()
    created_attempt.id = uuid.uuid4()
    created_attempt.attempt_status = AttemptStatus.CREATED

    mock_db.execute = AsyncMock(
        side_effect=[_found(transfer), _scalars_all([created_attempt])]
    )
    mock_db.get = AsyncMock(return_value=from_mb)

    data = TransferPatch(transfer_status="APPROVED")
    with pytest.raises(ValidationError, match="active interview"):
        await review_transfer_request(mock_db, transfer_id, reviewer_id, data)


@pytest.mark.asyncio
async def test_transfer_rejection_does_not_check_attempts(mock_db: AsyncMock) -> None:
    """Rejecting a transfer should not check for active interview attempts."""
    from app.schemas.institutions import TransferPatch
    from app.services.institutions import review_transfer_request

    transfer_id = uuid.uuid4()
    reviewer_id = uuid.uuid4()

    transfer = MagicMock()
    transfer.id = transfer_id
    transfer.from_membership_id = uuid.uuid4()
    transfer.transfer_status = TransferStatus.PENDING
    transfer.reviewed_at = None
    transfer.decision_note = None
    transfer.updated_at = None

    mock_db.execute = AsyncMock(return_value=_found(transfer))
    mock_db.get = AsyncMock()  # should NOT be called for rejection

    data = TransferPatch(transfer_status="REJECTED", decision_note="Not approved")
    await review_transfer_request(mock_db, transfer_id, reviewer_id, data)

    # Rejection should not call db.get (no need to load from_mb)
    mock_db.get.assert_not_called()
    assert transfer.transfer_status == TransferStatus.REJECTED


@pytest.mark.asyncio
async def test_transfer_already_reviewed_raises(mock_db: AsyncMock) -> None:
    """Cannot review a transfer that is not PENDING."""
    from app.exceptions import ValidationError
    from app.schemas.institutions import TransferPatch
    from app.services.institutions import review_transfer_request

    transfer_id = uuid.uuid4()
    transfer = MagicMock()
    transfer.transfer_status = TransferStatus.APPROVED  # already done

    mock_db.execute = AsyncMock(return_value=_found(transfer))

    with pytest.raises(ValidationError, match="PENDING"):
        await review_transfer_request(
            mock_db, transfer_id, uuid.uuid4(), TransferPatch(transfer_status="REJECTED")
        )


# ============================================================
# Phase 4.2 — Student groups: unique name enforcement
# ============================================================


@pytest.mark.asyncio
async def test_create_group_duplicate_name_raises(mock_db: AsyncMock) -> None:
    """Creating a group with a name that already exists in the session should raise ConflictError."""
    from app.exceptions import ConflictError
    from app.schemas.sessions import GroupCreate
    from app.services.sessions import create_group

    session_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    session_obj = MagicMock()
    existing_group = MagicMock()

    # First execute: session found; second: existing group found (name conflict)
    mock_db.execute = AsyncMock(side_effect=[_found(session_obj), _found(existing_group)])

    data = GroupCreate(name="Duplicate Name")
    with pytest.raises(ConflictError, match="Duplicate Name"):
        await create_group(mock_db, session_id, institution_id, data)


@pytest.mark.asyncio
async def test_create_group_session_not_in_institution_raises(mock_db: AsyncMock) -> None:
    """Creating a group for a session that doesn't belong to the institution raises NotFoundError."""
    from app.exceptions import NotFoundError
    from app.schemas.sessions import GroupCreate
    from app.services.sessions import create_group

    session_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    mock_db.execute = AsyncMock(return_value=_found(None))  # session not found

    data = GroupCreate(name="New Group")
    with pytest.raises(NotFoundError):
        await create_group(mock_db, session_id, institution_id, data)


# ============================================================
# Phase 4.3 — Key redemption: error paths
# ============================================================


@pytest.mark.asyncio
async def test_redeem_key_not_found(mock_db: AsyncMock) -> None:
    """Key with unknown value → NotFoundError."""
    from app.exceptions import NotFoundError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import redeem_group_key

    mock_db.execute = AsyncMock(return_value=_found(None))

    req = KeyRedeemRequest(key_value="nonexistent-key-value")
    with pytest.raises(NotFoundError):
        await redeem_group_key(mock_db, req, None)


@pytest.mark.asyncio
async def test_redeem_key_expired(mock_db: AsyncMock) -> None:
    """Key with past expiry → ValidationError mentioning 'expired'."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-plain-key-expired"
    key = _make_key(
        plain_hash=_hash_key(plain),
        expires_at=datetime.now(UTC) - timedelta(hours=1),
    )
    mock_db.execute = AsyncMock(return_value=_found(key))

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ValidationError, match="expired"):
        await redeem_group_key(mock_db, req, None)


@pytest.mark.asyncio
async def test_redeem_key_revoked(mock_db: AsyncMock) -> None:
    """Revoked key → ValidationError."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-plain-key-revoked"
    key = _make_key(plain_hash=_hash_key(plain), status=KeyStatus.REVOKED)
    mock_db.execute = AsyncMock(return_value=_found(key))

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ValidationError, match="revoked"):
        await redeem_group_key(mock_db, req, None)


@pytest.mark.asyncio
async def test_redeem_key_exhausted_status(mock_db: AsyncMock) -> None:
    """Key with EXHAUSTED status → ValidationError."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-key-exhausted"
    key = _make_key(plain_hash=_hash_key(plain), status=KeyStatus.EXHAUSTED)
    mock_db.execute = AsyncMock(return_value=_found(key))

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ValidationError, match="limit"):
        await redeem_group_key(mock_db, req, None)


@pytest.mark.asyncio
async def test_redeem_key_limit_reached_at_count(mock_db: AsyncMock) -> None:
    """Key with redemption_count == redemption_limit → ValidationError."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-key-limit-5"
    key = _make_key(
        plain_hash=_hash_key(plain),
        redemption_limit=5,
        redemption_count=5,
    )
    mock_db.execute = AsyncMock(return_value=_found(key))

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ValidationError):
        await redeem_group_key(mock_db, req, None)


@pytest.mark.asyncio
async def test_redeem_key_new_user_missing_registration_data(mock_db: AsyncMock) -> None:
    """New-user redemption without email/password/display_name → ValidationError."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-key-new-user-no-data"
    group_id = uuid.uuid4()
    session_id = uuid.uuid4()
    inst_id = uuid.uuid4()

    key = _make_key(plain_hash=_hash_key(plain), group_id=group_id)
    group = _make_group(session_id=session_id)
    session = _make_session(institution_id=inst_id)

    mock_db.execute = AsyncMock(return_value=_found(key))
    mock_db.get = AsyncMock(side_effect=[group, session])

    req = KeyRedeemRequest(key_value=plain)  # no email/password/display_name
    with pytest.raises(ValidationError, match="email"):
        await redeem_group_key(mock_db, req, None)


@pytest.mark.asyncio
async def test_redeem_key_institution_conflict_raises(mock_db: AsyncMock) -> None:
    """Existing user at a different institution → ValidationError."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-key-inst-conflict"
    group_id = uuid.uuid4()
    session_id = uuid.uuid4()
    inst_a = uuid.uuid4()
    inst_b = uuid.uuid4()
    user_id = uuid.uuid4()

    key = _make_key(plain_hash=_hash_key(plain), group_id=group_id)
    group = _make_group(session_id=session_id)
    session = _make_session(institution_id=inst_a)  # group is in institution A

    sp = _make_student_profile(user_id=user_id)
    # Membership at institution B (different)
    mb = _make_membership(student_profile_id=sp.id, institution_id=inst_b)

    existing_user = MagicMock()
    existing_user.id = user_id

    mock_db.execute = AsyncMock(
        side_effect=[_found(key), _found(sp), _found(mb)]
    )
    mock_db.get = AsyncMock(side_effect=[group, session])

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ValidationError, match="institution"):
        await redeem_group_key(mock_db, req, existing_user)


@pytest.mark.asyncio
async def test_redeem_key_3group_limit_raises(mock_db: AsyncMock) -> None:
    """Existing user already in 3 active groups → ValidationError."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-key-3group-limit"
    group_id = uuid.uuid4()
    session_id = uuid.uuid4()
    inst_id = uuid.uuid4()
    user_id = uuid.uuid4()

    key = _make_key(plain_hash=_hash_key(plain), group_id=group_id)
    group = _make_group(session_id=session_id)
    session = _make_session(institution_id=inst_id)
    sp = _make_student_profile(user_id=user_id)
    # Same institution membership → no institution conflict
    mb = _make_membership(student_profile_id=sp.id, institution_id=inst_id)

    existing_user = MagicMock()
    existing_user.id = user_id

    mock_db.execute = AsyncMock(
        side_effect=[_found(key), _found(sp), _found(mb), _count(3)]
    )
    mock_db.get = AsyncMock(side_effect=[group, session])

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ValidationError, match="3"):
        await redeem_group_key(mock_db, req, existing_user)


@pytest.mark.asyncio
async def test_redeem_key_duplicate_group_membership_raises(mock_db: AsyncMock) -> None:
    """Existing user already in the target group → ConflictError."""
    from app.exceptions import ConflictError
    from app.schemas.sessions import KeyRedeemRequest
    from app.services.keys import _hash_key, redeem_group_key

    plain = "test-key-dup-group"
    group_id = uuid.uuid4()
    session_id = uuid.uuid4()
    inst_id = uuid.uuid4()
    user_id = uuid.uuid4()

    key = _make_key(plain_hash=_hash_key(plain), group_id=group_id)
    group = _make_group(session_id=session_id)
    session = _make_session(institution_id=inst_id)
    sp = _make_student_profile(user_id=user_id)
    mb = _make_membership(student_profile_id=sp.id, institution_id=inst_id)

    existing_user = MagicMock()
    existing_user.id = user_id

    # Duplicate group membership exists
    dup_gm = MagicMock()

    mock_db.execute = AsyncMock(
        side_effect=[
            _found(key),    # find key
            _found(sp),     # find student_profile
            _found(mb),     # get_active_membership
            _count(1),      # 3-group count (under limit)
            _found(dup_gm), # duplicate membership check → found
        ]
    )
    mock_db.get = AsyncMock(side_effect=[group, session])

    req = KeyRedeemRequest(key_value=plain)
    with pytest.raises(ConflictError, match="already"):
        await redeem_group_key(mock_db, req, existing_user)


# ============================================================
# Phase 4.6 — Session schedules & attendance
# ============================================================


@pytest.mark.asyncio
async def test_create_schedule_success(mock_db: AsyncMock) -> None:
    """create_schedule should add a schedule and commit."""
    from app.schemas.sessions import ScheduleCreate
    from app.services.schedules import create_schedule

    session_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    session_obj = MagicMock()
    mock_db.execute = AsyncMock(return_value=_found(session_obj))

    now = datetime.now(UTC)
    data = ScheduleCreate(
        title="Morning Class",
        schedule_type="CLASS",
        starts_at=now,
        ends_at=now + timedelta(hours=2),
    )

    async def _refresh(obj: object) -> None:
        obj.id = uuid.uuid4()  # type: ignore[attr-defined]

    mock_db.refresh = AsyncMock(side_effect=_refresh)

    await create_schedule(mock_db, session_id, institution_id, data)
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_create_schedule_invalid_session_raises(mock_db: AsyncMock) -> None:
    """create_schedule raises NotFoundError if session not found in institution."""
    from app.exceptions import NotFoundError
    from app.schemas.sessions import ScheduleCreate
    from app.services.schedules import create_schedule

    mock_db.execute = AsyncMock(return_value=_found(None))

    now = datetime.now(UTC)
    data = ScheduleCreate(
        title="Class",
        schedule_type="CLASS",
        starts_at=now,
        ends_at=now + timedelta(hours=1),
    )
    with pytest.raises(NotFoundError):
        await create_schedule(mock_db, uuid.uuid4(), uuid.uuid4(), data)


@pytest.mark.asyncio
async def test_create_schedule_invalid_type_raises(mock_db: AsyncMock) -> None:
    """create_schedule raises ValidationError for unknown schedule_type."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import ScheduleCreate
    from app.services.schedules import create_schedule

    session_obj = MagicMock()
    mock_db.execute = AsyncMock(return_value=_found(session_obj))

    now = datetime.now(UTC)
    data = ScheduleCreate(
        title="Class",
        schedule_type="INVALID_TYPE",  # not in ScheduleType enum
        starts_at=now,
        ends_at=now + timedelta(hours=1),
    )
    with pytest.raises(ValidationError, match="schedule_type"):
        await create_schedule(mock_db, uuid.uuid4(), uuid.uuid4(), data)


@pytest.mark.asyncio
async def test_mark_attendance_creates_new_record(mock_db: AsyncMock) -> None:
    """mark_attendance should create a new ScheduleAttendee when none exists."""
    from app.schemas.sessions import AttendanceMarkRequest
    from app.services.schedules import mark_attendance

    schedule_id = uuid.uuid4()
    enrollment_id = uuid.uuid4()
    marker_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    schedule_obj = MagicMock()

    # get_schedule call → schedule found; existing attendee check → None
    mock_db.execute = AsyncMock(
        side_effect=[_found(schedule_obj), _found(None)]
    )

    async def _refresh(obj: object) -> None:
        obj.id = uuid.uuid4()  # type: ignore[attr-defined]

    mock_db.refresh = AsyncMock(side_effect=_refresh)

    data = AttendanceMarkRequest(
        session_enrollment_id=enrollment_id,
        attendance_status="PRESENT",
    )
    await mark_attendance(mock_db, schedule_id, institution_id, marker_id, data)
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_mark_attendance_updates_existing_record(mock_db: AsyncMock) -> None:
    """mark_attendance should update an existing ScheduleAttendee, not add a new one."""
    from app.schemas.sessions import AttendanceMarkRequest
    from app.services.schedules import mark_attendance

    schedule_id = uuid.uuid4()
    enrollment_id = uuid.uuid4()
    marker_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    schedule_obj = MagicMock()
    existing_attendee = MagicMock()
    existing_attendee.attendance_status = "ABSENT"

    # get_schedule → found; existing attendee → found
    mock_db.execute = AsyncMock(
        side_effect=[_found(schedule_obj), _found(existing_attendee)]
    )

    async def _refresh(obj: object) -> None:
        pass

    mock_db.refresh = AsyncMock(side_effect=_refresh)

    data = AttendanceMarkRequest(
        session_enrollment_id=enrollment_id,
        attendance_status="PRESENT",
    )
    await mark_attendance(mock_db, schedule_id, institution_id, marker_id, data)

    # Should update, not add
    mock_db.add.assert_not_called()
    mock_db.commit.assert_called_once()
    assert existing_attendee.attendance_status == "PRESENT"


@pytest.mark.asyncio
async def test_mark_attendance_invalid_status_raises(mock_db: AsyncMock) -> None:
    """mark_attendance raises ValidationError for unknown attendance_status."""
    from app.exceptions import ValidationError
    from app.schemas.sessions import AttendanceMarkRequest
    from app.services.schedules import mark_attendance

    schedule_obj = MagicMock()
    mock_db.execute = AsyncMock(return_value=_found(schedule_obj))

    data = AttendanceMarkRequest(
        session_enrollment_id=uuid.uuid4(),
        attendance_status="NOT_A_STATUS",
    )
    with pytest.raises(ValidationError, match="attendance_status"):
        await mark_attendance(mock_db, uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), data)


# ============================================================
# Phase 4.8 — Group membership deactivation guards
# ============================================================


@pytest.mark.asyncio
async def test_deactivate_membership_already_ended_raises(mock_db: AsyncMock) -> None:
    """Cannot deactivate an already-ENDED membership."""
    from app.exceptions import ValidationError
    from app.services.sessions import deactivate_group_membership

    gm = MagicMock()
    gm.membership_status = MembershipStatus.ENDED
    mock_db.execute = AsyncMock(return_value=_found(gm))

    with pytest.raises(ValidationError, match="already ended"):
        await deactivate_group_membership(mock_db, uuid.uuid4(), uuid.uuid4())


@pytest.mark.asyncio
async def test_deactivate_membership_with_in_progress_attempt_blocked(mock_db: AsyncMock) -> None:
    """Deactivation raises ValidationError when student has an IN_PROGRESS attempt."""
    from app.exceptions import ValidationError
    from app.services.sessions import deactivate_group_membership

    gm_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    gm = MagicMock()
    gm.id = gm_id
    gm.student_group_id = uuid.uuid4()
    gm.membership_status = MembershipStatus.ACTIVE

    active_attempt = MagicMock()
    active_attempt.id = uuid.uuid4()

    mock_db.execute = AsyncMock(
        side_effect=[
            _found(gm),                      # find GroupMembership
            _found(MagicMock()),              # group/session/institution check passes
            _scalars_all([active_attempt]),  # active attempts found
        ]
    )

    with pytest.raises(ValidationError, match="active interview"):
        await deactivate_group_membership(mock_db, gm_id, institution_id)


@pytest.mark.asyncio
async def test_deactivate_membership_with_paused_attempt_blocked(mock_db: AsyncMock) -> None:
    """Deactivation raises ValidationError when student has a PAUSED attempt."""
    from app.exceptions import ValidationError
    from app.services.sessions import deactivate_group_membership

    gm_id = uuid.uuid4()
    gm = MagicMock()
    gm.id = gm_id
    gm.student_group_id = uuid.uuid4()
    gm.membership_status = MembershipStatus.ACTIVE

    paused_attempt = MagicMock()
    paused_attempt.id = uuid.uuid4()
    paused_attempt.attempt_status = AttemptStatus.PAUSED

    mock_db.execute = AsyncMock(
        side_effect=[
            _found(gm),
            _found(MagicMock()),
            _scalars_all([paused_attempt]),
        ]
    )

    with pytest.raises(ValidationError, match="active interview"):
        await deactivate_group_membership(mock_db, gm_id, uuid.uuid4())


@pytest.mark.asyncio
async def test_deactivate_membership_no_active_attempts_succeeds(mock_db: AsyncMock) -> None:
    """Deactivation succeeds when no active attempts exist. Sets ENDED + left_at."""
    from app.services.sessions import deactivate_group_membership

    gm_id = uuid.uuid4()
    institution_id = uuid.uuid4()

    gm = MagicMock()
    gm.id = gm_id
    gm.student_group_id = uuid.uuid4()
    gm.membership_status = MembershipStatus.ACTIVE
    gm.left_at = None

    mock_db.execute = AsyncMock(
        side_effect=[
            _found(gm),          # find GroupMembership
            _found(MagicMock()), # group/session/institution check passes
            _scalars_all([]),    # no active attempts
        ]
    )

    result = await deactivate_group_membership(mock_db, gm_id, institution_id)

    assert result.membership_status == MembershipStatus.ENDED
    assert result.left_at is not None
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_deactivate_membership_not_found_raises(mock_db: AsyncMock) -> None:
    """Deactivation raises NotFoundError when membership_id doesn't exist."""
    from app.exceptions import NotFoundError
    from app.services.sessions import deactivate_group_membership

    mock_db.execute = AsyncMock(return_value=_found(None))

    with pytest.raises(NotFoundError):
        await deactivate_group_membership(mock_db, uuid.uuid4(), uuid.uuid4())


@pytest.mark.asyncio
async def test_deactivate_membership_forbidden_institution(mock_db: AsyncMock) -> None:
    """Deactivation raises ForbiddenError when group doesn't belong to the institution."""
    from app.exceptions import ForbiddenError
    from app.services.sessions import deactivate_group_membership

    gm = MagicMock()
    gm.membership_status = MembershipStatus.ACTIVE
    gm.student_group_id = uuid.uuid4()

    mock_db.execute = AsyncMock(
        side_effect=[
            _found(gm),    # find GroupMembership
            _found(None),  # group/session/institution check fails (None → not in institution)
        ]
    )

    with pytest.raises(ForbiddenError, match="not accessible"):
        await deactivate_group_membership(mock_db, uuid.uuid4(), uuid.uuid4())


# ---------------------------------------------------------------------------
# GET /groups/me endpoint
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_my_group_memberships_no_profile_returns_empty() -> None:
    """When no StudentProfile exists for the user, endpoint returns []."""
    from httpx import ASGITransport, AsyncClient

    from app.dependencies import get_db, require_active_user
    from app.main import app

    mock_user = MagicMock()
    mock_user.id = uuid.uuid4()

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=_found(None))  # no StudentProfile

    async def _mock_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[require_active_user] = lambda: mock_user
    app.dependency_overrides[get_db] = _mock_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/groups/me")
    finally:
        app.dependency_overrides.pop(require_active_user, None)
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_get_my_group_memberships_returns_rows() -> None:
    """When a StudentProfile exists, the endpoint runs the join and returns results."""
    from httpx import ASGITransport, AsyncClient

    from app.dependencies import get_db, require_active_user
    from app.main import app
    from app.models.enums import MembershipStatus
    from app.models.identity import StudentProfile

    sp = MagicMock(spec=StudentProfile)
    sp.id = uuid.uuid4()

    row = MagicMock()
    row.id = uuid.uuid4()
    row.group_name = "Group A"
    row.session_name = "Session 1"
    row.institution_name = "Test University"
    row.access_starts_at = None
    row.access_ends_at = None
    row.membership_status = MembershipStatus.ACTIVE

    mock_rows = MagicMock()
    mock_rows.all.return_value = [row]

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=[_found(sp), mock_rows])

    mock_user = MagicMock()
    mock_user.id = uuid.uuid4()

    async def _mock_db() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db

    app.dependency_overrides[require_active_user] = lambda: mock_user
    app.dependency_overrides[get_db] = _mock_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/groups/me")
    finally:
        app.dependency_overrides.pop(require_active_user, None)
        app.dependency_overrides.pop(get_db, None)

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["group_name"] == "Group A"
    assert data[0]["session_name"] == "Session 1"
    assert data[0]["institution_name"] == "Test University"
    assert data[0]["status"] == "ACTIVE"
    assert data[0]["access_starts_at"] is None
    assert data[0]["access_ends_at"] is None
