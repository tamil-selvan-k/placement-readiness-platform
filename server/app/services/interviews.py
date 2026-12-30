"""Interview orchestration service: assignments, attempts, questions, events (P7)."""

import contextlib
import hashlib
import logging
import random
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError, ValidationError
from app.models.enums import (
    AssignmentStatus,
    AttemptStatus,
    BankStatus,
    FundingSource,
    InterviewEventCategory,
    InterviewQuestionSource,
    InterviewQuestionStatus,
    MembershipStatus,
    QuestionBankScope,
)
from app.models.interview import (
    CandidateResponse,
    InterviewAssignment,
    InterviewAttempt,
    InterviewEvent,
    InterviewQuestion,
)
from app.models.interview_config import (
    Question,
    QuestionBank,
    QuestionBankItem,
    StudentJobTarget,
)
from app.models.session import GroupMembership, SessionEnrollment, TrainingSession
from app.schemas.ai import ClarificationDecision, FollowUpDecision, IntentClassification
from app.services.interview_state import InterviewStateManager
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Valid state machine transitions (P7.3)
# ---------------------------------------------------------------------------

_VALID_TRANSITIONS: dict[AttemptStatus, set[AttemptStatus]] = {
    AttemptStatus.CREATED: {AttemptStatus.READY, AttemptStatus.CANCELLED},
    AttemptStatus.READY: {AttemptStatus.IN_PROGRESS},
    AttemptStatus.IN_PROGRESS: {
        AttemptStatus.COMPLETED,
        AttemptStatus.PAUSED,
        AttemptStatus.FAILED,
        AttemptStatus.EXPIRED,
        AttemptStatus.CANCELLED,
    },
    AttemptStatus.PAUSED: {AttemptStatus.IN_PROGRESS, AttemptStatus.EXPIRED, AttemptStatus.COMPLETED, AttemptStatus.CANCELLED},
    AttemptStatus.COMPLETED: set(),
    AttemptStatus.FAILED: set(),
    AttemptStatus.CANCELLED: set(),
    AttemptStatus.EXPIRED: set(),
}

# Section codes enabled by configuration columns
_SECTION_CONFIG_MAP: dict[str, str] = {
    "INTRODUCTION": "communication_enabled",
    "PROJECT": "communication_enabled",
    "TECHNICAL": "technical_enabled",
    "CODING": "coding_enabled",
    "SYSTEM_DESIGN": "system_design_enabled",
    "BEHAVIOURAL": "behavioural_enabled",
}

_DEFAULT_TIME_PER_SECTION = 600  # 10 minutes

# Hardcoded opening questions — the VERY FIRST question must never call the LLM.
# One of these is chosen at random when the interview attempt is created.
_INTRO_QUESTIONS: list[str] = [
    "Tell me a little about yourself and what brings you here today.",
    "Could you walk me through your background and what you're looking for in this role?",
    "Let's start with you — tell me about yourself and your journey so far.",
    "To kick things off, could you introduce yourself and share what interests you about this opportunity?",
]


# ---------------------------------------------------------------------------
# 7.1  Interview assignments
# ---------------------------------------------------------------------------


async def create_assignment(
    db: AsyncSession,
    *,
    session_enrollment_id: uuid.UUID,
    student_profile_id: uuid.UUID | None,
    group_id: uuid.UUID | None,
    assigned_by_trainer_id: uuid.UUID,
    configuration_overrides: dict[str, Any] | None,
    scheduled_start_at: datetime | None,
    scheduled_end_at: datetime | None,
    available_until: datetime | None,
    idempotency_key: str,
) -> list[InterviewAssignment]:
    """Create one or more assignments. If group_id supplied, one per active member."""
    if student_profile_id is None and group_id is None:
        raise ValidationError("Either student_profile_id or group_id is required")

    # PRE-EXISTING-2 fix: the top-level bare-key guard has been removed.
    # For single-student assignments the per-member check inside the loop uses the
    # bare idempotency_key (len(targets)==1) and handles idempotency correctly.
    # For group assignments each member uses f"{idempotency_key}::{sp_id}", so a
    # top-level search for the bare key would either miss them all (no-op) or, on
    # a partial retry, spuriously match a single-student assignment with the same
    # key and return only that one record — hiding the remaining unprocessed members.
    # The per-member check below is the authoritative idempotency guard.

    # Validate the enrollment exists
    enroll_result = await db.execute(
        select(SessionEnrollment).where(SessionEnrollment.id == session_enrollment_id)
    )
    if enroll_result.scalar_one_or_none() is None:
        raise NotFoundError("SessionEnrollment", str(session_enrollment_id))

    targets: list[tuple[uuid.UUID, uuid.UUID | None]] = []  # (student_profile_id, group_membership_id)

    if group_id is not None:
        # Collect active group members and their student_profile_ids in a single
        # joined query — avoids N+1 sequential queries for large groups.
        from app.models.institution import StudentInstitutionMembership

        members_data_result = await db.execute(
            select(GroupMembership.id, StudentInstitutionMembership.student_profile_id)
            .join(
                SessionEnrollment,
                SessionEnrollment.id == GroupMembership.session_enrollment_id,
            )
            .join(
                StudentInstitutionMembership,
                StudentInstitutionMembership.id
                == SessionEnrollment.student_institution_membership_id,
            )
            .where(
                GroupMembership.student_group_id == group_id,
                GroupMembership.membership_status == MembershipStatus.ACTIVE,
            )
        )
        rows = members_data_result.all()
        if not rows:
            raise ValidationError("Group has no active members")
        targets = [(row.student_profile_id, row.id) for row in rows]
    else:
        assert student_profile_id is not None
        targets = [(student_profile_id, None)]

    assignments: list[InterviewAssignment] = []
    for _idx, (sp_id, gm_id) in enumerate(targets):
        key = idempotency_key if len(targets) == 1 else f"{idempotency_key}::{sp_id}"
        # Check per-student idempotency
        dup_result = await db.execute(
            select(InterviewAssignment).where(
                InterviewAssignment.idempotency_key == key
            )
        )
        existing_assign = dup_result.scalar_one_or_none()
        if existing_assign is not None:
            assignments.append(existing_assign)
            continue

        assignment = InterviewAssignment(
            session_enrollment_id=session_enrollment_id,
            student_profile_id=sp_id,
            group_membership_id=gm_id,
            assigned_by_trainer_id=assigned_by_trainer_id,
            configuration_overrides=configuration_overrides,
            assignment_status=AssignmentStatus.ASSIGNED,
            scheduled_start_at=scheduled_start_at,
            scheduled_end_at=scheduled_end_at,
            available_until=available_until,
            idempotency_key=key,
        )
        db.add(assignment)
        assignments.append(assignment)

    await db.commit()
    for a in assignments:
        if a.id is None:
            await db.refresh(a)
    return assignments


