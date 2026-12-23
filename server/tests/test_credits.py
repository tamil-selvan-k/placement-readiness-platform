"""Tests for Phase 5 — Credit Management.

Covers:
- 5.1 Wallet initialization (via registration flow)
- 5.2 Idempotent debit, optimistic locking, refunds, institution-assigned guard
- 5.3 Credit requests (create, list, approve/reject)
- 5.4 Batch allocation with partial failures
- 5.5 Credit policy CRUD
- 5.6 Read endpoints (wallet, transactions, usage)
- 5.7 Key invariant tests
"""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.enums import (
    AttemptStatus,
    CreditBatchStatus,
    CreditRequestStatus,
    CreditTransactionType,
    FundingSource,
    MembershipStatus,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_wallet(
    wallet_id: uuid.UUID | None = None,
    student_profile_id: uuid.UUID | None = None,
    balance: int = 5,
    version: int = 1,
) -> MagicMock:
    w = MagicMock()
    w.id = wallet_id or uuid.uuid4()
    w.student_profile_id = student_profile_id or uuid.uuid4()
    w.balance_credits = balance
    w.ledger_version = version
    w.created_at = datetime.now(UTC)
    w.updated_at = datetime.now(UTC)
    return w


def _make_attempt(
    attempt_id: uuid.UUID | None = None,
    funding_source: FundingSource = FundingSource.SELF_SERVICE,
    first_question_delivered_at: datetime | None = None,
    attempt_status: AttemptStatus = AttemptStatus.IN_PROGRESS,
) -> MagicMock:
    a = MagicMock()
    a.id = attempt_id or uuid.uuid4()
    a.funding_source = funding_source
    a.first_question_delivered_at = first_question_delivered_at
    a.attempt_status = attempt_status
    return a


def _make_transaction(
    txn_id: uuid.UUID | None = None,
    wallet_id: uuid.UUID | None = None,
    transaction_type: CreditTransactionType = CreditTransactionType.INTERVIEW_DEBIT,
    credit_delta: int = -1,
    idempotency_key: str = "test-key",
) -> MagicMock:
    t = MagicMock()
    t.id = txn_id or uuid.uuid4()
    t.wallet_id = wallet_id or uuid.uuid4()
    t.transaction_type = transaction_type
    t.credit_delta = credit_delta
    t.balance_after = 4
    t.idempotency_key = idempotency_key
    t.interview_attempt_id = None
    t.reversal_of_transaction_id = None
    t.allocation_batch_id = None
    t.credit_request_id = None
    t.originating_institution_id = None
    t.created_by_user_id = None
    t.created_at = datetime.now(UTC)
    return t


def _make_membership(
    membership_id: uuid.UUID | None = None,
    student_profile_id: uuid.UUID | None = None,
    institution_id: uuid.UUID | None = None,
) -> MagicMock:
    m = MagicMock()
    m.id = membership_id or uuid.uuid4()
    m.student_profile_id = student_profile_id or uuid.uuid4()
    m.institution_id = institution_id or uuid.uuid4()
    m.membership_status = MembershipStatus.ACTIVE
    return m


def _mock_execute_result(scalar_value: object = None) -> MagicMock:
    """Create a mock for db.execute() result with scalar_one_or_none()."""
    r = MagicMock()
    r.scalar_one_or_none.return_value = scalar_value
    return r


def _mock_execute_scalars(values: list[Any]) -> MagicMock:
    """Create a mock for db.execute() result with scalars().all()."""
    r = MagicMock()
    r.scalars.return_value.all.return_value = values
    return r


def _mock_execute_scalar_one(value: object) -> MagicMock:
    """Create a mock for db.execute() result with scalar_one()."""
    r = MagicMock()
    r.scalar_one.return_value = value
    return r


def _mock_update_result(rowcount: int = 1) -> MagicMock:
    """Create a mock for an UPDATE result."""
    r = MagicMock()
    r.rowcount = rowcount
    return r


def _mock_db() -> AsyncMock:
    db = AsyncMock()
    db.commit = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    # Support begin_nested() as an async context manager (for savepoint tests)
    nested_ctx = AsyncMock()
    nested_ctx.__aenter__ = AsyncMock(return_value=nested_ctx)
    nested_ctx.__aexit__ = AsyncMock(return_value=False)
    db.begin_nested = MagicMock(return_value=nested_ctx)
    return db


# ---------------------------------------------------------------------------
# 5.1  Wallet initialization
# ---------------------------------------------------------------------------


class TestWalletInitialization:
    @pytest.mark.asyncio
    async def test_initialize_wallet_default_credits(self) -> None:
        """Wallet is created with balance from active policy (default 5)."""
        from app.services.credit import initialize_wallet

        db = _mock_db()
        # No active policy found -> default 5
        db.execute = AsyncMock(return_value=_mock_execute_result(None))

        sp_id = uuid.uuid4()
        await initialize_wallet(db, sp_id)

        # add() called twice: wallet + initial grant transaction
        assert db.add.call_count == 2
        assert db.flush.call_count == 2

    @pytest.mark.asyncio
    async def test_initialize_wallet_with_policy(self) -> None:
        """Wallet balance comes from active credit policy."""
        from app.services.credit import initialize_wallet

        db = _mock_db()
        policy = MagicMock()
        policy.initial_self_service_credits = 10
        # Bug 1 fix: first execute is the existence check (returns None), second is policy lookup
        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),    # no existing wallet
                _mock_execute_result(policy),  # active credit policy
            ]
        )

        sp_id = uuid.uuid4()
        await initialize_wallet(db, sp_id)

        # Verify wallet was added with policy credits
        added_objects = [call.args[0] for call in db.add.call_args_list]
        # First added object is the wallet
        wallet_obj = added_objects[0]
        assert wallet_obj.balance_credits == 10

    @pytest.mark.asyncio
    async def test_initialize_wallet_explicit_credits(self) -> None:
        """Wallet created with explicit initial_credits override."""
        from app.services.credit import initialize_wallet

        db = _mock_db()
        # Even though we pass initial_credits, the execute won't be called for policy
        # but we still need flush calls
        db.execute = AsyncMock(return_value=_mock_execute_result(None))

        sp_id = uuid.uuid4()
        await initialize_wallet(db, sp_id, initial_credits=20)

        added_objects = [call.args[0] for call in db.add.call_args_list]
        wallet_obj = added_objects[0]
        assert wallet_obj.balance_credits == 20


