"""Credit management service: wallets, transactions, requests, batches, policies."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.credit import (
    CreditAllocationBatch,
    CreditPolicyVersion,
    CreditRequest,
    CreditTransaction,
    StudentCreditWallet,
)
from app.models.enums import (
    CreditBatchSource,
    CreditBatchStatus,
    CreditRequestStatus,
    CreditTransactionType,
    FundingSource,
    MembershipStatus,
)
from app.models.institution import StudentInstitutionMembership

# ---------------------------------------------------------------------------
# 5.1  Wallet initialization (called from registration flow)
# ---------------------------------------------------------------------------


async def get_active_credit_policy(db: AsyncSession) -> CreditPolicyVersion | None:
    """Return the currently active credit policy (most recent by effective_from
    whose effective_until is NULL or in the future)."""
    now = datetime.now(UTC)
    result = await db.execute(
        select(CreditPolicyVersion)
        .where(
            CreditPolicyVersion.effective_from <= now,
            (
                CreditPolicyVersion.effective_until.is_(None)
                | (CreditPolicyVersion.effective_until > now)
            ),
        )
        .order_by(CreditPolicyVersion.effective_from.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def initialize_wallet(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    *,
    initial_credits: int | None = None,
) -> StudentCreditWallet:
    """Create a credit wallet for a newly registered student.

    If *initial_credits* is not provided, the balance is read from the active
    credit policy version (falling back to 5).
    """
    # Bug 1 fix: idempotency guard — return existing wallet if already created
    existing_result = await db.execute(
        select(StudentCreditWallet).where(
            StudentCreditWallet.student_profile_id == student_profile_id
        )
    )
    existing_wallet = existing_result.scalar_one_or_none()
    if existing_wallet is not None:
        return existing_wallet

    if initial_credits is None:
        policy = await get_active_credit_policy(db)
        initial_credits = policy.initial_self_service_credits if policy else 5

    wallet = StudentCreditWallet(
        student_profile_id=student_profile_id,
        balance_credits=initial_credits,
        ledger_version=1,
    )
    db.add(wallet)
    await db.flush()

    # Initial grant transaction
    txn = CreditTransaction(
        wallet_id=wallet.id,
        transaction_type=CreditTransactionType.INITIAL_GRANT,
        credit_delta=initial_credits,
        balance_after=initial_credits,
        idempotency_key=f"initial-grant-{student_profile_id}",
    )
    db.add(txn)
    await db.flush()

    return wallet


# ---------------------------------------------------------------------------
# 5.2  Credit operations
# ---------------------------------------------------------------------------


async def _get_wallet(db: AsyncSession, wallet_id: uuid.UUID) -> StudentCreditWallet:
    """Fetch wallet or raise NotFoundError."""
    result = await db.execute(
        select(StudentCreditWallet).where(StudentCreditWallet.id == wallet_id)
    )
    wallet = result.scalar_one_or_none()
    if wallet is None:
        raise NotFoundError("StudentCreditWallet", str(wallet_id))
    return wallet


async def _get_wallet_for_student(
    db: AsyncSession, student_profile_id: uuid.UUID
) -> StudentCreditWallet:
    """Fetch wallet by student profile id or raise NotFoundError."""
    result = await db.execute(
        select(StudentCreditWallet).where(
            StudentCreditWallet.student_profile_id == student_profile_id
        )
    )
    wallet = result.scalar_one_or_none()
    if wallet is None:
        raise NotFoundError("StudentCreditWallet", str(student_profile_id))
    return wallet


async def debit_idempotently(
    db: AsyncSession,
    wallet_id: uuid.UUID,
    attempt_id: uuid.UUID,
    idempotency_key: str,
) -> CreditTransaction:
    """Debit 1 credit from the wallet for a self-service interview attempt.

    * Idempotent: if a transaction with the same idempotency_key exists, return it.
    * Optimistic locking: uses ``ledger_version`` to detect concurrent modifications.
    * Only after ``first_question_delivered_at`` is set on the attempt.
    * Institution-assigned interviews (funding_source=INSTITUTION) NEVER touch wallets.
    """
    # Check idempotency (Bug 3 fix: scope to wallet_id)
    existing = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.idempotency_key == idempotency_key,
            CreditTransaction.wallet_id == wallet_id,
        )
    )
    existing_txn = existing.scalar_one_or_none()
    if existing_txn is not None:
        return existing_txn

    # Validate the interview attempt
    from app.models.interview import InterviewAttempt

    attempt_result = await db.execute(
        select(InterviewAttempt).where(InterviewAttempt.id == attempt_id)
    )
    attempt = attempt_result.scalar_one_or_none()
    if attempt is None:
        raise NotFoundError("InterviewAttempt", str(attempt_id))

    # Institution-assigned interviews NEVER touch the student's credit wallet
    if attempt.funding_source == FundingSource.INSTITUTION:
        raise ValidationError(
            "Institution-assigned interviews do not consume student credits"
        )

    # Credit debit only after first_question_delivered_at is set
    if attempt.first_question_delivered_at is None:
        raise ValidationError(
            "Cannot debit credit before first question is delivered"
        )

    # Fetch wallet with optimistic locking
    wallet = await _get_wallet(db, wallet_id)

    # Bug 2 fix: verify wallet belongs to the attempt's student
    if wallet.student_profile_id != attempt.student_profile_id:
        raise ValidationError(
            "Wallet does not belong to the student associated with this attempt"
        )

    if wallet.balance_credits < 1:
        raise ValidationError("Insufficient credit balance")

    # Optimistic lock: attempt to update with version check; retry once on conflict
    last_conflict: ConflictError | None = None
    for attempt_num in range(2):
        if attempt_num > 0:
            # Refresh wallet state before retrying after a conflict
            wallet = await _get_wallet(db, wallet_id)
            if wallet.balance_credits < 1:
                raise ValidationError("Insufficient credit balance")

        old_version = wallet.ledger_version
        new_balance = wallet.balance_credits - 1

        stmt = (
            update(StudentCreditWallet)
            .where(
                StudentCreditWallet.id == wallet_id,
                StudentCreditWallet.ledger_version == old_version,
            )
            .values(
                balance_credits=new_balance,
                ledger_version=old_version + 1,
                updated_at=datetime.now(UTC),
            )
            .execution_options(synchronize_session="fetch")
        )
        result = await db.execute(stmt)
        if result.rowcount == 0:  # type: ignore[attr-defined]
            last_conflict = ConflictError(
                "Optimistic locking conflict: wallet was modified concurrently"
            )
            continue
        last_conflict = None
        break

    if last_conflict is not None:
        raise last_conflict

    txn = CreditTransaction(
        wallet_id=wallet_id,
        interview_attempt_id=attempt_id,
        transaction_type=CreditTransactionType.INTERVIEW_DEBIT,
        credit_delta=-1,
        balance_after=new_balance,
        idempotency_key=idempotency_key,
    )
    db.add(txn)
    await db.flush()

    return txn


async def refund_confirmed_failure(
    db: AsyncSession,
    wallet_id: uuid.UUID,
    attempt_id: uuid.UUID,
    idempotency_key: str,
) -> CreditTransaction:
    """Refund 1 credit after a confirmed platform failure.

    Enforces composite ref: (reversal_of_transaction_id, wallet_id) must match
    an existing credit_transaction.(id, wallet_id) — the original debit.
    """
    # Bug 5 fix: idempotency check for refund
    existing_refund = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.idempotency_key == idempotency_key,
            CreditTransaction.wallet_id == wallet_id,
            CreditTransaction.transaction_type
            == CreditTransactionType.PLATFORM_FAILURE_REFUND,
        )
    )
    existing_refund_txn = existing_refund.scalar_one_or_none()
    if existing_refund_txn is not None:
        return existing_refund_txn

    # Find the original debit transaction for this attempt/wallet
    original_result = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.wallet_id == wallet_id,
            CreditTransaction.interview_attempt_id == attempt_id,
            CreditTransaction.transaction_type == CreditTransactionType.INTERVIEW_DEBIT,
        )
    )
    original_txn = original_result.scalar_one_or_none()
    if original_txn is None:
        raise NotFoundError(
            "CreditTransaction",
            f"No debit found for attempt {attempt_id} on wallet {wallet_id}",
        )

    # Check the attempt has a confirmed failure
    from app.models.interview import InterviewAttempt

    attempt_result = await db.execute(
        select(InterviewAttempt).where(InterviewAttempt.id == attempt_id)
    )
    attempt = attempt_result.scalar_one_or_none()
    if attempt is None:
        raise NotFoundError("InterviewAttempt", str(attempt_id))

    from app.models.enums import AttemptStatus

    if attempt.attempt_status != AttemptStatus.FAILED:
        raise ValidationError("Refund is only allowed for confirmed platform failures")

    # Prevent duplicate refunds
    dup_result = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.reversal_of_transaction_id == original_txn.id,
            CreditTransaction.wallet_id == wallet_id,
        )
    )
    if dup_result.scalar_one_or_none() is not None:
        raise ConflictError("Refund already processed for this transaction")

    # Apply refund with optimistic locking
    wallet = await _get_wallet(db, wallet_id)
    old_version = wallet.ledger_version
    new_balance = wallet.balance_credits + 1

    stmt = (
        update(StudentCreditWallet)
        .where(
            StudentCreditWallet.id == wallet_id,
            StudentCreditWallet.ledger_version == old_version,
        )
        .values(
            balance_credits=new_balance,
            ledger_version=old_version + 1,
            updated_at=datetime.now(UTC),
        )
        .execution_options(synchronize_session="fetch")
    )
    result = await db.execute(stmt)
    if result.rowcount == 0:  # type: ignore[attr-defined]
        raise ConflictError(
            "Optimistic locking conflict: wallet was modified concurrently"
        )

    txn = CreditTransaction(
        wallet_id=wallet_id,
        interview_attempt_id=attempt_id,
        reversal_of_transaction_id=original_txn.id,
        transaction_type=CreditTransactionType.PLATFORM_FAILURE_REFUND,
        credit_delta=1,
        balance_after=new_balance,
        idempotency_key=idempotency_key,
    )
    db.add(txn)
    await db.flush()

    return txn


async def grant_credits(
    db: AsyncSession,
    wallet_id: uuid.UUID,
    amount: int,
    *,
    batch_id: uuid.UUID | None = None,
    credit_request_id: uuid.UUID | None = None,
    idempotency_key: str,
    created_by_user_id: uuid.UUID | None = None,
    originating_institution_id: uuid.UUID | None = None,
) -> CreditTransaction:
    """Grant credits to a wallet (trainer/admin grant)."""
    # Idempotency check (Bug 6 fix: scope to wallet_id)
    existing = await db.execute(
        select(CreditTransaction).where(
            CreditTransaction.idempotency_key == idempotency_key,
            CreditTransaction.wallet_id == wallet_id,
        )
    )
    existing_txn = existing.scalar_one_or_none()
    if existing_txn is not None:
        return existing_txn

    wallet = await _get_wallet(db, wallet_id)
    old_version = wallet.ledger_version
    new_balance = wallet.balance_credits + amount

    stmt = (
        update(StudentCreditWallet)
        .where(
            StudentCreditWallet.id == wallet_id,
            StudentCreditWallet.ledger_version == old_version,
        )
        .values(
            balance_credits=new_balance,
            ledger_version=old_version + 1,
            updated_at=datetime.now(UTC),
        )
        .execution_options(synchronize_session="fetch")
    )
    result = await db.execute(stmt)
    if result.rowcount == 0:  # type: ignore[attr-defined]
        raise ConflictError(
            "Optimistic locking conflict: wallet was modified concurrently"
        )

    txn = CreditTransaction(
        wallet_id=wallet_id,
        allocation_batch_id=batch_id,
        credit_request_id=credit_request_id,
        transaction_type=CreditTransactionType.GRANT,
        credit_delta=amount,
        balance_after=new_balance,
        idempotency_key=idempotency_key,
        created_by_user_id=created_by_user_id,
        originating_institution_id=originating_institution_id,
    )
    db.add(txn)
    await db.flush()

    return txn


# ---------------------------------------------------------------------------
# 5.3  Credit request workflow
# ---------------------------------------------------------------------------


async def create_credit_request(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    institution_id: uuid.UUID,
    amount: int,
    reason: str,
    idempotency_key: str,
) -> CreditRequest:
    """Student submits a credit request."""
    # Idempotency (Bug 7 fix: scope to student_profile_id via membership join)
    existing = await db.execute(
        select(CreditRequest)
        .join(
            StudentInstitutionMembership,
            CreditRequest.student_institution_membership_id
            == StudentInstitutionMembership.id,
        )
        .where(
            CreditRequest.idempotency_key == idempotency_key,
            StudentInstitutionMembership.student_profile_id == student_profile_id,
        )
    )
    existing_req = existing.scalar_one_or_none()
    if existing_req is not None:
        return existing_req

    # Find active membership for this student + institution
    mem_result = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == student_profile_id,
            StudentInstitutionMembership.institution_id == institution_id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    membership = mem_result.scalar_one_or_none()
    if membership is None:
        raise ValidationError("No active institution membership found")

    req = CreditRequest(
        student_institution_membership_id=membership.id,
        requested_credits=amount,
        reason=reason,
        request_status=CreditRequestStatus.PENDING,
        idempotency_key=idempotency_key,
    )
    db.add(req)
    await db.flush()
    return req


async def list_credit_requests(
    db: AsyncSession,
    institution_id: uuid.UUID,
    *,
    status: CreditRequestStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[CreditRequest]:
    """Trainer views pending credit requests (scoped to their institution)."""
    stmt = (
        select(CreditRequest)
        .join(
            StudentInstitutionMembership,
            CreditRequest.student_institution_membership_id
            == StudentInstitutionMembership.id,
        )
        .where(StudentInstitutionMembership.institution_id == institution_id)
    )
    if status is not None:
        stmt = stmt.where(CreditRequest.request_status == status)
    stmt = stmt.order_by(CreditRequest.submitted_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def review_credit_request(
    db: AsyncSession,
    request_id: uuid.UUID,
    institution_id: uuid.UUID,
    trainer_profile_id: uuid.UUID | None,
    action: str,
    decision_note: str | None,
    reviewer_user_id: uuid.UUID | None = None,
) -> CreditRequest:
    """Trainer approves or rejects a credit request.

    On approval, auto-creates a credit_transaction granting the requested credits.
    """
    # Fetch request with institution scope
    result = await db.execute(
        select(CreditRequest)
        .join(
            StudentInstitutionMembership,
            CreditRequest.student_institution_membership_id
            == StudentInstitutionMembership.id,
        )
        .where(
            CreditRequest.id == request_id,
            StudentInstitutionMembership.institution_id == institution_id,
        )
    )
    req = result.scalar_one_or_none()
    if req is None:
        raise NotFoundError("CreditRequest", str(request_id))

    if req.request_status != CreditRequestStatus.PENDING:
        raise ValidationError(
            f"Cannot review request with status {req.request_status}"
        )

    try:
        new_status = CreditRequestStatus(action)
    except ValueError as exc:
        raise ValidationError(f"Invalid action: {action!r}") from exc
    req.request_status = new_status
    req.reviewed_by_trainer_id = trainer_profile_id
    req.reviewed_at = datetime.now(UTC)
    req.decision_note = decision_note

    if new_status == CreditRequestStatus.APPROVED:
        # Resolve student profile from membership
        mem_result = await db.execute(
            select(StudentInstitutionMembership).where(
                StudentInstitutionMembership.id == req.student_institution_membership_id
            )
        )
        membership = mem_result.scalar_one_or_none()
        if membership is None:
            raise NotFoundError("Membership")

        wallet = await _get_wallet_for_student(db, membership.student_profile_id)

        await grant_credits(
            db,
            wallet.id,
            req.requested_credits,
            credit_request_id=req.id,
            idempotency_key=f"credit-request-grant-{req.id}",
            created_by_user_id=reviewer_user_id,
            originating_institution_id=institution_id,
        )

    await db.flush()
    return req


# ---------------------------------------------------------------------------
# 5.4  Credit allocation batches
# ---------------------------------------------------------------------------


async def allocate_credits(
    db: AsyncSession,
    *,
    institution_id: uuid.UUID,
    allocated_by_user_id: uuid.UUID,
    student_profile_id: uuid.UUID | None = None,
    student_group_id: uuid.UUID | None = None,
    credits_per_student: int,
    idempotency_key: str,
) -> CreditAllocationBatch:
    """Trainer/admin grants credits to individual student or entire group.

    Creates a ``credit_allocation_batch`` then processes each target student.
    """
    # Idempotency
    existing = await db.execute(
        select(CreditAllocationBatch).where(
            CreditAllocationBatch.idempotency_key == idempotency_key
        )
    )
    existing_batch = existing.scalar_one_or_none()
    if existing_batch is not None:
        return existing_batch

    # Bug 8 fix: reject when both are provided
    if student_profile_id is not None and student_group_id is not None:
        raise ValidationError(
            "Provide either student_profile_id or student_group_id, not both"
        )

    if student_profile_id is None and student_group_id is None:
        raise ValidationError(
            "Either student_profile_id or student_group_id must be provided"
        )

    # Determine target profiles
    target_profiles: list[uuid.UUID] = []

    if student_profile_id is not None:
        # VULN-02 fix: Verify the student has an active membership for
        # the allocating institution before granting credits, preventing
        # cross-tenant IDOR.
        mem_check = await db.execute(
            select(StudentInstitutionMembership).where(
                StudentInstitutionMembership.student_profile_id == student_profile_id,
                StudentInstitutionMembership.institution_id == institution_id,
                StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
            )
        )
        if mem_check.scalar_one_or_none() is None:
            raise ValidationError(
                "Student does not have an active membership at the specified institution"
            )
        target_profiles = [student_profile_id]
    elif student_group_id is not None:
        from app.models.session import GroupMembership, SessionEnrollment

        gm_result = await db.execute(
            select(StudentInstitutionMembership.student_profile_id)
            .select_from(GroupMembership)
            .join(
                SessionEnrollment,
                GroupMembership.session_enrollment_id == SessionEnrollment.id,
            )
            .join(
                StudentInstitutionMembership,
                SessionEnrollment.student_institution_membership_id
                == StudentInstitutionMembership.id,
            )
            .where(
                GroupMembership.student_group_id == student_group_id,
                GroupMembership.membership_status == MembershipStatus.ACTIVE,
            )
        )
        target_profiles = list(gm_result.scalars().all())

    if not target_profiles:
        raise ValidationError("No target students found for allocation")

    batch_source = (
        CreditBatchSource.TRAINER_GRANT
        if student_group_id is None
        else CreditBatchSource.GROUP_GRANT
    )

    batch = CreditAllocationBatch(
        target_institution_id=institution_id,
        target_student_profile_id=student_profile_id,
        student_group_id=student_group_id,
        batch_source=batch_source,
        allocated_by_user_id=allocated_by_user_id,
        credits_per_student=credits_per_student,
        target_count=len(target_profiles),
        batch_status=CreditBatchStatus.PROCESSING,
        idempotency_key=idempotency_key,
    )
    db.add(batch)
    await db.flush()

    # Process each student (Bug 9 fix: use savepoints so a per-row DB error
    # doesn't corrupt the session state for subsequent rows)
    failures = 0
    for sp_id in target_profiles:
        try:
            async with db.begin_nested():
                wallet = await _get_wallet_for_student(db, sp_id)
                await grant_credits(
                    db,
                    wallet.id,
                    credits_per_student,
                    batch_id=batch.id,
                    idempotency_key=f"batch-{batch.id}-student-{sp_id}",
                    created_by_user_id=allocated_by_user_id,
                    originating_institution_id=institution_id,
                )
        except Exception:
            failures += 1

    if failures == 0:
        batch.batch_status = CreditBatchStatus.COMPLETED
    elif failures < len(target_profiles):
        batch.batch_status = CreditBatchStatus.PARTIALLY_FAILED
    else:
        batch.batch_status = CreditBatchStatus.FAILED

    batch.completed_at = datetime.now(UTC)
    await db.flush()

    return batch


# ---------------------------------------------------------------------------
# 5.5  Credit policy (Super Admin)
# ---------------------------------------------------------------------------


async def create_credit_policy(
    db: AsyncSession,
    created_by_user_id: uuid.UUID,
    initial_self_service_credits: int,
    effective_from: datetime,
    effective_until: datetime | None = None,
    change_reason: str | None = None,
) -> CreditPolicyVersion:
    """Create a new credit policy version."""
    # Determine next version number
    max_ver = await db.execute(
        select(func.coalesce(func.max(CreditPolicyVersion.version_number), 0))
    )
    next_version = max_ver.scalar_one() + 1

    policy = CreditPolicyVersion(
        version_number=next_version,
        initial_self_service_credits=initial_self_service_credits,
        effective_from=effective_from,
        effective_until=effective_until,
        created_by_user_id=created_by_user_id,
        change_reason=change_reason,
    )
    db.add(policy)
    await db.flush()
    return policy


async def get_active_policy(db: AsyncSession) -> CreditPolicyVersion:
    """Get the currently active credit policy."""
    policy = await get_active_credit_policy(db)
    if policy is None:
        raise NotFoundError("CreditPolicyVersion", "active")
    return policy


# ---------------------------------------------------------------------------
# 5.6  Read endpoints
# ---------------------------------------------------------------------------


async def get_wallet_with_transactions(
    db: AsyncSession,
    student_profile_id: uuid.UUID,
    *,
    recent_limit: int = 10,
) -> tuple[StudentCreditWallet, list[CreditTransaction]]:
    """Return the wallet + recent transactions for a student."""
    wallet = await _get_wallet_for_student(db, student_profile_id)

    txn_result = await db.execute(
        select(CreditTransaction)
        .where(CreditTransaction.wallet_id == wallet.id)
        .order_by(CreditTransaction.created_at.desc())
        .limit(recent_limit)
    )
    transactions = list(txn_result.scalars().all())
    return wallet, transactions


async def list_transactions(
    db: AsyncSession,
    wallet_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[CreditTransaction], int]:
    """Paginated transaction ledger."""
    count_result = await db.execute(
        select(func.count())
        .select_from(CreditTransaction)
        .where(CreditTransaction.wallet_id == wallet_id)
    )
    total = count_result.scalar_one()

    txn_result = await db.execute(
        select(CreditTransaction)
        .where(CreditTransaction.wallet_id == wallet_id)
        .order_by(CreditTransaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    items = list(txn_result.scalars().all())
    return items, total


async def get_usage_stats(
    db: AsyncSession,
    institution_id: uuid.UUID,
) -> dict[str, int]:
    """Trainer/admin usage statistics for an institution."""
    # Total granted
    granted_result = await db.execute(
        select(func.coalesce(func.sum(CreditTransaction.credit_delta), 0)).where(
            CreditTransaction.originating_institution_id == institution_id,
            CreditTransaction.credit_delta > 0,
        )
    )
    total_granted = granted_result.scalar_one()

    # Total debited
    debited_result = await db.execute(
        select(
            func.coalesce(func.sum(func.abs(CreditTransaction.credit_delta)), 0)
        ).where(
            CreditTransaction.originating_institution_id == institution_id,
            CreditTransaction.transaction_type == CreditTransactionType.INTERVIEW_DEBIT,
        )
    )
    total_debited = debited_result.scalar_one()

    # Total refunded
    refunded_result = await db.execute(
        select(func.coalesce(func.sum(CreditTransaction.credit_delta), 0)).where(
            CreditTransaction.originating_institution_id == institution_id,
            CreditTransaction.transaction_type
            == CreditTransactionType.PLATFORM_FAILURE_REFUND,
        )
    )
    total_refunded = refunded_result.scalar_one()

    # Active wallets count (via membership)
    from app.models.identity import StudentProfile

    wallets_result = await db.execute(
        select(func.count())
        .select_from(StudentCreditWallet)
        .join(
            StudentProfile,
            StudentCreditWallet.student_profile_id == StudentProfile.id,
        )
        .join(
            StudentInstitutionMembership,
            StudentInstitutionMembership.student_profile_id == StudentProfile.id,
        )
        .where(
            StudentInstitutionMembership.institution_id == institution_id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    active_wallets = wallets_result.scalar_one()

    return {
        "total_credits_granted": int(total_granted),
        "total_credits_debited": int(total_debited),
        "total_credits_refunded": int(total_refunded),
        "active_wallets": int(active_wallets),
    }
