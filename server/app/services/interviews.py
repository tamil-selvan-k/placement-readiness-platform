"""Interview orchestration service: assignments, attempts, questions, events (P7)."""

import contextlib
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, select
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
    QuestionBank,
    QuestionBankItem,
    StudentJobTarget,
)
from app.models.session import GroupMembership, SessionEnrollment, TrainingSession
from app.schemas.ai import FollowUpDecision
from app.services.interview_state import InterviewStateManager
from app.services.llm import LLMError, LLMService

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
    AttemptStatus.PAUSED: {AttemptStatus.IN_PROGRESS, AttemptStatus.EXPIRED},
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

    # Idempotency: return existing if the same key already exists
    existing_result = await db.execute(
        select(InterviewAssignment).where(
            InterviewAssignment.idempotency_key == idempotency_key
        )
    )
    existing = existing_result.scalar_one_or_none()
    if existing is not None:
        return [existing]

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
    max_fu_q = config_snapshot.get("max_followups_per_question", 2)
    max_fu_s = config_snapshot.get("max_followups_per_section", 4)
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
                "ai_generated_slots": 2,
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

    # 7. Create first question placeholder
    sections = plan.get("sections", [])
    first_section = sections[0]["section_code"] if sections else "INTRODUCTION"
    first_q = InterviewQuestion(
        interview_attempt_id=attempt.id,
        source_type=InterviewQuestionSource.SYSTEM_GENERATED,
        question_text_snapshot="[Pending delivery]",
        difficulty_level="MEDIUM",
        sequence_number=1,
        section_code=first_section,
        question_status=InterviewQuestionStatus.PLANNED,
    )
    db.add(first_q)

    await db.commit()
    await db.refresh(attempt)

    # 8. Initialize Redis state
    await state_manager.initialize(attempt.id, plan)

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

    await db.commit()
    await db.refresh(question)

    # Update Redis state
    await state_manager.update_state(
        attempt_id,
        {
            "current_section": question.section_code,
            "current_sequence": question.sequence_number,
        },
    )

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

    state = await state_manager.get_state(attempt_id) or {}
    fu_per_q = state.get("follow_ups_used_per_question", {})
    fu_per_s = state.get("follow_ups_used_per_section", {})
    plan = attempt.interview_plan_snapshot or {}
    sections = {s["section_code"]: s for s in plan.get("sections", [])}
    section = sections.get(question.section_code, {})
    max_per_q = section.get("max_followups_per_question", 2)
    max_per_s = section.get("max_followups_per_section", 4)

    used_q = fu_per_q.get(str(question_id), 0)
    used_s = fu_per_s.get(question.section_code, 0)

    if used_q >= max_per_q or used_s >= max_per_s:
        # Budget exhausted — advance to next planned question
        return await deliver_next_question(db, state_manager, attempt_id)

    # Within budget — call LLM to generate a real follow-up question
    follow_up_text = await _generate_follow_up_text(
        db=db,
        attempt_id=attempt_id,
        question=question,
        response_summary=response_summary,
    )

    if follow_up_text is None:
        # LLM said no follow-up, or failed — advance to next planned question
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
    await state_manager.update_state(
        attempt_id,
        {
            "follow_ups_used_per_question": fu_per_q,
            "follow_ups_used_per_section": fu_per_s,
            "current_section": follow_up.section_code,
            "current_sequence": follow_up.sequence_number,
        },
    )

    return follow_up


async def _generate_follow_up_text(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    question: InterviewQuestion,
    response_summary: str | None,
) -> str | None:
    """Call the LLM to decide whether to follow up and what to ask.

    Returns the follow-up question text if the LLM says to follow up,
    or None if the LLM says no follow-up is needed or if the LLM call fails.

    LLM failure NEVER fails the interview — returns None so the caller
    advances to the next planned question.
    """
    from app.config import get_settings
    from app.models.enums import LLMOperationType

    # Collect last 3 prior responses in this section for context
    prior_responses: list[str] = []
    try:
        pr_result = await db.execute(
            select(CandidateResponse)
            .join(InterviewQuestion, CandidateResponse.interview_question_id == InterviewQuestion.id)
            .where(
                InterviewQuestion.interview_attempt_id == attempt_id,
                InterviewQuestion.section_code == question.section_code,
                CandidateResponse.is_final.is_(True),
            )
            .order_by(CandidateResponse.submitted_at.desc())
            .limit(3)
        )
        prior_responses = [r.response_text or "" for r in pr_result.scalars().all()]
    except Exception as exc:
        logger.warning("Could not fetch prior responses for follow-up context: %s", exc)

    settings = get_settings()
    llm = LLMService(settings)

    try:
        decision: FollowUpDecision = await llm.call(
            db,
            LLMOperationType.FOLLOW_UP,
            {
                "question_text": question.question_text_snapshot,
                "response_text": response_summary or "",
                "prior_responses": "; ".join(prior_responses),
            },
            FollowUpDecision,
            interview_attempt_id=attempt_id,
        )

        if not decision.should_follow_up:
            logger.info(
                "LLM decided no follow-up for attempt_id=%s question=%s: %s",
                attempt_id,
                question.id,
                decision.reasoning,
            )
            return None

        return decision.follow_up_text or "Can you elaborate further on your previous answer?"

    except (LLMError, Exception) as exc:
        logger.warning(
            "LLM follow-up generation failed for attempt_id=%s, advancing: %s",
            attempt_id,
            exc,
        )
        return None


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


# ---------------------------------------------------------------------------
# 7.7  Context checkpointing
# ---------------------------------------------------------------------------


async def checkpoint_context(
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> None:
    """Persist current Redis state to interview_attempt.context_checkpoint."""
    state = await state_manager.get_state(attempt_id)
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
    state = await state_manager.get_state(attempt_id)
    if state is not None:
        return
    attempt = await get_attempt(db, attempt_id)
    if attempt.context_checkpoint is not None:
        await state_manager.initialize(
            attempt_id,
            attempt.interview_plan_snapshot or {},
        )
        await state_manager.update_state(attempt_id, attempt.context_checkpoint)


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