# ---------------------------------------------------------------------------
# 5.2  Credit operations
# ---------------------------------------------------------------------------


class TestDebitIdempotently:
    @pytest.mark.asyncio
    async def test_idempotent_debit_same_key_twice(self) -> None:
        """Same idempotency key returns the existing transaction without creating a new one."""
        from app.services.credit import debit_idempotently

        db = _mock_db()
        existing_txn = _make_transaction(idempotency_key="debit-key-1")

        # First execute: check idempotency -> found existing
        db.execute = AsyncMock(return_value=_mock_execute_result(existing_txn))

        result = await debit_idempotently(
            db, uuid.uuid4(), uuid.uuid4(), "debit-key-1"
        )

        assert result.idempotency_key == "debit-key-1"
        # db.add should NOT be called (idempotent return)
        assert db.add.call_count == 0

    @pytest.mark.asyncio
    async def test_debit_institution_assigned_raises(self) -> None:
        """Institution-assigned interviews NEVER touch the student's credit wallet."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(
            funding_source=FundingSource.INSTITUTION,
            first_question_delivered_at=datetime.now(UTC),
        )

        # execute calls: idempotency check (None), then attempt lookup
        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(attempt),  # attempt found
            ]
        )

        with pytest.raises(AppValidationError, match="Institution-assigned"):
            await debit_idempotently(db, uuid.uuid4(), attempt.id, "new-key")

    @pytest.mark.asyncio
    async def test_debit_before_first_question_raises(self) -> None:
        """Cannot debit credit before first_question_delivered_at is set."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(first_question_delivered_at=None)

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(attempt),  # attempt found
            ]
        )

        with pytest.raises(AppValidationError, match="first question"):
            await debit_idempotently(db, uuid.uuid4(), attempt.id, "new-key")

    @pytest.mark.asyncio
    async def test_debit_insufficient_balance_raises(self) -> None:
        """Debit with zero balance raises ValidationError."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(first_question_delivered_at=datetime.now(UTC))
        wallet = _make_wallet(balance=0)
        # Bug 2 fix: attempt must share the wallet's student_profile_id
        attempt.student_profile_id = wallet.student_profile_id

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(attempt),  # attempt
                _mock_execute_result(wallet),  # wallet
            ]
        )

        with pytest.raises(AppValidationError, match="Insufficient"):
            await debit_idempotently(db, wallet.id, attempt.id, "new-key")

    @pytest.mark.asyncio
    async def test_debit_optimistic_locking_conflict(self) -> None:
        """Concurrent modification triggers ConflictError after one retry."""
        from app.exceptions import ConflictError
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(first_question_delivered_at=datetime.now(UTC))
        wallet = _make_wallet(balance=5)
        # Bug 2 fix: attempt must share the wallet's student_profile_id
        attempt.student_profile_id = wallet.student_profile_id

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),    # no existing txn (idempotency)
                _mock_execute_result(attempt), # fetch attempt
                _mock_execute_result(wallet),  # fetch wallet (1st attempt)
                _mock_update_result(rowcount=0),  # optimistic lock FAIL (1st)
                _mock_execute_result(wallet),  # re-fetch wallet for retry
                _mock_update_result(rowcount=0),  # optimistic lock FAIL (2nd)
            ]
        )

        with pytest.raises(ConflictError, match="Optimistic locking"):
            await debit_idempotently(db, wallet.id, attempt.id, "new-key")

    @pytest.mark.asyncio
    async def test_debit_success(self) -> None:
        """Successful debit creates transaction and updates wallet."""
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(first_question_delivered_at=datetime.now(UTC))
        wallet = _make_wallet(balance=5, version=1)
        # Bug 2 fix: attempt must share the wallet's student_profile_id
        attempt.student_profile_id = wallet.student_profile_id

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(attempt),  # attempt
                _mock_execute_result(wallet),  # wallet
                _mock_update_result(rowcount=1),  # optimistic lock OK
            ]
        )

        await debit_idempotently(db, wallet.id, attempt.id, "debit-new")

        assert db.add.call_count == 1  # transaction added
        assert db.flush.call_count == 1


class TestRefundConfirmedFailure:
    @pytest.mark.asyncio
    async def test_refund_no_original_debit_raises(self) -> None:
        """Refund without an original debit transaction raises NotFoundError."""
        from app.exceptions import NotFoundError
        from app.services.credit import refund_confirmed_failure

        db = _mock_db()
        db.execute = AsyncMock(return_value=_mock_execute_result(None))

        with pytest.raises(NotFoundError):
            await refund_confirmed_failure(db, uuid.uuid4(), uuid.uuid4(), "idem-1")

    @pytest.mark.asyncio
    async def test_refund_non_failed_attempt_raises(self) -> None:
        """Refund is only allowed for confirmed platform failures."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import refund_confirmed_failure

        db = _mock_db()
        original_txn = _make_transaction()
        attempt = _make_attempt(attempt_status=AttemptStatus.COMPLETED)

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),          # idempotency check: no existing
                _mock_execute_result(original_txn),  # original debit found
                _mock_execute_result(attempt),  # attempt found (not FAILED)
            ]
        )

        with pytest.raises(AppValidationError, match="confirmed platform failures"):
            await refund_confirmed_failure(db, uuid.uuid4(), attempt.id, "idem-2")

    @pytest.mark.asyncio
    async def test_refund_duplicate_raises(self) -> None:
        """Duplicate refund raises ConflictError."""
        from app.exceptions import ConflictError
        from app.services.credit import refund_confirmed_failure

        db = _mock_db()
        wallet_id = uuid.uuid4()
        original_txn = _make_transaction(wallet_id=wallet_id)
        attempt = _make_attempt(attempt_status=AttemptStatus.FAILED)
        existing_refund = _make_transaction()

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),           # idempotency check: no existing
                _mock_execute_result(original_txn),   # original debit found
                _mock_execute_result(attempt),  # attempt FAILED
                _mock_execute_result(existing_refund),  # duplicate refund found
            ]
        )

        with pytest.raises(ConflictError, match="Refund already processed"):
            await refund_confirmed_failure(db, wallet_id, attempt.id, "idem-3")

    @pytest.mark.asyncio
    async def test_refund_success(self) -> None:
        """Successful refund restores credit and creates reversal transaction."""
        from app.services.credit import refund_confirmed_failure

        db = _mock_db()
        wallet_id = uuid.uuid4()
        original_txn = _make_transaction(wallet_id=wallet_id)
        attempt = _make_attempt(attempt_status=AttemptStatus.FAILED)
        wallet = _make_wallet(wallet_id=wallet_id, balance=4, version=2)

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),          # idempotency check: no existing
                _mock_execute_result(original_txn),  # original debit found
                _mock_execute_result(attempt),  # attempt FAILED
                _mock_execute_result(None),  # no duplicate refund
                _mock_execute_result(wallet),  # wallet
                _mock_update_result(rowcount=1),  # optimistic lock OK
            ]
        )

        await refund_confirmed_failure(db, wallet_id, attempt.id, "idem-4")

        assert db.add.call_count == 1  # refund transaction added
        assert db.flush.call_count == 1


