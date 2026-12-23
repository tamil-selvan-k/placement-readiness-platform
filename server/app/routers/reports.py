"""Phase 10 — Report and evaluation endpoints."""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user
from app.exceptions import ForbiddenError, NotFoundError
from app.models.enums import AttemptStatus, ConsentStatus, ReportStatus
from app.models.evaluation import EvaluationDimensionResult, EvaluationResult
from app.models.identity import AppUser, StudentProfile, TrainerProfile
from app.models.interview import InterviewAttempt
from app.models.recommendation import StudentRecommendation
from app.models.report import InterviewReport, ReportShareConsent
from app.schemas.evaluation import (
    ConsentCreateRequest,
    ConsentResponse,
    DimensionResultResponse,
    EvaluationResultResponse,
    RecommendationResponse,
    ReportResponse,
)

router = APIRouter(prefix="/reports", tags=["reports"])


async def _get_student_profile(db: AsyncSession, user_id: uuid.UUID) -> StudentProfile:
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    sp = result.scalar_one_or_none()
    if sp is None:
        raise NotFoundError("StudentProfile", str(user_id))
    return sp


async def _assert_owns_attempt(
    db: AsyncSession, attempt_id: str, current_user: Any
) -> InterviewAttempt:
    attempt = await db.get(InterviewAttempt, attempt_id)
    if attempt is None:
        raise NotFoundError("InterviewAttempt", attempt_id)
    sp = await _get_student_profile(db, current_user.id)
    if attempt.student_profile_id != str(sp.id):
        # Return 404, not 403 — avoids leaking that the attempt ID exists.
        raise NotFoundError("InterviewAttempt", attempt_id)
    return attempt


@router.get("/{attempt_id}", response_model=ReportResponse)
async def get_report(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: AppUser = Depends(require_active_user),
) -> ReportResponse:
    attempt = await _assert_owns_attempt(db, str(attempt_id), current_user)
    result = await db.execute(
        select(InterviewReport).where(
            InterviewReport.interview_attempt_id == str(attempt_id)
        )
    )
    report = result.scalar_one_or_none()

    # Old COMPLETED attempts that pre-date stub creation: lazily create the stub
    # and kick off the pipeline so the report page shows "generating" rather than
    # "not found".
    if report is None and attempt.attempt_status == AttemptStatus.COMPLETED:
        import logging
        log = logging.getLogger(__name__)
        report = InterviewReport(
            interview_attempt_id=str(attempt_id),
            report_status=ReportStatus.PENDING,
        )
        db.add(report)
        await db.commit()
        await db.refresh(report)
        log.info("get_report: lazily created stub for legacy attempt %s", attempt_id)
        try:
            from app.workers.arq_pool import get_arq_pool
            pool = await get_arq_pool()
            await pool.enqueue_job(
                "run_post_interview_pipeline",
                str(attempt_id),
                _job_id=f"pipeline:{attempt_id}",
            )
        except Exception:
            log.warning("get_report: failed to enqueue pipeline for %s", attempt_id, exc_info=True)

    if report is None:
        raise NotFoundError("InterviewReport", str(attempt_id))
    return ReportResponse.model_validate(report)


@router.get("/{attempt_id}/evaluations", response_model=list[EvaluationResultResponse])
async def get_evaluations(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: AppUser = Depends(require_active_user),
) -> list[EvaluationResultResponse]:
    await _assert_owns_attempt(db, str(attempt_id), current_user)
    eval_results = (
        await db.execute(
            select(EvaluationResult).where(
                EvaluationResult.interview_attempt_id == str(attempt_id)
            )
        )
    ).scalars().all()

    if not eval_results:
        return []

    # Batch-load all dimension results in a single query to avoid N+1.
    eval_ids = [er.id for er in eval_results]
    all_dims = (
        await db.execute(
            select(EvaluationDimensionResult).where(
                EvaluationDimensionResult.evaluation_result_id.in_(eval_ids)
            )
        )
    ).scalars().all()
    dims_by_eval: dict[str, list[EvaluationDimensionResult]] = {}
    for d in all_dims:
        dims_by_eval.setdefault(d.evaluation_result_id, []).append(d)

    responses: list[EvaluationResultResponse] = []
    for er in eval_results:
        er_resp = EvaluationResultResponse.model_validate(er)
        er_resp.dimensions = [
            DimensionResultResponse.model_validate(d)
            for d in dims_by_eval.get(er.id, [])
        ]
        responses.append(er_resp)

    return responses