async def list_assignments(
    db: AsyncSession,
    *,
    institution_id: uuid.UUID,
    trainer_profile_id: uuid.UUID | None,
    offset: int = 0,
    limit: int = 50,
) -> list[InterviewAssignment]:
    stmt = (
        select(InterviewAssignment)
        .join(SessionEnrollment, InterviewAssignment.session_enrollment_id == SessionEnrollment.id)
        .join(TrainingSession, SessionEnrollment.training_session_id == TrainingSession.id)
        .where(TrainingSession.institution_id == institution_id)
    )
    if trainer_profile_id is not None:
        stmt = stmt.where(
            InterviewAssignment.assigned_by_trainer_id == trainer_profile_id
        )
    stmt = stmt.order_by(InterviewAssignment.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_assignment(
    db: AsyncSession, assignment_id: uuid.UUID, *, institution_id: uuid.UUID
) -> InterviewAssignment:
    result = await db.execute(
        select(InterviewAssignment)
        .join(SessionEnrollment, InterviewAssignment.session_enrollment_id == SessionEnrollment.id)
        .join(TrainingSession, SessionEnrollment.training_session_id == TrainingSession.id)
        .where(
            InterviewAssignment.id == assignment_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    a = result.scalar_one_or_none()
    if a is None:
        raise NotFoundError("InterviewAssignment", str(assignment_id))
    return a


async def update_assignment_status(
    db: AsyncSession,
    assignment_id: uuid.UUID,
    new_status: str,
    *,
    institution_id: uuid.UUID,
) -> InterviewAssignment:
    a = await get_assignment(db, assignment_id, institution_id=institution_id)
    try:
        a.assignment_status = AssignmentStatus(new_status)
    except ValueError as exc:
        raise ValidationError(f"Invalid assignment status: {new_status}") from exc
    a.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(a)
    return a


# ---------------------------------------------------------------------------
# 7.4  Interview plan generation
# ---------------------------------------------------------------------------


async def generate_interview_plan(
    config_snapshot: dict[str, Any],
    candidate_context: dict[str, Any],
    db: AsyncSession,
    *,
    institution_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """Build the interview plan from configuration snapshot + question banks.

    *institution_id* is used to tenant-scope question bank lookups: only GLOBAL
    banks and banks owned by the given institution are considered.
    """
    duration_minutes = config_snapshot.get("default_duration_minutes", 30)
    total_seconds = duration_minutes * 60
    max_fu_q = config_snapshot.get("max_followups_per_question", 5)
    max_fu_s = config_snapshot.get("max_followups_per_section", 15)
    ai_generated_slots = config_snapshot.get("ai_generated_slots_per_section", 3)
    job_role_id: str | None = config_snapshot.get("job_role_id")

    section_flags = {
        "INTRODUCTION": config_snapshot.get("communication_enabled", True),
        "PROJECT": config_snapshot.get("communication_enabled", True),
        "TECHNICAL": config_snapshot.get("technical_enabled", True),
        "CODING": config_snapshot.get("coding_enabled", True),
        "SYSTEM_DESIGN": config_snapshot.get("system_design_enabled", True),
        "BEHAVIOURAL": config_snapshot.get("behavioural_enabled", True),
    }
    enabled_sections = [s for s, enabled in section_flags.items() if enabled]
    per_section_time = total_seconds // max(len(enabled_sections), 1)

    sections: list[dict[str, Any]] = []

    # Batch-load question banks and items in two queries instead of N+1.
    bank_items_by_section: dict[str, list[str]] = {s: [] for s in enabled_sections}
    if job_role_id is not None:
        from sqlalchemy import or_

        scope_filter = or_(
            QuestionBank.scope_type == QuestionBankScope.GLOBAL,
            QuestionBank.institution_id == institution_id,
        )
        banks_result = await db.execute(
            select(QuestionBank).where(
                QuestionBank.job_role_id == uuid.UUID(job_role_id),
                QuestionBank.bank_status == BankStatus.PUBLISHED,
                scope_filter,
            )
        )
        banks = list(banks_result.scalars().all())
        if banks:
            bank_ids = [b.id for b in banks]
            items_result = await db.execute(
                select(QuestionBankItem).where(
                    QuestionBankItem.question_bank_id.in_(bank_ids),
                    QuestionBankItem.is_mandatory.is_(True),
                )
            )
            # QuestionBankItem has no section_code column, so we cannot determine
            # which interview section each question belongs to from the bank item alone.
            # Placing mandatory questions in every enabled section would duplicate them
            # across all sections (e.g. a DS&A question appearing in INTRODUCTION,
            # TECHNICAL, CODING, …).  Instead, assign them to the TECHNICAL section
            # (the most appropriate default for job-role question banks), falling back
            # to the first enabled section when TECHNICAL is not enabled.
            # Deduplicate across overlapping banks using a single global seen set.
            target_section = (
                "TECHNICAL" if "TECHNICAL" in enabled_sections else
                (enabled_sections[0] if enabled_sections else None)
            )
            seen_mandatory: set[str] = set()
            for item in items_result.scalars().all():
                q_str = str(item.question_id)
                if target_section is not None and q_str not in seen_mandatory:
                    seen_mandatory.add(q_str)
                    bank_items_by_section[target_section].append(q_str)

    for section_code in enabled_sections:
        sections.append(
            {
                "section_code": section_code,
                "mandatory_question_ids": bank_items_by_section[section_code],
                "ai_generated_slots": ai_generated_slots,
                "max_followups_per_question": max_fu_q,
                "max_followups_per_section": max_fu_s,
                "time_allocation_seconds": per_section_time,
            }
        )

    return {
        "schema_version": 1,
        "sections": sections,
        "total_time_seconds": total_seconds,
    }


# ---------------------------------------------------------------------------
# 7.2  Interview attempt creation
# ---------------------------------------------------------------------------


async def _check_eligibility(
    db: AsyncSession,
    *,
    student_profile_id: uuid.UUID,
    assignment_id: uuid.UUID | None,
) -> FundingSource:
    """Return the funding source or raise if not eligible."""

    if assignment_id is not None:
        result = await db.execute(
            select(InterviewAssignment).where(
                InterviewAssignment.id == assignment_id,
                InterviewAssignment.student_profile_id == student_profile_id,
                InterviewAssignment.assignment_status.in_(
                    [AssignmentStatus.ASSIGNED, AssignmentStatus.SCHEDULED]
                ),
            )
        )
        if result.scalar_one_or_none() is not None:
            return FundingSource.INSTITUTION

    # Check active group membership
    from app.models.institution import StudentInstitutionMembership
    from app.models.session import GroupMembership, SessionEnrollment

    gm_result = await db.execute(
        select(GroupMembership)
        .join(
            SessionEnrollment,
            SessionEnrollment.id == GroupMembership.session_enrollment_id,
        )
        .join(
            StudentInstitutionMembership,
            StudentInstitutionMembership.id == SessionEnrollment.student_institution_membership_id,
        )
        .where(
            StudentInstitutionMembership.student_profile_id == student_profile_id,
            GroupMembership.membership_status == MembershipStatus.ACTIVE,
        )
        .limit(1)
    )
    if gm_result.scalar_one_or_none() is not None:
        return FundingSource.INSTITUTION

    # Check self-service credits — row lock prevents concurrent double-spend
    from app.models.credit import StudentCreditWallet

    wallet_result = await db.execute(
        select(StudentCreditWallet)
        .where(StudentCreditWallet.student_profile_id == student_profile_id)
        .with_for_update()
    )
    wallet = wallet_result.scalar_one_or_none()
    if wallet is not None and wallet.balance_credits >= 1:
        return FundingSource.SELF_SERVICE

    raise ValidationError(
        "No active group membership, valid assignment, or sufficient self-service credits"
    )


async def start_interview(
    db: AsyncSession,
    state_manager: InterviewStateManager,
    *,
    student_profile_id: uuid.UUID,
    interview_assignment_id: uuid.UUID | None,
    student_job_target_id: uuid.UUID | None,
    configuration_scope: str,
    training_session_id: uuid.UUID | None,
    institution_id: uuid.UUID | None,
) -> InterviewAttempt:
    """Create a new interview attempt (P7.2)."""
    from app.models.identity import StudentProfile

    # IMPORTANT-3: Serialise concurrent start_interview calls for the same student
    # using a PostgreSQL advisory transaction lock keyed on the student_profile_id.
    # This prevents the TOCTOU race where two concurrent calls both pass the balance
    # check before either debit fires. The lock is automatically released at the end
    # of the transaction (pg_advisory_xact_lock is transaction-scoped).
    _lock_key = int(hashlib.md5(str(student_profile_id).encode()).hexdigest()[:16], 16) % (2**63)
    await db.execute(sa_text("SELECT pg_advisory_xact_lock(:key)"), {"key": _lock_key})

    # 1. Eligibility check
    funding_source = await _check_eligibility(
        db,
        student_profile_id=student_profile_id,
        assignment_id=interview_assignment_id,
    )

    # 2. Resolve configuration
    from app.services.interview_config import resolve_configuration

    config = await resolve_configuration(
        db,
        scope_type=configuration_scope,
        institution_id=institution_id,
        session_id=training_session_id,
    )

    # 3. Snapshot configuration
    config_snapshot: dict[str, Any] = {
        "id": str(config.id),
        "name": config.name,
        "scope_type": str(config.scope_type),
        "default_duration_minutes": config.default_duration_minutes,
        "difficulty_level": str(config.difficulty_level),
        "technical_enabled": config.technical_enabled,
        "communication_enabled": config.communication_enabled,
        "coding_enabled": config.coding_enabled,
        "system_design_enabled": config.system_design_enabled,
        "behavioural_enabled": config.behavioural_enabled,
        "core_concepts_enabled": config.core_concepts_enabled,
        "max_followups_per_question": config.max_followups_per_question,
        "max_followups_per_section": config.max_followups_per_section,
        "technical_weight": float(config.technical_weight),
        "communication_weight": float(config.communication_weight),
        "behavioural_in_overall": config.behavioural_in_overall,
    }

    # 4. Load student context
    sp_result = await db.execute(
        select(StudentProfile).where(StudentProfile.id == student_profile_id)
    )
    sp = sp_result.scalar_one_or_none()
    candidate_context: dict[str, Any] = {
        "student_profile_id": str(student_profile_id),
        "resume_data": sp.resume_data if sp else None,
    }
    if student_job_target_id is not None:
        jt_result = await db.execute(
            select(StudentJobTarget).where(StudentJobTarget.id == student_job_target_id)
        )
        jt = jt_result.scalar_one_or_none()
        if jt is not None:
            candidate_context["job_target"] = {
                "job_target_id": str(jt.id),
                "job_role_id": str(jt.job_role_id),
            }

    # 5. Generate plan (pass institution_id for tenant-scoped question bank lookup)
    plan = await generate_interview_plan(
        config_snapshot, candidate_context, db, institution_id=institution_id
    )

    # 6. Create attempt
    attempt_number = await _next_attempt_number(
        db, interview_assignment_id, student_profile_id
    )

    # Create the attempt directly in READY status so the WS handler can accept
    # the connection immediately.  Creating in CREATED then immediately updating
    # to READY required two separate commits, leaving a brief window where the
    # attempt was visible in CREATED state.
    attempt = InterviewAttempt(
        student_profile_id=student_profile_id,
        interview_assignment_id=interview_assignment_id,
        student_job_target_id=student_job_target_id,
        interview_configuration_id=config.id,
        resolved_configuration_snapshot=config_snapshot,
        funding_source=funding_source,
        attempt_number=attempt_number,
        attempt_status=AttemptStatus.READY,
        plan_schema_version=1,
        plan_generated_at=datetime.now(UTC),
        interview_plan_snapshot=plan,
        candidate_context_snapshot=candidate_context,
    )
    db.add(attempt)
    await db.flush()

    # 7. Create planned questions from each section's mandatory question bank IDs.
    # Fall back to a sensible default question per section when no bank questions exist.
    # IMPORTANT: the very first question (seq == 1) is ALWAYS taken from _INTRO_QUESTIONS
    # so the opening question is delivered without an LLM call.
    _SECTION_DEFAULTS: dict[str, str] = {
        "INTRODUCTION": "Tell me about yourself and your background.",
        "PROJECT": "Walk me through a recent project you're proud of.",
        "TECHNICAL": "Explain a technical concept you use frequently in your work.",
        "CODING": "Given a list of integers, write a function to find the two numbers that sum to a target value.",
        "SYSTEM_DESIGN": "How would you design a URL shortener service?",
        "BEHAVIOURAL": "Describe a time you had to work under pressure to meet a deadline.",
    }
    _opening_question: str = random.choice(_INTRO_QUESTIONS)
    sections = plan.get("sections", [])
    seq = 0
    for section_data in sections:
        section_code: str = section_data.get("section_code", "INTRODUCTION")
        mandatory_ids: list[str] = section_data.get("mandatory_question_ids", [])
        if mandatory_ids:
            # Fetch actual question texts from the question bank in one query.
            q_uuids = [uuid.UUID(qid) for qid in mandatory_ids]
            q_rows_result = await db.execute(
                select(Question).where(Question.id.in_(q_uuids))
            )
            q_rows = {str(r.id): r for r in q_rows_result.scalars().all()}
            for qid_str in mandatory_ids:
                q_row = q_rows.get(qid_str)
                text = q_row.question_text if q_row else _SECTION_DEFAULTS.get(section_code, "Tell me about yourself.")
                difficulty = str(q_row.difficulty_level) if q_row else "MEDIUM"
                seq += 1
                # First question ever: replace with hardcoded intro (no LLM call for opening).
                if seq == 1:
                    text = _opening_question
                    difficulty = "EASY"
                db.add(InterviewQuestion(
                    interview_attempt_id=attempt.id,
                    source_type=InterviewQuestionSource.SYSTEM_GENERATED,
                    question_text_snapshot=text,
                    difficulty_level=difficulty,
                    sequence_number=seq,
                    section_code=section_code,
                    question_status=InterviewQuestionStatus.PLANNED,
                ))
        else:
            # No bank questions — use a sensible default for this section.
            seq += 1
            # First question ever: replace with hardcoded intro (no LLM call for opening).
            question_text = _opening_question if seq == 1 else _SECTION_DEFAULTS.get(section_code, "Tell me about yourself.")
            difficulty = "EASY" if seq == 1 else "MEDIUM"
            db.add(InterviewQuestion(
                interview_attempt_id=attempt.id,
                source_type=InterviewQuestionSource.SYSTEM_GENERATED,
                question_text_snapshot=question_text,
                difficulty_level=difficulty,
                sequence_number=seq,
                section_code=section_code,
                question_status=InterviewQuestionStatus.PLANNED,
            ))
    if seq == 0:
        # Fallback: plan had no sections at all — use hardcoded intro.
        db.add(InterviewQuestion(
            interview_attempt_id=attempt.id,
            source_type=InterviewQuestionSource.SYSTEM_GENERATED,
            question_text_snapshot=_opening_question,
            difficulty_level="EASY",
            sequence_number=1,
            section_code="INTRODUCTION",
            question_status=InterviewQuestionStatus.PLANNED,
        ))

    await db.commit()
    await db.refresh(attempt)

    # 8. Initialize Redis state (best-effort — restored from DB checkpoint on reconnect)
    try:
        await state_manager.initialize(attempt.id, plan)
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning(
            "Redis unavailable; interview state will be restored from DB checkpoint on first WS connect. attempt_id=%s",
            attempt.id,
        )

    return attempt


async def _next_attempt_number(
    db: AsyncSession,
    assignment_id: uuid.UUID | None,
    student_profile_id: uuid.UUID,
) -> int:
    from sqlalchemy import func

    if assignment_id is not None:
        result = await db.execute(
            select(func.max(InterviewAttempt.attempt_number)).where(
                InterviewAttempt.interview_assignment_id == assignment_id
            )
        )
        max_num = result.scalar_one_or_none()
    else:
        result = await db.execute(
            select(func.max(InterviewAttempt.attempt_number)).where(
                InterviewAttempt.student_profile_id == student_profile_id,
                InterviewAttempt.interview_assignment_id.is_(None),
            )
        )
        max_num = result.scalar_one_or_none()
    return (max_num or 0) + 1


# ---------------------------------------------------------------------------
# 7.3  Attempt state machine
# ---------------------------------------------------------------------------


async def get_attempt(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    *,
    institution_id: uuid.UUID | None = None,
) -> InterviewAttempt:
    if institution_id is not None:
        # Scope through student institution membership so that both institution-assigned
        # and self-service attempts are visible to trainers/admins, as long as the student
        # belongs to the requested institution. The previous outer-join approach silently
        # dropped self-service attempts (interview_assignment_id IS NULL) because
        # TrainingSession was NULL and failed the equality filter.
        from app.models.institution import StudentInstitutionMembership

        result = await db.execute(
            select(InterviewAttempt)
            .join(
                StudentInstitutionMembership,
                and_(
                    StudentInstitutionMembership.student_profile_id == InterviewAttempt.student_profile_id,
                    StudentInstitutionMembership.institution_id == institution_id,
                ),
            )
            .where(InterviewAttempt.id == attempt_id)
        )
    else:
        result = await db.execute(
            select(InterviewAttempt).where(InterviewAttempt.id == attempt_id)
        )
    a = result.scalar_one_or_none()
    if a is None:
        raise NotFoundError("InterviewAttempt", str(attempt_id))
    return a


def _assert_valid_transition(
    current: AttemptStatus, target: AttemptStatus
) -> None:
    allowed = _VALID_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise ValidationError(
            f"Cannot transition attempt from {current} to {target}"
        )


async def transition_attempt(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    new_status: AttemptStatus,
    *,
    failure_category: str | None = None,
) -> InterviewAttempt:
    attempt = await get_attempt(db, attempt_id)
    _assert_valid_transition(attempt.attempt_status, new_status)
    attempt.attempt_status = new_status
    now = datetime.now(UTC)
    if new_status == AttemptStatus.IN_PROGRESS and attempt.started_at is None:
        attempt.started_at = now
    if new_status == AttemptStatus.COMPLETED:
        attempt.completed_at = now
    if new_status == AttemptStatus.FAILED and failure_category is not None:
        from app.models.enums import FailureCategory

        with contextlib.suppress(ValueError):
            attempt.failure_category = FailureCategory(failure_category)
        attempt.failure_confirmed_at = now
    await db.commit()
    await db.refresh(attempt)
    return attempt


async def list_attempts(
    db: AsyncSession,
    *,
    student_profile_id: uuid.UUID,
    offset: int = 0,
    limit: int = 50,
) -> list[InterviewAttempt]:
    result = await db.execute(
        select(InterviewAttempt)
        .where(InterviewAttempt.student_profile_id == student_profile_id)
        .order_by(InterviewAttempt.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# 7.5  Interview question management
# ---------------------------------------------------------------------------


async def deliver_next_question(
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> InterviewQuestion:
    """Advance to the next planned question and mark it DELIVERED."""
    attempt = await get_attempt(db, attempt_id)

    result = await db.execute(
        select(InterviewQuestion)
        .where(
            InterviewQuestion.interview_attempt_id == attempt_id,
            InterviewQuestion.question_status == InterviewQuestionStatus.PLANNED,
        )
        .order_by(InterviewQuestion.sequence_number)
        .limit(1)
    )
    question = result.scalar_one_or_none()
    if question is None:
        raise ValidationError("No planned questions remaining")

    now = datetime.now(UTC)
    question.question_status = InterviewQuestionStatus.DELIVERED
    question.delivered_at = now

    # First question delivered → transition to IN_PROGRESS, set timestamp
    if attempt.first_question_delivered_at is None:
        _assert_valid_transition(attempt.attempt_status, AttemptStatus.IN_PROGRESS)
        attempt.attempt_status = AttemptStatus.IN_PROGRESS
        attempt.first_question_delivered_at = now
        if attempt.started_at is None:
            attempt.started_at = now

        # Atomically persist the first delivery and its self-service credit debit.
        # If the debit fails, the question/status changes remain uncommitted and
        # the client cannot resume an unpaid IN_PROGRESS attempt.
        await debit_credit_after_first_question(db, attempt_id)

    await db.commit()
    await db.refresh(question)

    # Update Redis state
    try:
        await state_manager.update_state(
            attempt_id,
            {
                "current_section": question.section_code,
                "current_sequence": question.sequence_number,
            },
        )
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning("Redis unavailable; skipping state update for attempt_id=%s", attempt_id)

    # Record QUESTION_DELIVERED event
    await record_event(
        db,
        attempt_id=attempt_id,
        event_category=InterviewEventCategory.CONVERSATION,
        event_type="QUESTION_DELIVERED",
        payload={"question_id": str(question.id), "sequence_number": question.sequence_number},
        idempotency_key=f"qd-{question.id}",
        actor_user_id=None,
    )

    return question


async def record_response(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    *,
    input_mode: str,
    response_text: str | None,
    audio_asset_id: uuid.UUID | None,
    response_language: str | None,
    is_final: bool,
    idempotency_key: str,
) -> CandidateResponse:
    """Save a candidate response and mark the question ANSWERED."""
    # Idempotency
    existing = await db.execute(
        select(CandidateResponse).where(
            CandidateResponse.idempotency_key == idempotency_key
        )
    )
    ex = existing.scalar_one_or_none()
    if ex is not None:
        return ex

    q_result = await db.execute(
        select(InterviewQuestion).where(
            InterviewQuestion.id == question_id,
            InterviewQuestion.interview_attempt_id == attempt_id,
        )
    )
    question = q_result.scalar_one_or_none()
    if question is None:
        raise NotFoundError("InterviewQuestion", str(question_id))

    # Count revisions
    from sqlalchemy import func

    rev_result = await db.execute(
        select(func.count()).where(
            CandidateResponse.interview_question_id == question_id
        )
    )
    revision_number = (rev_result.scalar_one() or 0) + 1

    from app.models.enums import ResponseInputMode

    response = CandidateResponse(
        interview_question_id=question_id,
        revision_number=revision_number,
        input_mode=ResponseInputMode(input_mode),
        response_text=response_text,
        audio_asset_id=audio_asset_id,
        response_language=response_language,
        is_final=is_final,
        idempotency_key=idempotency_key,
        submitted_at=datetime.now(UTC),
    )
    db.add(response)

    if is_final:
        question.question_status = InterviewQuestionStatus.ANSWERED
        question.answered_at = datetime.now(UTC)

    await db.commit()
    await db.refresh(response)
    return response


async def generate_follow_up(
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    response_summary: str | None,
    delivered_question_text: str | None = None,
) -> InterviewQuestion:
    """Generate a follow-up question if within budget; otherwise advance."""
    attempt = await get_attempt(db, attempt_id)
    q_result = await db.execute(
        select(InterviewQuestion).where(
            InterviewQuestion.id == question_id,
            InterviewQuestion.interview_attempt_id == attempt_id,
        )
    )
    question = q_result.scalar_one_or_none()
    if question is None:
        raise NotFoundError("InterviewQuestion", str(question_id))

    try:
        state = await state_manager.get_state(attempt_id) or {}
    except Exception:  # noqa: BLE001
        state = {}
    fu_per_q = state.get("follow_ups_used_per_question", {})
    fu_per_s = state.get("follow_ups_used_per_section", {})
    plan = attempt.interview_plan_snapshot or {}
    sections = {s["section_code"]: s for s in plan.get("sections", [])}
    section = sections.get(question.section_code, {})
    max_per_q = section.get("max_followups_per_question", 5)
    max_per_s = section.get("max_followups_per_section", 10)

    # Redis is only a cache: its TTL or an outage must never reset hard
    # follow-up limits. Derive authoritative counts from persisted questions.
    from sqlalchemy import func

    used_q_result = await db.execute(
        select(func.count())
        .select_from(InterviewQuestion)
        .where(
            InterviewQuestion.interview_attempt_id == attempt_id,
            InterviewQuestion.parent_interview_question_id == question_id,
        )
    )
    used_q = int(used_q_result.scalar_one() or 0)

    used_s_result = await db.execute(
        select(func.count())
        .select_from(InterviewQuestion)
        .where(
            InterviewQuestion.interview_attempt_id == attempt_id,
            InterviewQuestion.section_code == question.section_code,
            InterviewQuestion.parent_interview_question_id.is_not(None),
        )
    )
    used_s = int(used_s_result.scalar_one() or 0)

    hard_budget_hit = used_q >= max_per_q or used_s >= max_per_s

    # IMPORTANT-4: The platform enforces hard budget limits — the LLM cannot override
    # them. Skip the LLM call entirely when the hard budget is exhausted to prevent
    # the LLM from using request_extra_followup to exceed configured limits.
    if hard_budget_hit:
        return await deliver_next_question(db, state_manager, attempt_id)

    # Within budget — call LLM to generate a real follow-up question.
    # llm_wants_extra is no longer consulted — the hard budget is enforced above and
    # the LLM cannot request extra follow-ups beyond the configured limit.
    follow_up_text, _llm_wants_extra = await _generate_follow_up_text(
        db=db,
        attempt_id=attempt_id,
        attempt=attempt,
        question=question,
        response_summary=response_summary,
        state_manager=state_manager,
        delivered_question_text=delivered_question_text,
    )

    # Advance if LLM declined or returned no follow-up text.
    if follow_up_text is None:
        # LLM declined — advance to next planned question
        return await deliver_next_question(db, state_manager, attempt_id)

    next_seq_result = await db.execute(
        select(InterviewQuestion)
        .where(InterviewQuestion.interview_attempt_id == attempt_id)
        .order_by(InterviewQuestion.sequence_number.desc())
        .limit(1)
    )
    last = next_seq_result.scalar_one_or_none()
    next_seq = (last.sequence_number if last else 0) + 1

    now = datetime.now(UTC)
    follow_up = InterviewQuestion(
        interview_attempt_id=attempt_id,
        parent_interview_question_id=question_id,
        source_type=InterviewQuestionSource.AI_GENERATED,
        question_text_snapshot=follow_up_text,
        difficulty_level=str(question.difficulty_level),
        sequence_number=next_seq,
        section_code=question.section_code,
        # Mark DELIVERED immediately — the question is returned to the client right now.
        # Leaving it PLANNED would allow deliver_next_question to re-deliver it before
        # the candidate answers it, causing duplicate delivery in edge cases.
        question_status=InterviewQuestionStatus.DELIVERED,
        delivered_at=now,
        follow_up_index=used_q + 1,
    )
    db.add(follow_up)
    await db.commit()
    await db.refresh(follow_up)

    # Update Redis: follow-up counters AND current position (keeps state consistent
    # with deliver_next_question which also updates current_section/current_sequence).
    fu_per_q[str(question_id)] = used_q + 1
    fu_per_s[question.section_code] = used_s + 1
    try:
        await state_manager.update_state(
            attempt_id,
            {
                "follow_ups_used_per_question": fu_per_q,
                "follow_ups_used_per_section": fu_per_s,
                "current_section": follow_up.section_code,
                "current_sequence": follow_up.sequence_number,
            },
        )
    except Exception:  # noqa: BLE001
        import logging
        logging.getLogger(__name__).warning("Redis unavailable; skipping follow-up state update for attempt_id=%s", attempt_id)

    return follow_up


async def _generate_follow_up_text(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    attempt: "InterviewAttempt",
    question: InterviewQuestion,
    response_summary: str | None,
    state_manager: InterviewStateManager | None = None,
    delivered_question_text: str | None = None,
) -> tuple[str | None, bool]:
    """Call the LLM to decide whether to follow up and what to ask.

    Returns (follow_up_text, request_extra_followup).
    - follow_up_text: the question to ask, or None if no follow-up needed.
    - request_extra_followup: True when the LLM signals it needs beyond the budget.

    LLM failure NEVER fails the interview — returns (None, False) so the caller
    advances to the next planned question.
    """
    from app.config import get_settings
    from app.models.enums import LLMOperationType
    from app.services.memory import assemble_context, update_structured_memory

    # Enrich LLM context with job role and resume data from the attempt snapshot.
    job_role_name = ""
    job_role_description = ""
    resume_summary = ""
    try:
        ctx = attempt.candidate_context_snapshot or {}
        resume_data = ctx.get("resume_data") or {}
        if isinstance(resume_data, dict):
            skills = resume_data.get("skills") or []
            experience = resume_data.get("experience") or []
            technologies = resume_data.get("technologies") or []
            parts: list[str] = []
            if skills:
                parts.append(f"Skills: {', '.join(str(s) for s in skills[:15])}")
            if technologies:
                parts.append(f"Technologies: {', '.join(str(t) for t in technologies[:10])}")
            if experience:
                parts.append(f"Experience: {len(experience)} role(s)")
            resume_summary = ". ".join(parts)
        job_target = ctx.get("job_target") or {}
        job_role_id_str = job_target.get("job_role_id")
        if job_role_id_str:
            from app.models.interview_config import JobRole
            jr_result = await db.execute(
                select(JobRole).where(JobRole.id == uuid.UUID(job_role_id_str))
            )
            jr = jr_result.scalar_one_or_none()
            if jr is not None:
                job_role_name = jr.display_name or ""
                job_role_description = jr.description or ""
    except Exception as exc:
        logger.warning("Could not enrich follow-up LLM context with job/resume data: %s", exc)

    # Retrieve rolling summary from Redis (best-effort)
    rolling_summary = ""
    if state_manager is not None:
        try:
            rolling_summary = await state_manager.get_rolling_summary(attempt_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not fetch rolling summary: %s", exc)

    # Determine remaining follow-up budget for this question from the attempt plan.
    # Subtract already-used count so the LLM sees the real remaining budget.
    remaining_followups = 5
    try:
        plan = attempt.interview_plan_snapshot or {}
        sections_map = {s["section_code"]: s for s in plan.get("sections", [])}
        section_plan = sections_map.get(question.section_code, {})
        max_per_q = section_plan.get("max_followups_per_question", 5)
        used_q = 0
        if state_manager is not None:
            try:
                state = await state_manager.get_state(attempt_id) or {}
                fu_per_q = state.get("follow_ups_used_per_question", {})
                used_q = fu_per_q.get(str(question.id), 0)
            except Exception:  # noqa: BLE001
                pass
        remaining_followups = max(0, max_per_q - used_q)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Failed to compute remaining follow-up budget for attempt_id=%s question=%s: %s",
            attempt_id, question.id, exc,
        )

    # Assemble rich context (fetches recent Q&A + covered topics from DB).
    # Use the actual question the candidate just answered (delivered_question_text) so the
    # LLM sees an accurate current_question/current_response pair.  `question` is the root
    # question kept for budget-tracking; it may differ from the last delivered follow-up.
    attempt_id_str = str(attempt_id)
    context = await assemble_context(
        db,
        attempt_id_str,
        current_question=delivered_question_text or question.question_text_snapshot,
        current_response=response_summary or "",
        job_role_name=job_role_name,
        job_role_description=job_role_description,
        resume_summary=resume_summary,
        rolling_summary=rolling_summary,
        remaining_followups=remaining_followups,
    )

    settings = get_settings()
    from app.services.llm import get_llm_service

    llm = get_llm_service(settings)

    # Sanitize user-derived content before passing to LLM prompts
    safe_resume_summary = _sanitize_prompt_field(context["resume_summary"])
    safe_rolling_summary = _sanitize_prompt_field(context["rolling_summary"])
    safe_covered_topics = _sanitize_prompt_field(context["covered_topics"])

    # Build the variables dict before token-budget truncation
    from app.services.llm import estimate_token_count

    variables: dict[str, str] = {
        "job_role_name": context["job_role_name"],
        "job_role_description": context["job_role_description"],
        "resume_summary": safe_resume_summary,
        "rolling_summary": safe_rolling_summary,
        "covered_topics": safe_covered_topics,
        "current_question": context["current_question"],
        # Cap current_response before token-budget estimation — a 50 k-char response
        # alone would exhaust the entire budget and crowd out conversation history.
        "current_response": (context["current_response"] or "")[:2000],
        "recent_qa": context["recent_qa"],
        "remaining_followups": str(context["remaining_followups"]),
    }

    # Truncate lowest-priority context if estimated prompt tokens exceed budget.
    # Drop least-important fields first so conversation history (recent_qa) is
    # preserved as long as possible — it is the primary context for the LLM.
    max_prompt_tokens = settings.LLM_MAX_PROMPT_TOKENS
    total_text = " ".join(variables.values())
    estimated = estimate_token_count(total_text)
    if estimated > max_prompt_tokens:
        for field in ("covered_topics", "rolling_summary", "recent_qa"):
            if estimated <= max_prompt_tokens:
                break
            old_val = variables[field]
            if old_val:
                freed = estimate_token_count(old_val)
                variables[field] = ""
                estimated -= freed
                logger.info(
                    "Truncated '%s' to stay within prompt token budget (estimated=%d, limit=%d)",
                    field, estimated + freed, max_prompt_tokens,
                )

    try:
        decision: FollowUpDecision = await llm.call(
            db,
            LLMOperationType.FOLLOW_UP,
            variables,
            FollowUpDecision,
            interview_attempt_id=attempt_id,
        )

        # Persist memory observations from this LLM turn (best-effort)
        try:
            mem_update = decision.memory_update
            update_dict: dict[str, list[str]] = {
                "new_covered_topics": mem_update.new_covered_topics,
                "strengths_observed": mem_update.strengths_observed,
                "weaknesses_observed": mem_update.weaknesses_observed,
                "misconceptions": mem_update.misconceptions,
                "unresolved_topics": mem_update.unresolved_topics,
            }
            await update_structured_memory(db, attempt_id_str, update_dict)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Memory update after follow-up LLM call failed: %s", exc)

        # Update rolling summary in Redis if LLM returned reasoning (best-effort)
        if state_manager is not None and decision.reasoning:
            try:
                current_summary = rolling_summary
                # Append reasoning to summary, capped at ~200 words
                new_entry = decision.reasoning.strip()
                combined = f"{current_summary} {new_entry}" if current_summary else new_entry
                words = combined.split()
                if len(words) > 200:
                    combined = " ".join(words[-200:])
                await state_manager.set_rolling_summary(attempt_id, combined)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not update rolling summary: %s", exc)

        if not decision.should_follow_up:
            logger.info(
                "LLM decided no follow-up for attempt_id=%s question=%s: %s",
                attempt_id,
                question.id,
                decision.reasoning,
            )
            return None, False

        text = decision.follow_up_text or "Can you elaborate further on your previous answer?"
        return text, decision.request_extra_followup

    except (LLMError, Exception) as exc:
        logger.warning(
            "LLM follow-up generation failed for attempt_id=%s, advancing: %s",
            attempt_id,
            exc,
        )
        return None, False


async def list_questions(
    db: AsyncSession, attempt_id: uuid.UUID
) -> list[InterviewQuestion]:
    result = await db.execute(
        select(InterviewQuestion)
        .where(InterviewQuestion.interview_attempt_id == attempt_id)
        .order_by(InterviewQuestion.sequence_number)
        .limit(500)
    )
    return list(result.scalars().all())


_INJECTION_PATTERN = re.compile(
    r"ignore\s+(all\s+|previous\s+|above\s+)?instructions?"
    r"|you\s+are\s+now"
    r"|act\s+as"
    r"|system\s*:"
    r"|assistant\s*:"
    r"|<\|"
    r"|\|>",
    re.IGNORECASE,
)


def _sanitize_prompt_field(text: str) -> str:
    """Sanitise user-derived content (resume/rolling summaries, covered topics)
    before embedding in LLM system prompts.

    Uses the same injection-pattern removal as _sanitize_candidate_input but
    allows longer content (these are summaries, not raw candidate messages).
    """
    if not text:
        return text
    text = text.strip()
    text = _INJECTION_PATTERN.sub("", text).strip()
    return text


def _sanitize_candidate_input(text: str) -> str:
    """Sanitise raw candidate text before passing it to any LLM call.

    - Strip leading/trailing whitespace
    - Truncate to 500 characters
    - Replace newlines/tabs with a space (prevent multi-line injection)
    - Remove known prompt-injection phrases (case-insensitive)
    """
    text = text.strip()
    text = text[:500]
    text = text.replace("\n", " ").replace("\r", " ").replace("\t", " ")
    text = _INJECTION_PATTERN.sub("", text).strip()
    return text


# Fixed responses for non-GENUINE intents
_RESPONSE_ANSWER_SEEKING = (
    "I can help clarify the question, but I'm not able to guide you toward the answer. "
    "Take a moment to think through what you know and give it your best shot."
)
_RESPONSE_IRRELEVANT = (
    "Let's stay focused on the interview. If you need the question rephrased, feel free to ask."
)
_RESPONSE_INJECTION = (
    "That doesn't look like a clarification request. If you need the question explained "
    "differently, please describe what part is unclear."
)


async def generate_clarification(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    candidate_text: str,
) -> str:
    """Generate a clarification/rephrasing of a question using the LLM.

    Returns the clarification text, or a fallback if the LLM fails.
    Never raises — always returns something useful to the candidate.
    """
    from app.models.enums import LLMOperationType

    # Stage 0: sanitise candidate input before any LLM call
    candidate_text = _sanitize_candidate_input(candidate_text or "")

    q_result = await db.execute(
        select(InterviewQuestion).where(
            InterviewQuestion.id == question_id,
            InterviewQuestion.interview_attempt_id == attempt_id,
        )
    )
    question = q_result.scalar_one_or_none()
    if question is None:
        return "Could you re-read the question carefully? Let me know if you need further help."

    # Stage 1: intent classifier — fast, cheap LLM call before clarification logic
    from app.services.llm import get_llm_service

    llm_classifier = get_llm_service()
    try:
        classification: IntentClassification = await llm_classifier.call(
            db,
            LLMOperationType.INTENT_CLASSIFICATION,
            {
                "question_text": question.question_text_snapshot,
                "candidate_text": candidate_text or "(No specific query provided)",
            },
            IntentClassification,
            interview_attempt_id=attempt_id,
        )
        logger.info(
            "Intent classification for attempt_id=%s question=%s: intent=%s confidence=%.2f reasoning=%s",
            attempt_id,
            question_id,
            classification.intent,
            classification.confidence,
            classification.reasoning,
        )
        if classification.intent == "ANSWER_SEEKING":
            return _RESPONSE_ANSWER_SEEKING
        if classification.intent == "IRRELEVANT":
            return _RESPONSE_IRRELEVANT
        if classification.intent == "INJECTION":
            return _RESPONSE_INJECTION
        # GENUINE — fall through to existing clarification logic
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Intent classifier failed for attempt_id=%s question=%s, treating as GENUINE: %s",
            attempt_id,
            question_id,
            exc,
        )

    # Enrich LLM context with job role and resume from the attempt snapshot.
    job_role_name = ""
    job_role_description = ""
    resume_summary = ""
    try:
        clarif_attempt = await get_attempt(db, attempt_id)
        ctx = clarif_attempt.candidate_context_snapshot or {}
        resume_data = ctx.get("resume_data") or {}
        if isinstance(resume_data, dict):
            skills = resume_data.get("skills") or []
            technologies = resume_data.get("technologies") or []
            experience = resume_data.get("experience") or []
            parts: list[str] = []
            if skills:
                parts.append(f"Skills: {', '.join(str(s) for s in skills[:15])}")
            if technologies:
                parts.append(f"Technologies: {', '.join(str(t) for t in technologies[:10])}")
            if experience:
                parts.append(f"Experience: {len(experience)} role(s)")
            resume_summary = ". ".join(parts)
        job_target = ctx.get("job_target") or {}
        job_role_id_str = job_target.get("job_role_id")
        if job_role_id_str:
            from app.models.interview_config import JobRole
            jr_result = await db.execute(
                select(JobRole).where(JobRole.id == uuid.UUID(job_role_id_str))
            )
            jr = jr_result.scalar_one_or_none()
            if jr is not None:
                job_role_name = jr.display_name or ""
                job_role_description = jr.description or ""
    except Exception as exc:
        logger.warning("Could not enrich clarification LLM context with job/resume data: %s", exc)

    from app.services.llm import get_llm_service

    llm = get_llm_service()

    # Sanitize user-derived content before passing to LLM prompts
    safe_resume_summary = _sanitize_prompt_field(resume_summary)

    try:
        decision: ClarificationDecision = await llm.call(
            db,
            LLMOperationType.CLARIFICATION,
            {
                "question_text": question.question_text_snapshot,
                "candidate_text": candidate_text or "(No specific query provided)",
                "job_role_name": job_role_name,
                "job_role_description": job_role_description,
                "resume_summary": safe_resume_summary,
            },
            ClarificationDecision,
            interview_attempt_id=attempt_id,
        )
        return decision.clarification_text or question.question_text_snapshot
    except (LLMError, Exception) as exc:
        logger.warning(
            "Clarification LLM call failed for attempt_id=%s question=%s: %s",
            attempt_id,
            question_id,
            exc,
        )
        # Fallback: return the original question text with a prompt to try again
        return (
            f"Here is the question again: {question.question_text_snapshot}\n\n"
            "Take your time — there is no single right approach."
        )


# ---------------------------------------------------------------------------
# 7.7  Context checkpointing
# ---------------------------------------------------------------------------


async def checkpoint_context(
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> None:
    """Persist current Redis state to interview_attempt.context_checkpoint."""
    try:
        state = await state_manager.get_state(attempt_id)
    except Exception:  # noqa: BLE001
        return
    if state is None:
        return
    attempt = await get_attempt(db, attempt_id)
    attempt.context_checkpoint = state
    await db.commit()


async def restore_from_checkpoint(
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> None:
    """If Redis state is missing, restore from context_checkpoint."""
    try:
        state = await state_manager.get_state(attempt_id)
    except Exception:  # noqa: BLE001
        return
    if state is not None:
        return
    attempt = await get_attempt(db, attempt_id)
    if attempt.context_checkpoint is not None:
        try:
            await state_manager.initialize(
                attempt_id,
                attempt.interview_plan_snapshot or {},
            )
            await state_manager.update_state(attempt_id, attempt.context_checkpoint)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Redis unavailable; cannot restore checkpoint for attempt_id=%s", attempt_id)


# ---------------------------------------------------------------------------
# 7.8  Interview events
# ---------------------------------------------------------------------------


async def record_event(
    db: AsyncSession,
    *,
    attempt_id: uuid.UUID,
    event_category: InterviewEventCategory,
    event_type: str,
    payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> InterviewEvent:
    """Record a single interview event with idempotency."""
    if idempotency_key is not None:
        existing = await db.execute(
            select(InterviewEvent).where(
                InterviewEvent.idempotency_key == idempotency_key,
                InterviewEvent.interview_attempt_id == attempt_id,
            )
        )
        ex = existing.scalar_one_or_none()
        if ex is not None:
            return ex

    event = InterviewEvent(
        interview_attempt_id=attempt_id,
        event_category=event_category,
        event_type=event_type,
        actor_user_id=actor_user_id,
        occurred_at=datetime.now(UTC),
        idempotency_key=idempotency_key,
        event_metadata=payload,
    )
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event


async def list_events(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 100,
) -> list[InterviewEvent]:
    result = await db.execute(
        select(InterviewEvent)
        .where(InterviewEvent.interview_attempt_id == attempt_id)
        .order_by(InterviewEvent.occurred_at)
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all())


async def debit_credit_after_first_question(
    db: AsyncSession,
    attempt_id: uuid.UUID,
) -> None:
    """Debit 1 credit (SELF_SERVICE only) after first question delivered."""
    attempt = await get_attempt(db, attempt_id)
    if attempt.funding_source != FundingSource.SELF_SERVICE:
        return
    if attempt.first_question_delivered_at is None:
        raise ValidationError("first_question_delivered_at not set — cannot debit credit")

    from app.models.credit import StudentCreditWallet
    from app.services.credit import debit_idempotently

    wallet_result = await db.execute(
        select(StudentCreditWallet).where(
            StudentCreditWallet.student_profile_id == attempt.student_profile_id
        )
    )
    wallet = wallet_result.scalar_one_or_none()
    if wallet is None:
        raise NotFoundError("StudentCreditWallet", str(attempt.student_profile_id))

    idem_key = f"interview-debit-{attempt_id}"
    await debit_idempotently(db, wallet.id, attempt_id, idem_key)