class TestGrantCredits:
    @pytest.mark.asyncio
    async def test_grant_idempotent(self) -> None:
        """Grant with same idempotency key returns existing transaction."""
        from app.services.credit import grant_credits

        db = _mock_db()
        existing_txn = _make_transaction(
            transaction_type=CreditTransactionType.GRANT,
            idempotency_key="grant-key-1",
        )
        db.execute = AsyncMock(return_value=_mock_execute_result(existing_txn))

        result = await grant_credits(
            db, uuid.uuid4(), 5, idempotency_key="grant-key-1"
        )
        assert result.idempotency_key == "grant-key-1"
        assert db.add.call_count == 0

    @pytest.mark.asyncio
    async def test_grant_success(self) -> None:
        """Successful grant adds credits to wallet."""
        from app.services.credit import grant_credits

        db = _mock_db()
        wallet = _make_wallet(balance=5, version=1)

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(wallet),  # wallet
                _mock_update_result(rowcount=1),  # optimistic lock OK
            ]
        )

        await grant_credits(
            db, wallet.id, 10, idempotency_key="grant-new"
        )
        assert db.add.call_count == 1
        assert db.flush.call_count == 1


# ---------------------------------------------------------------------------
# 5.3  Credit request workflow
# ---------------------------------------------------------------------------


