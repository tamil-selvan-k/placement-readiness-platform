"""Phase 7 endpoints — Interview Orchestration Core."""

import uuid
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_redis, require_active_user, require_role
from app.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.enums import (
    AttemptStatus,
    InterviewEventCategory,
    MembershipStatus,
    UserRoleCode,
)
from app.models.identity import StudentProfile, TrainerProfile, UserRole
from app.models.interview import InterviewAttempt
from app.models.report import InterviewReport
from app.schemas.interviews import (
    AssignmentCreate,
    AssignmentResponse,
    AssignmentStatusPatch,
    AttemptResponse,
    AttemptStatusPatch,
    CandidateResponseResponse,
    EventCreate,
    EventResponse,
    FollowUpRequest,
    InterviewStartRequest,
    InterviewStartResponse,
    QuestionResponse,
    ResponseSubmit,
)
from app.services import interviews as svc
from app.services.interview_state import InterviewStateManager

router = APIRouter(tags=["interviews"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def _get_student_profile(db: AsyncSession, user_id: uuid.UUID) -> StudentProfile:
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    sp = result.scalar_one_or_none()
    if sp is None:
        raise NotFoundError("StudentProfile", str(user_id))
    return sp


async def _get_trainer_profile(db: AsyncSession, user_id: uuid.UUID) -> TrainerProfile:
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == user_id)
    )
    tp = result.scalar_one_or_none()
    if tp is None:
        raise NotFoundError("TrainerProfile", str(user_id))
    return tp


def _make_state_manager(redis: aioredis.Redis) -> InterviewStateManager:
    return InterviewStateManager(redis)


async def _get_user_role_codes(
    db: AsyncSession, user_id: uuid.UUID
) -> set[UserRoleCode]:
    result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.revoked_at.is_(None),
        )
    )
    return {r.role_code for r in result.scalars().all()}


async def _assert_owns_attempt(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    current_user: Any,
) -> None:
    """Raise 404 if the attempt does not belong to the current user's student profile.

    Returns 404 (not 403) intentionally — avoids leaking that the attempt exists.
    SUPER_ADMIN bypasses ownership; they can access any attempt for support purposes.
    """
    role_codes = await _get_user_role_codes(db, current_user.id)
    if UserRoleCode.SUPER_ADMIN in role_codes:
        return

    sp = await _get_student_profile(db, current_user.id)
    result = await db.execute(
        select(InterviewAttempt).where(
            InterviewAttempt.id == attempt_id,
            InterviewAttempt.student_profile_id == sp.id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise NotFoundError("InterviewAttempt", str(attempt_id))


# ---------------------------------------------------------------------------
# 7.1  Assignment endpoints
# ---------------------------------------------------------------------------


@router.post("/interviews/assign", response_model=list[AssignmentResponse], status_code=201)
async def assign_interview(
    data: AssignmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_role(UserRoleCode.ADMIN, UserRoleCode.SUPER_ADMIN)),
) -> list[AssignmentResponse]:
    trainer_profile = await _get_trainer_profile(db, current_user.id)
    assignments = await svc.create_assignment(
        db,
        session_enrollment_id=data.session_enrollment_id,
        student_profile_id=data.student_profile_id,
        group_id=data.group_id,
        assigned_by_trainer_id=trainer_profile.id,
        configuration_overrides=data.configuration_overrides,
        scheduled_start_at=data.scheduled_start_at,
        scheduled_end_at=data.scheduled_end_at,
        available_until=data.available_until,
        idempotency_key=data.idempotency_key,
    )
    return [AssignmentResponse.model_validate(a) for a in assignments]


@router.get("/interviews/assignments", response_model=list[AssignmentResponse])
async def list_assignments(
    institution_id: uuid.UUID = Query(...),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_role(UserRoleCode.ADMIN, UserRoleCode.SUPER_ADMIN)),
) -> list[AssignmentResponse]:
    from app.routers.sessions import _get_trainer_institution
    await _get_trainer_institution(db, current_user, institution_id)
    trainer_profile = await _get_trainer_profile(db, current_user.id)
    assignments = await svc.list_assignments(
        db,
        institution_id=institution_id,
        trainer_profile_id=trainer_profile.id,
        offset=offset,
        limit=limit,
    )
    return [AssignmentResponse.model_validate(a) for a in assignments]