@router.get("/{attempt_id}/recommendations", response_model=list[RecommendationResponse])
async def get_recommendations(
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: AppUser = Depends(require_active_user),
) -> list[RecommendationResponse]:
    attempt = await _assert_owns_attempt(db, str(attempt_id), current_user)
    # Outer join so that recommendations whose source_evaluation_result_id is NULL
    # (written when the technical evaluation failed or produced no result) are still
    # returned, scoped to the student who owns the attempt.
    recs = (
        await db.execute(
            select(StudentRecommendation)
            .outerjoin(
                EvaluationResult,
                EvaluationResult.id == StudentRecommendation.source_evaluation_result_id,
            )
            .where(
                or_(
                    EvaluationResult.interview_attempt_id == str(attempt_id),
                    and_(
                        StudentRecommendation.source_evaluation_result_id.is_(None),
                        StudentRecommendation.student_profile_id == str(attempt.student_profile_id),
                    ),
                )
            )
        )
    ).scalars().all()
    return [RecommendationResponse.model_validate(r) for r in recs]


@router.post("/{report_id}/consent", response_model=ConsentResponse, status_code=201)
async def grant_consent(
    report_id: uuid.UUID,
    body: ConsentCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: AppUser = Depends(require_active_user),
) -> ConsentResponse:
    report = await db.get(InterviewReport, str(report_id))
    if report is None:
        raise NotFoundError("InterviewReport", str(report_id))

    sp = await _get_student_profile(db, current_user.id)
    attempt = await db.get(InterviewAttempt, report.interview_attempt_id)
    if attempt is None or attempt.student_profile_id != str(sp.id):
        raise ForbiddenError("Not your report")

    trainer = await db.get(TrainerProfile, str(body.trainer_profile_id))
    if trainer is None:
        raise NotFoundError("TrainerProfile", str(body.trainer_profile_id))

    # VULN-05 fix: Verify the target trainer has an active scope grant for the
    # same institution as the student, preventing cross-institutional consent.
    from app.models.enums import MembershipStatus
    from app.models.institution import StudentInstitutionMembership, TrainerScopeGrant

    student_mem = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == sp.id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    student_membership = student_mem.scalar_one_or_none()
    if student_membership is None:
        raise ForbiddenError("Student has no active institution membership")

    trainer_grant = await db.execute(
        select(TrainerScopeGrant).where(
            TrainerScopeGrant.trainer_profile_id == trainer.id,
            TrainerScopeGrant.institution_id == student_membership.institution_id,
            TrainerScopeGrant.grant_status == MembershipStatus.ACTIVE,
            TrainerScopeGrant.revoked_at.is_(None),
        )
    )
    if trainer_grant.scalar_one_or_none() is None:
        raise ForbiddenError(
            "Trainer does not have an active scope grant at your institution"
        )

    consent = ReportShareConsent(
        id=str(uuid.uuid4()),
        interview_report_id=str(report_id),
        granted_by_user_id=str(current_user.id),
        trainer_profile_id=str(body.trainer_profile_id),
        consent_scope=body.consent_scope,
        consent_status=ConsentStatus.GRANTED,
    )
    db.add(consent)
    await db.commit()
    await db.refresh(consent)
    return ConsentResponse.model_validate(consent)


@router.delete("/{report_id}/consent/{consent_id}", status_code=204)
async def revoke_consent(
    report_id: uuid.UUID,
    consent_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: AppUser = Depends(require_active_user),
) -> None:
    consent = await db.get(ReportShareConsent, str(consent_id))
    if consent is None or consent.interview_report_id != str(report_id):
        raise NotFoundError("ReportShareConsent", str(consent_id))
    if str(consent.granted_by_user_id) != str(current_user.id):
        raise ForbiddenError("Not your consent")
    consent.consent_status = ConsentStatus.REVOKED
    consent.revoked_at = datetime.now(UTC)
    await db.commit()