class TestCreditRequestWorkflow:
    @pytest.mark.asyncio
    async def test_create_request(self) -> None:
        """Student can submit a credit request."""
        from app.services.credit import create_credit_request

        db = _mock_db()
        sp_id = uuid.uuid4()
        inst_id = uuid.uuid4()
        membership = _make_membership(
            student_profile_id=sp_id, institution_id=inst_id
        )

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # idempotency check
                _mock_execute_result(membership),  # find membership
            ]
        )

        await create_credit_request(
            db, sp_id, inst_id, 3, "Need more credits", "req-key-1"
        )
        assert db.add.call_count == 1

    @pytest.mark.asyncio
    async def test_create_request_idempotent(self) -> None:
        """Duplicate request key returns existing request."""
        from app.services.credit import create_credit_request

        db = _mock_db()
        existing_req = MagicMock()
        existing_req.idempotency_key = "req-key-dup"
        db.execute = AsyncMock(return_value=_mock_execute_result(existing_req))

        result = await create_credit_request(
            db, uuid.uuid4(), uuid.uuid4(), 3, "Reason", "req-key-dup"
        )
        assert result.idempotency_key == "req-key-dup"
        assert db.add.call_count == 0

    @pytest.mark.asyncio
    async def test_review_approve_creates_transaction(self) -> None:
        """Approving a request auto-creates a credit_transaction."""
        from app.services.credit import review_credit_request

        db = _mock_db()
        sp_id = uuid.uuid4()
        inst_id = uuid.uuid4()
        wallet_id = uuid.uuid4()

        req = MagicMock()
        req.id = uuid.uuid4()
        req.request_status = CreditRequestStatus.PENDING
        req.requested_credits = 5
        req.student_institution_membership_id = uuid.uuid4()

        membership = _make_membership(
            student_profile_id=sp_id, institution_id=inst_id
        )
        wallet = _make_wallet(wallet_id=wallet_id, student_profile_id=sp_id, balance=3)

        # Sequence:
        # 1. fetch request (join) -> req
        # 2. membership lookup (for grant_credits) -> membership
        # 3. wallet by student_profile_id -> wallet
        # 4. idempotency check for grant -> None
        # 5. wallet by id -> wallet
        # 6. update wallet (optimistic lock)
        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(req),  # request found
                _mock_execute_result(membership),  # membership
                _mock_execute_result(wallet),  # wallet by profile
                _mock_execute_result(None),  # grant idempotency
                _mock_execute_result(wallet),  # wallet by id
                _mock_update_result(rowcount=1),  # optimistic lock OK
            ]
        )

        await review_credit_request(
            db,
            req.id,
            inst_id,
            uuid.uuid4(),
            "APPROVED",
            "Looks good",
            reviewer_user_id=uuid.uuid4(),
        )

        assert req.request_status == CreditRequestStatus.APPROVED
        assert req.decision_note == "Looks good"

    @pytest.mark.asyncio
    async def test_review_reject_no_transaction(self) -> None:
        """Rejecting a request does not create a transaction."""
        from app.services.credit import review_credit_request

        db = _mock_db()
        req = MagicMock()
        req.id = uuid.uuid4()
        req.request_status = CreditRequestStatus.PENDING
        req.requested_credits = 5

        db.execute = AsyncMock(return_value=_mock_execute_result(req))

        await review_credit_request(
            db,
            req.id,
            uuid.uuid4(),
            uuid.uuid4(),
            "REJECTED",
            "Not justified",
        )

        assert req.request_status == CreditRequestStatus.REJECTED
        # No wallet/grant calls should happen -> add NOT called (only flush for status update)
        assert db.add.call_count == 0