@router.get("/interviews/assignments/{assignment_id}", response_model=AssignmentResponse)
async def get_assignment(
    assignment_id: uuid.UUID,
    institution_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> AssignmentResponse:
    from app.routers.sessions import _get_trainer_institution
    await _get_trainer_institution(db, current_user, institution_id)
    a = await svc.get_assignment(db, assignment_id, institution_id=institution_id)
    return AssignmentResponse.model_validate(a)


@router.patch("/interviews/assignments/{assignment_id}", response_model=AssignmentResponse)
async def patch_assignment(
    assignment_id: uuid.UUID,
    data: AssignmentStatusPatch,
    institution_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_role(UserRoleCode.ADMIN, UserRoleCode.SUPER_ADMIN)),
) -> AssignmentResponse:
    from app.routers.sessions import _get_trainer_institution
    await _get_trainer_institution(db, current_user, institution_id)
    a = await svc.update_assignment_status(
        db, assignment_id, data.assignment_status, institution_id=institution_id
    )
    return AssignmentResponse.model_validate(a)


# ---------------------------------------------------------------------------
# 7.2  Attempt creation
# ---------------------------------------------------------------------------


@router.post("/interviews/start", response_model=InterviewStartResponse, status_code=201)
async def start_interview(
    data: InterviewStartRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: Any = Depends(require_active_user),
) -> InterviewStartResponse:
    sp = await _get_student_profile(db, current_user.id)
    # Resolve institution_id from student profile membership
    institution_id: uuid.UUID | None = None
    from app.models.institution import StudentInstitutionMembership

    sim_result = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == sp.id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
        .limit(1)
    )
    sim = sim_result.scalar_one_or_none()
    if sim is not None:
        institution_id = sim.institution_id

    state_manager = _make_state_manager(redis)
    attempt = await svc.start_interview(
        db,
        state_manager,
        student_profile_id=sp.id,
        interview_assignment_id=data.interview_assignment_id,
        student_job_target_id=data.student_job_target_id,
        configuration_scope=data.configuration_scope,
        training_session_id=data.training_session_id,
        institution_id=institution_id,
    )

    redis_state = await state_manager.get_state(attempt.id) or {}
    plan = attempt.interview_plan_snapshot or {}
    sections = [s["section_code"] for s in plan.get("sections", [])]

    return InterviewStartResponse(
        attempt_id=attempt.id,
        attempt_status=str(attempt.attempt_status),
        current_section=redis_state.get("current_section", "INTRODUCTION"),
        current_sequence=redis_state.get("current_sequence", 1),
        plan_sections=sections,
        created_at=attempt.created_at,
    )


# ---------------------------------------------------------------------------
# 7.3  Attempt read/list/status
# ---------------------------------------------------------------------------