# ---------------------------------------------------------------------------
# 5.4  Batch allocation
# ---------------------------------------------------------------------------


class TestBatchAllocation:
    @pytest.mark.asyncio
    async def test_batch_allocate_to_student(self) -> None:
        """Allocate credits to a single student."""
        from app.services.credit import allocate_credits

        db = _mock_db()
        sp_id = uuid.uuid4()
        inst_id = uuid.uuid4()
        wallet = _make_wallet(student_profile_id=sp_id, balance=5)
        membership = _make_membership(student_profile_id=sp_id, institution_id=inst_id)

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # batch idempotency
                # VULN-02: membership check for institution
                _mock_execute_result(membership),
                # wallet lookup for student (by student_profile_id)
                _mock_execute_result(wallet),
                # grant idempotency check
                _mock_execute_result(None),
                # wallet by id for grant
                _mock_execute_result(wallet),
                # optimistic lock OK
                _mock_update_result(rowcount=1),
            ]
        )

        await allocate_credits(
            db,
            institution_id=inst_id,
            allocated_by_user_id=uuid.uuid4(),
            student_profile_id=sp_id,
            credits_per_student=3,
            idempotency_key="batch-1",
        )

        # batch + grant transaction added
        assert db.add.call_count >= 2

    @pytest.mark.asyncio
    async def test_batch_allocate_to_group(self) -> None:
        """Allocate credits to all active members of a group."""
        from app.services.credit import allocate_credits

        db = _mock_db()
        inst_id = uuid.uuid4()
        group_id = uuid.uuid4()
        sp_ids = [uuid.uuid4(), uuid.uuid4()]
        wallets = [_make_wallet(student_profile_id=sp_id) for sp_id in sp_ids]

        # Sequence: idempotency, group members, then for each student: wallet+grant+lock
        side_effects: list[MagicMock] = [
            _mock_execute_result(None),  # batch idempotency
            _mock_execute_scalars(sp_ids),  # group members
        ]
        for wallet in wallets:
            side_effects.extend([
                _mock_execute_result(wallet),  # wallet by profile
                _mock_execute_result(None),  # grant idempotency
                _mock_execute_result(wallet),  # wallet by id
                _mock_update_result(rowcount=1),  # lock OK
            ])

        db.execute = AsyncMock(side_effect=side_effects)

        await allocate_credits(
            db,
            institution_id=inst_id,
            allocated_by_user_id=uuid.uuid4(),
            student_group_id=group_id,
            credits_per_student=2,
            idempotency_key="batch-group-1",
        )

        # batch object was added, plus 2 grant transactions
        assert db.add.call_count >= 3

    @pytest.mark.asyncio
    async def test_batch_partial_failure(self) -> None:
        """Batch with some failures gets PARTIALLY_FAILED status."""
        from app.services.credit import allocate_credits

        db = _mock_db()
        inst_id = uuid.uuid4()
        sp_ids = [uuid.uuid4(), uuid.uuid4()]
        good_wallet = _make_wallet(student_profile_id=sp_ids[0])

        # First student succeeds, second fails (wallet not found)
        side_effects: list[MagicMock] = [
            _mock_execute_result(None),  # batch idempotency
        ]
        # For individual student, no group lookup needed
        # First student
        side_effects.extend([
            _mock_execute_result(good_wallet),  # wallet by profile
            _mock_execute_result(None),  # grant idempotency
            _mock_execute_result(good_wallet),  # wallet by id
            _mock_update_result(rowcount=1),  # lock OK
        ])

        db.execute = AsyncMock(side_effect=side_effects)

        # Allocating to a group where one student has no wallet
        # We'll test this by allocating to the two students via group
        db2 = _mock_db()
        side_effects2: list[MagicMock] = [
            _mock_execute_result(None),  # batch idempotency
            _mock_execute_scalars(sp_ids),  # group members
        ]
        # First student succeeds
        side_effects2.extend([
            _mock_execute_result(good_wallet),  # wallet by profile
            _mock_execute_result(None),  # grant idempotency
            _mock_execute_result(good_wallet),  # wallet by id
            _mock_update_result(rowcount=1),  # lock OK
        ])
        # Second student fails - wallet not found
        side_effects2.append(_mock_execute_result(None))  # wallet not found -> NotFoundError

        db2.execute = AsyncMock(side_effect=side_effects2)

        batch = await allocate_credits(
            db2,
            institution_id=inst_id,
            allocated_by_user_id=uuid.uuid4(),
            student_group_id=uuid.uuid4(),
            credits_per_student=2,
            idempotency_key="batch-partial-1",
        )

        # Verify status
        assert batch.batch_status == CreditBatchStatus.PARTIALLY_FAILED


# ---------------------------------------------------------------------------
# 5.5  Credit policy
# ---------------------------------------------------------------------------


class TestCreditPolicy:
    @pytest.mark.asyncio
    async def test_create_policy(self) -> None:
        """Super Admin can create a new credit policy version."""
        from app.services.credit import create_credit_policy

        db = _mock_db()
        db.execute = AsyncMock(return_value=_mock_execute_scalar_one(0))

        await create_credit_policy(
            db,
            created_by_user_id=uuid.uuid4(),
            initial_self_service_credits=10,
            effective_from=datetime.now(UTC),
        )

        assert db.add.call_count == 1
        assert db.flush.call_count == 1

    @pytest.mark.asyncio
    async def test_get_active_policy_not_found(self) -> None:
        """get_active_policy raises when no policy exists."""
        from app.exceptions import NotFoundError
        from app.services.credit import get_active_policy

        db = _mock_db()
        db.execute = AsyncMock(return_value=_mock_execute_result(None))

        with pytest.raises(NotFoundError):
            await get_active_policy(db)


# ---------------------------------------------------------------------------
# 5.6  Read endpoints
# ---------------------------------------------------------------------------


class TestReadEndpoints:
    @pytest.mark.asyncio
    async def test_get_wallet_with_transactions(self) -> None:
        """get_wallet_with_transactions returns wallet + recent transactions."""
        from app.services.credit import get_wallet_with_transactions

        db = _mock_db()
        sp_id = uuid.uuid4()
        wallet = _make_wallet(student_profile_id=sp_id)
        txns = [_make_transaction() for _ in range(3)]

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(wallet),  # wallet
                _mock_execute_scalars(txns),  # transactions
            ]
        )

        w, t = await get_wallet_with_transactions(db, sp_id)
        assert w.id == wallet.id
        assert len(t) == 3

    @pytest.mark.asyncio
    async def test_list_transactions_paginated(self) -> None:
        """list_transactions returns paginated results."""
        from app.services.credit import list_transactions

        db = _mock_db()
        txns = [_make_transaction() for _ in range(5)]

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_scalar_one(50),  # total count
                _mock_execute_scalars(txns),  # page of txns
            ]
        )

        items, total = await list_transactions(db, uuid.uuid4(), offset=0, limit=5)
        assert total == 50
        assert len(items) == 5

    @pytest.mark.asyncio
    async def test_get_usage_stats(self) -> None:
        """get_usage_stats returns aggregate stats for an institution."""
        from app.services.credit import get_usage_stats

        db = _mock_db()

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_scalar_one(100),  # total granted
                _mock_execute_scalar_one(30),  # total debited
                _mock_execute_scalar_one(5),  # total refunded
                _mock_execute_scalar_one(20),  # active wallets
            ]
        )

        stats = await get_usage_stats(db, uuid.uuid4())
        assert stats["total_credits_granted"] == 100
        assert stats["total_credits_debited"] == 30
        assert stats["total_credits_refunded"] == 5
        assert stats["active_wallets"] == 20