@router.get("/interviews/", response_model=list[AttemptResponse])
async def list_my_attempts(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> list[AttemptResponse]:
    sp = await _get_student_profile(db, current_user.id)
    attempts = await svc.list_attempts(db, student_profile_id=sp.id, offset=offset, limit=limit)

    # Fetch report statuses in a single IN query so the list can show report readiness.
    attempt_ids = [a.id for a in attempts]
    report_statuses: dict[str, str] = {}
    if attempt_ids:
        rows = await db.execute(
            select(InterviewReport.interview_attempt_id, InterviewReport.report_status).where(
                InterviewReport.interview_attempt_id.in_(attempt_ids)
            )
        )
        report_statuses = {str(r.interview_attempt_id): str(r.report_status) for r in rows}

    result: list[AttemptResponse] = []
    for a in attempts:
        resp = AttemptResponse.model_validate(a)
        resp.report_status = report_statuses.get(str(a.id))
        result.append(resp)
    return result


@router.get("/interviews/{attempt_id}", response_model=AttemptResponse)
async def get_attempt(
    attempt_id: uuid.UUID,
    institution_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> AttemptResponse:
    role_codes = await _get_user_role_codes(db, current_user.id)

    # SUPER_ADMIN: unrestricted access, no institution scoping required.
    if UserRoleCode.SUPER_ADMIN in role_codes:
        attempt = await svc.get_attempt(db, attempt_id)
        return AttemptResponse.model_validate(attempt)

    # STUDENT path: ownership check — institution_id not required.
    # Route by role, not by profile existence, to avoid dual-role users being
    # silently downgraded to the student path and losing trainer-scoped access.
    if UserRoleCode.STUDENT in role_codes:
        sp_result = await db.execute(
            select(StudentProfile).where(StudentProfile.user_id == current_user.id)
        )
        sp = sp_result.scalar_one_or_none()
        if sp is not None:
            result = await db.execute(
                select(InterviewAttempt).where(
                    InterviewAttempt.id == attempt_id,
                    InterviewAttempt.student_profile_id == sp.id,
                )
            )
            student_attempt = result.scalar_one_or_none()
            if student_attempt is None:
                raise NotFoundError("InterviewAttempt", str(attempt_id))
            return AttemptResponse.model_validate(student_attempt)

    # ADMIN / trainer path: institution_id required for tenant scoping.
    if institution_id is None:
        raise ForbiddenError("institution_id is required for trainer access")
    attempt = await svc.get_attempt(db, attempt_id, institution_id=institution_id)
    return AttemptResponse.model_validate(attempt)


@router.patch("/interviews/{attempt_id}/status", response_model=AttemptResponse)
async def patch_attempt_status(
    attempt_id: uuid.UUID,
    data: AttemptStatusPatch,
    institution_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> AttemptResponse:
    role_codes = await _get_user_role_codes(db, current_user.id)
    if UserRoleCode.SUPER_ADMIN not in role_codes:
        if UserRoleCode.STUDENT in role_codes:
            await _assert_owns_attempt(db, attempt_id, current_user)
        else:
            # ADMIN/trainer: institution_id required to scope the target attempt.
            if institution_id is None:
                raise ForbiddenError("institution_id is required for trainer access")
            await svc.get_attempt(db, attempt_id, institution_id=institution_id)
    try:
        new_status = AttemptStatus(data.attempt_status)
    except ValueError as exc:
        raise ValidationError(f"Invalid attempt status: {data.attempt_status}") from exc

    # IN_PROGRESS is an internal-only transition driven by deliver_next_question;
    # allowing it via PATCH would leave first_question_delivered_at unset and
    # break the credit-debit gate (CLAUDE.md non-negotiable rule).
    # COMPLETED is an internal-only transition driven by the WebSocket
    # INTERVIEW_COMPLETE_REQUEST message path, which runs the evaluation pipeline.
    # Allowing COMPLETED via PATCH would skip evaluation entirely (V-06).
    _CLIENT_ALLOWED = {AttemptStatus.CANCELLED, AttemptStatus.PAUSED}
    if new_status not in _CLIENT_ALLOWED:
        raise ValidationError(
            f"Status '{new_status}' cannot be set via this endpoint. "
            "Allowed: CANCELLED, PAUSED."
        )

    attempt = await svc.transition_attempt(
        db, attempt_id, new_status, failure_category=data.failure_category
    )
    return AttemptResponse.model_validate(attempt)


# ---------------------------------------------------------------------------
# 7.5  Question endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/interviews/{attempt_id}/questions/next",
    response_model=QuestionResponse,
)
async def deliver_next_question(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: Any = Depends(require_active_user),
) -> QuestionResponse:
    await _assert_owns_attempt(db, attempt_id, current_user)
    state_manager = _make_state_manager(redis)
    await svc.restore_from_checkpoint(db, state_manager, attempt_id)
    question = await svc.deliver_next_question(db, state_manager, attempt_id)
    # Debit credit after first question delivered
    await svc.debit_credit_after_first_question(db, attempt_id)
    return QuestionResponse.model_validate(question)


@router.get("/interviews/{attempt_id}/questions", response_model=list[QuestionResponse])
async def list_questions(
    attempt_id: uuid.UUID,
    institution_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> list[QuestionResponse]:
    role_codes = await _get_user_role_codes(db, current_user.id)
    if UserRoleCode.SUPER_ADMIN not in role_codes:
        if UserRoleCode.STUDENT in role_codes:
            await _assert_owns_attempt(db, attempt_id, current_user)
        else:
            if institution_id is None:
                raise ForbiddenError("institution_id is required for trainer access")
            await svc.get_attempt(db, attempt_id, institution_id=institution_id)
    questions = await svc.list_questions(db, attempt_id)
    return [QuestionResponse.model_validate(q) for q in questions]


@router.post(
    "/interviews/{attempt_id}/questions/{question_id}/respond",
    response_model=CandidateResponseResponse,
    status_code=201,
)
async def submit_response(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    data: ResponseSubmit,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> CandidateResponseResponse:
    await _assert_owns_attempt(db, attempt_id, current_user)
    response = await svc.record_response(
        db,
        attempt_id,
        question_id,
        input_mode=data.input_mode,
        response_text=data.response_text,
        audio_asset_id=data.audio_asset_id,
        response_language=data.response_language,
        is_final=data.is_final,
        idempotency_key=data.idempotency_key,
    )
    # Populate episodic memory so REST-path follow-up calls have conversation context.
    # Mirror of the WS handler's record_qa_pair call — best-effort, never fails the response.
    if data.response_text and data.is_final:
        try:
            from sqlalchemy import select as _select

            from app.models.interview import InterviewQuestion as _IQ
            from app.services.memory import record_qa_pair as _record_qa_pair

            q_res = await db.execute(
                _select(_IQ).where(
                    _IQ.id == question_id,
                    _IQ.interview_attempt_id == attempt_id,
                )
            )
            q_obj = q_res.scalar_one_or_none()
            if q_obj is not None:
                await _record_qa_pair(
                    db,
                    attempt_id=str(attempt_id),
                    question_text=q_obj.question_text_snapshot,
                    response_text=data.response_text,
                    section_code=q_obj.section_code,
                )
        except Exception:  # noqa: BLE001
            pass  # episodic memory failure must never surface to the client
    return CandidateResponseResponse.model_validate(response)


@router.post(
    "/interviews/{attempt_id}/questions/{question_id}/follow-up",
    response_model=QuestionResponse,
    status_code=201,
)
async def generate_follow_up(
    attempt_id: uuid.UUID,
    question_id: uuid.UUID,
    data: FollowUpRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: Any = Depends(require_active_user),
) -> QuestionResponse:
    await _assert_owns_attempt(db, attempt_id, current_user)
    state_manager = _make_state_manager(redis)
    question = await svc.generate_follow_up(
        db, state_manager, attempt_id, question_id, data.response_summary
    )
    return QuestionResponse.model_validate(question)


# ---------------------------------------------------------------------------
# 7.7  Checkpoint
# ---------------------------------------------------------------------------


@router.post("/interviews/{attempt_id}/checkpoint", status_code=204)
async def checkpoint(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: Any = Depends(require_active_user),
) -> None:
    await _assert_owns_attempt(db, attempt_id, current_user)
    state_manager = _make_state_manager(redis)
    await svc.checkpoint_context(db, state_manager, attempt_id)


# ---------------------------------------------------------------------------
# 7.8  Event endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/interviews/{attempt_id}/events",
    response_model=EventResponse,
    status_code=201,
)
async def record_event(
    attempt_id: uuid.UUID,
    data: EventCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> EventResponse:
    await _assert_owns_attempt(db, attempt_id, current_user)
    try:
        category = InterviewEventCategory(data.event_category)
    except ValueError as exc:
        raise ValidationError(f"Invalid event category: {data.event_category}") from exc

    event = await svc.record_event(
        db,
        attempt_id=attempt_id,
        event_category=category,
        event_type=data.event_type,
        payload=data.event_metadata,
        idempotency_key=data.idempotency_key,
        actor_user_id=current_user.id,
    )
    return EventResponse.model_validate(event)


@router.get("/interviews/{attempt_id}/events", response_model=list[EventResponse])
async def list_events(
    attempt_id: uuid.UUID,
    institution_id: uuid.UUID | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> list[EventResponse]:
    role_codes = await _get_user_role_codes(db, current_user.id)
    if UserRoleCode.SUPER_ADMIN not in role_codes:
        if UserRoleCode.STUDENT in role_codes:
            await _assert_owns_attempt(db, attempt_id, current_user)
        else:
            if institution_id is None:
                raise ForbiddenError("institution_id is required for trainer access")
            await svc.get_attempt(db, attempt_id, institution_id=institution_id)
    events = await svc.list_events(db, attempt_id, offset=offset, limit=limit)
    return [EventResponse.model_validate(e) for e in events]


# ---------------------------------------------------------------------------
# 9.8  Transcription endpoint
# ---------------------------------------------------------------------------


@router.get(
    "/interviews/{attempt_id}/transcription",
    response_model=list[Any],
    tags=["interviews"],
)
async def get_transcription(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> list[Any]:
    """Return transcription jobs and speech metrics for all responses in an attempt."""
    from app.models.ai import TranscriptionJob
    from app.models.interview import CandidateResponse, InterviewQuestion
    from app.schemas.ai import TranscriptionJobResponse

    await _assert_owns_attempt(db, attempt_id, current_user)

    result = await db.execute(
        select(TranscriptionJob)
        .join(
            CandidateResponse,
            TranscriptionJob.candidate_response_id == CandidateResponse.id,
        )
        .join(
            InterviewQuestion,
            CandidateResponse.interview_question_id == InterviewQuestion.id,
        )
        .where(InterviewQuestion.interview_attempt_id == attempt_id)
    )
    jobs = list(result.scalars().all())
    return [TranscriptionJobResponse.model_validate(j) for j in jobs]