# ---------------------------------------------------------------------------
# 5.7  Key invariant tests
# ---------------------------------------------------------------------------


class TestKeyInvariants:
    @pytest.mark.asyncio
    async def test_assigned_interview_never_touches_wallet(self) -> None:
        """Institution-assigned interviews (funding_source=INSTITUTION)
        must NEVER debit the student's credit wallet."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(
            funding_source=FundingSource.INSTITUTION,
            first_question_delivered_at=datetime.now(UTC),
        )

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(attempt),  # attempt found
            ]
        )

        with pytest.raises(AppValidationError, match="Institution-assigned"):
            await debit_idempotently(db, uuid.uuid4(), attempt.id, "inst-key")

    @pytest.mark.asyncio
    async def test_credit_debit_only_after_first_question(self) -> None:
        """Credit debit only after first_question_delivered_at is set."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import debit_idempotently

        db = _mock_db()
        attempt = _make_attempt(
            funding_source=FundingSource.SELF_SERVICE,
            first_question_delivered_at=None,
        )

        db.execute = AsyncMock(
            side_effect=[
                _mock_execute_result(None),  # no existing txn
                _mock_execute_result(attempt),  # attempt without first question
            ]
        )

        with pytest.raises(AppValidationError, match="first question"):
            await debit_idempotently(db, uuid.uuid4(), attempt.id, "pre-key")

    @pytest.mark.asyncio
    async def test_refund_only_on_confirmed_failure(self) -> None:
        """Refund is only allowed when attempt_status is FAILED."""
        from app.exceptions import ValidationError as AppValidationError
        from app.services.credit import refund_confirmed_failure

        db = _mock_db()
        original_txn = _make_transaction()
        for status in [
            AttemptStatus.COMPLETED,
            AttemptStatus.IN_PROGRESS,
            AttemptStatus.CANCELLED,
        ]:
            attempt = _make_attempt(attempt_status=status)
            db.execute = AsyncMock(
                side_effect=[
                    _mock_execute_result(None),         # idempotency check: no existing
                    _mock_execute_result(original_txn),
                    _mock_execute_result(attempt),
                ]
            )

            with pytest.raises(AppValidationError, match="confirmed platform failures"):
                await refund_confirmed_failure(db, uuid.uuid4(), attempt.id, "idem-5")


# ---------------------------------------------------------------------------
# Registration integration: wallet created on register
# ---------------------------------------------------------------------------


class TestRegistrationWalletHook:
    @pytest.mark.asyncio
    async def test_register_creates_wallet(self) -> None:
        """register_user should create user, role, profile, AND wallet."""
        from app.schemas.auth import RegisterRequest
        from app.services.auth import register_user

        db = _mock_db()

        # Mock: no existing user, no active policy
        no_user = _mock_execute_result(None)
        db.execute = AsyncMock(return_value=no_user)

        data = RegisterRequest(
            email="wallet-test@example.com",
            password="secure-password-123",
            display_name="Wallet Test",
        )

        await register_user(db, data)

        # add() should be called 5 times: user, role, profile, wallet, initial_grant_txn
        assert db.add.call_count == 5
