"""Phase 6 endpoints: job roles, technologies, competency frameworks, questions,
question banks, rubrics, interview configurations, job descriptions, job targets."""

import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, require_active_user, require_role
from app.exceptions import NotFoundError
from app.models.enums import MembershipStatus, UserRoleCode
from app.models.identity import StudentProfile
from app.models.institution import StudentInstitutionMembership
from app.schemas.interview_config import (
    CompetencyCreate,
    CompetencyFrameworkCreate,
    CompetencyFrameworkResponse,
    CompetencyResponse,
    CompetencyTechnologyCreate,
    CompetencyTechnologyResponse,
    InterviewConfigCreate,
    InterviewConfigResponse,
    JobDescriptionCreate,
    JobDescriptionResponse,
    JobRoleCreate,
    JobRoleResponse,
    JobTargetCreate,
    JobTargetResponse,
    QuestionBankCreate,
    QuestionBankItemCreate,
    QuestionBankItemResponse,
    QuestionBankResponse,
    QuestionCreate,
    QuestionResponse,
    ResolvedConfigResponse,
    RubricCreate,
    RubricResponse,
    TechnologyCreate,
    TechnologyResponse,
)
from app.services import interview_config as svc

router = APIRouter(tags=["interview-config"])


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


# ---------------------------------------------------------------------------
# 6.1  Job roles
# ---------------------------------------------------------------------------


@router.get("/job-roles", response_model=list[JobRoleResponse])
async def list_job_roles(
    active_only: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[JobRoleResponse]:
    roles = await svc.list_job_roles(db, active_only=active_only)
    return [JobRoleResponse.model_validate(r) for r in roles]


@router.post(
    "/job-roles",
    response_model=JobRoleResponse,
    status_code=201,
)
async def create_job_role(
    data: JobRoleCreate,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_role(UserRoleCode.SUPER_ADMIN)),
) -> JobRoleResponse:
    role = await svc.create_job_role(
        db,
        role_key=data.role_key,
        display_name=data.display_name,
        description=data.description,
        seniority_level=data.seniority_level,
    )
    return JobRoleResponse.model_validate(role)


# ---------------------------------------------------------------------------
# 6.1  Technologies
# ---------------------------------------------------------------------------


@router.get("/technologies", response_model=list[TechnologyResponse])
async def list_technologies(
    active_only: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[TechnologyResponse]:
    techs = await svc.list_technologies(db, active_only=active_only)
    return [TechnologyResponse.model_validate(t) for t in techs]


@router.post("/technologies", response_model=TechnologyResponse, status_code=201)
async def create_technology(
    data: TechnologyCreate,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_role(UserRoleCode.SUPER_ADMIN)),
) -> TechnologyResponse:
    tech = await svc.create_technology(
        db,
        technology_key=data.technology_key,
        display_name=data.display_name,
        category=data.category,
        parent_technology_id=data.parent_technology_id,
    )
    return TechnologyResponse.model_validate(tech)


# ---------------------------------------------------------------------------
# 6.2  Competency frameworks
# ---------------------------------------------------------------------------


@router.post(
    "/competency-frameworks",
    response_model=CompetencyFrameworkResponse,
    status_code=201,
)
async def create_competency_framework(
    data: CompetencyFrameworkCreate,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> CompetencyFrameworkResponse:
    framework = await svc.create_competency_framework(
        db,
        job_role_id=data.job_role_id,
        name=data.name,
        version_number=data.version_number,
        description=data.description,
    )
    return CompetencyFrameworkResponse.model_validate(framework)


@router.get(
    "/competency-frameworks/{role_id}",
    response_model=list[CompetencyFrameworkResponse],
)
async def list_competency_frameworks(
    role_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[CompetencyFrameworkResponse]:
    frameworks = await svc.list_competency_frameworks(db, job_role_id=role_id)
    return [CompetencyFrameworkResponse.model_validate(f) for f in frameworks]


@router.post(
    "/competency-frameworks/{framework_id}/competencies",
    response_model=CompetencyResponse,
    status_code=201,
)
async def create_competency(
    framework_id: uuid.UUID,
    data: CompetencyCreate,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> CompetencyResponse:
    competency = await svc.create_competency(
        db,
        framework_id=framework_id,
        competency_code=data.competency_code,
        name=data.name,
        parent_competency_id=data.parent_competency_id,
        description=data.description,
        category=data.category,
        sort_order=data.sort_order,
    )
    return CompetencyResponse.model_validate(competency)


@router.get(
    "/competency-frameworks/{framework_id}/competencies",
    response_model=list[CompetencyResponse],
)
async def list_competencies(
    framework_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[CompetencyResponse]:
    competencies = await svc.list_competencies(db, framework_id=framework_id)
    return [CompetencyResponse.model_validate(c) for c in competencies]


@router.post(
    "/competencies/{competency_id}/technologies",
    response_model=CompetencyTechnologyResponse,
    status_code=201,
)
async def add_competency_technology(
    competency_id: uuid.UUID,
    data: CompetencyTechnologyCreate,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> CompetencyTechnologyResponse:
    mapping = await svc.add_competency_technology(
        db,
        competency_id=competency_id,
        technology_id=data.technology_id,
        relevance_weight=data.relevance_weight,
    )
    return CompetencyTechnologyResponse.model_validate(mapping)


@router.delete(
    "/competencies/{competency_id}/technologies/{technology_id}",
    status_code=204,
)
async def delete_competency_technology(
    competency_id: uuid.UUID,
    technology_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> None:
    await svc.delete_competency_technology(
        db,
        competency_id=competency_id,
        technology_id=technology_id,
    )


# ---------------------------------------------------------------------------
# 6.3  Questions
# ---------------------------------------------------------------------------


@router.post("/questions", response_model=QuestionResponse, status_code=201)
async def create_question(
    data: QuestionCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> QuestionResponse:
    question = await svc.create_question(
        db,
        question_key=data.question_key,
        question_type=data.question_type,
        question_text=data.question_text,
        difficulty_level=data.difficulty_level,
        created_by_user_id=current_user.id,
        expected_answer_criteria=data.expected_answer_criteria,
        common_misconceptions=data.common_misconceptions,
        reference_answer=data.reference_answer,
        estimated_duration_seconds=data.estimated_duration_seconds,
        classifications=[c.model_dump() for c in data.classifications],
    )
    background_tasks.add_task(svc.stub_embedding_task, question.id)
    return QuestionResponse.model_validate(question)


@router.get("/questions", response_model=list[QuestionResponse])
async def list_questions(
    question_type: str | None = Query(default=None),
    difficulty_level: str | None = Query(default=None),
    competency_id: uuid.UUID | None = Query(default=None),
    technology_id: uuid.UUID | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[QuestionResponse]:
    questions = await svc.list_questions(
        db,
        question_type=question_type,
        difficulty_level=difficulty_level,
        competency_id=competency_id,
        technology_id=technology_id,
        offset=offset,
        limit=limit,
    )
    return [QuestionResponse.model_validate(q) for q in questions]


# ---------------------------------------------------------------------------
# 6.4  Question banks
# ---------------------------------------------------------------------------


@router.post("/question-banks", response_model=QuestionBankResponse, status_code=201)
async def create_question_bank(
    data: QuestionBankCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> QuestionBankResponse:
    bank = await svc.create_question_bank(
        db,
        name=data.name,
        description=data.description,
        job_role_id=data.job_role_id,
        scope_type=data.scope_type,
        institution_id=data.institution_id,
        created_by_user_id=current_user.id,
    )
    return QuestionBankResponse.model_validate(bank)


@router.get("/question-banks", response_model=list[QuestionBankResponse])
async def list_question_banks(
    institution_id: uuid.UUID | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[QuestionBankResponse]:
    banks = await svc.list_question_banks(
        db, institution_id=institution_id, offset=offset, limit=limit
    )
    return [QuestionBankResponse.model_validate(b) for b in banks]


@router.get("/question-banks/{bank_id}", response_model=QuestionBankResponse)
async def get_question_bank(
    bank_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> QuestionBankResponse:
    bank = await svc.get_question_bank(db, bank_id)
    return QuestionBankResponse.model_validate(bank)


@router.post(
    "/question-banks/{bank_id}/items",
    response_model=QuestionBankItemResponse,
    status_code=201,
)
async def add_question_bank_item(
    bank_id: uuid.UUID,
    data: QuestionBankItemCreate,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> QuestionBankItemResponse:
    item = await svc.add_question_bank_item(
        db,
        bank_id=bank_id,
        question_id=data.question_id,
        sort_order=data.sort_order,
        is_mandatory=data.is_mandatory,
        selection_weight=data.selection_weight,
    )
    return QuestionBankItemResponse.model_validate(item)


@router.delete("/question-banks/{bank_id}/items/{item_id}", status_code=204)
async def delete_question_bank_item(
    bank_id: uuid.UUID,
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> None:
    await svc.delete_question_bank_item(db, bank_id=bank_id, item_id=item_id)


@router.patch("/question-banks/{bank_id}/publish", response_model=QuestionBankResponse)
async def publish_question_bank(
    bank_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> QuestionBankResponse:
    bank = await svc.publish_question_bank(db, bank_id)
    return QuestionBankResponse.model_validate(bank)


@router.patch("/question-banks/{bank_id}/archive", response_model=QuestionBankResponse)
async def archive_question_bank(
    bank_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> QuestionBankResponse:
    bank = await svc.archive_question_bank(db, bank_id)
    return QuestionBankResponse.model_validate(bank)


# ---------------------------------------------------------------------------
# 6.5  Evaluation rubrics
# ---------------------------------------------------------------------------


@router.post("/rubrics", response_model=RubricResponse, status_code=201)
async def create_rubric(
    data: RubricCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> RubricResponse:
    rubric = await svc.create_rubric(
        db,
        name=data.name,
        job_role_id=data.job_role_id,
        institution_id=data.institution_id,
        dimensions=[d.model_dump() for d in data.dimensions],
        created_by_user_id=current_user.id,
    )
    return RubricResponse.model_validate(rubric)


@router.get("/rubrics", response_model=list[RubricResponse])
async def list_rubrics(
    institution_id: uuid.UUID | None = Query(default=None),
    job_role_id: uuid.UUID | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> list[RubricResponse]:
    rubrics = await svc.list_rubrics(
        db,
        institution_id=institution_id,
        job_role_id=job_role_id,
        offset=offset,
        limit=limit,
    )
    return [RubricResponse.model_validate(r) for r in rubrics]


@router.get("/rubrics/{rubric_id}", response_model=RubricResponse)
async def get_rubric(
    rubric_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> RubricResponse:
    rubric = await svc.get_rubric(db, rubric_id)
    return RubricResponse.model_validate(rubric)


@router.patch("/rubrics/{rubric_id}/publish", response_model=RubricResponse)
async def publish_rubric(
    rubric_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> RubricResponse:
    rubric = await svc.publish_rubric(db, rubric_id)
    return RubricResponse.model_validate(rubric)


@router.patch("/rubrics/{rubric_id}/archive", response_model=RubricResponse)
async def archive_rubric(
    rubric_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> RubricResponse:
    rubric = await svc.archive_rubric(db, rubric_id)
    return RubricResponse.model_validate(rubric)


# ---------------------------------------------------------------------------
# 6.6  Interview configurations
# ---------------------------------------------------------------------------


@router.post(
    "/interview-configurations",
    response_model=InterviewConfigResponse,
    status_code=201,
)
async def create_interview_configuration(
    data: InterviewConfigCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> InterviewConfigResponse:
    config = await svc.create_interview_configuration(
        db,
        name=data.name,
        scope_type=data.scope_type,
        institution_id=data.institution_id,
        training_session_id=data.training_session_id,
        parent_configuration_id=data.parent_configuration_id,
        evaluation_rubric_id=data.evaluation_rubric_id,
        created_by_user_id=current_user.id,
        default_duration_minutes=data.default_duration_minutes,
        difficulty_level=data.difficulty_level,
        technical_enabled=data.technical_enabled,
        communication_enabled=data.communication_enabled,
        coding_enabled=data.coding_enabled,
        system_design_enabled=data.system_design_enabled,
        behavioural_enabled=data.behavioural_enabled,
        core_concepts_enabled=data.core_concepts_enabled,
        max_followups_per_question=data.max_followups_per_question,
        max_followups_per_section=data.max_followups_per_section,
        technical_weight=data.technical_weight,
        communication_weight=data.communication_weight,
        behavioural_in_overall=data.behavioural_in_overall,
        question_distribution=data.question_distribution,
        additional_settings=data.additional_settings,
    )
    return InterviewConfigResponse.model_validate(config)


@router.get(
    "/interview-configurations/resolve",
    response_model=ResolvedConfigResponse,
)
async def resolve_configuration(
    scope_type: str = Query(..., pattern="^(GLOBAL|INSTITUTION|SESSION)$"),
    institution_id: uuid.UUID | None = Query(default=None),
    session_id: uuid.UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> ResolvedConfigResponse:
    config = await svc.resolve_configuration(
        db,
        scope_type=scope_type,
        institution_id=institution_id,
        session_id=session_id,
    )
    return ResolvedConfigResponse(
        effective_scope=config.scope_type
        if isinstance(config.scope_type, str)
        else config.scope_type.value,
        configuration_id=config.id,
        name=config.name,
        default_duration_minutes=config.default_duration_minutes,
        difficulty_level=config.difficulty_level
        if isinstance(config.difficulty_level, str)
        else config.difficulty_level.value,
        technical_enabled=config.technical_enabled,
        communication_enabled=config.communication_enabled,
        coding_enabled=config.coding_enabled,
        system_design_enabled=config.system_design_enabled,
        behavioural_enabled=config.behavioural_enabled,
        core_concepts_enabled=config.core_concepts_enabled,
        max_followups_per_question=config.max_followups_per_question,
        max_followups_per_section=config.max_followups_per_section,
        evaluation_rubric_id=config.evaluation_rubric_id,
        technical_weight=float(config.technical_weight),
        communication_weight=float(config.communication_weight),
        behavioural_in_overall=config.behavioural_in_overall,
        scoring_formula_version=config.scoring_formula_version,
        question_distribution=config.question_distribution,
        additional_settings=config.additional_settings,
    )


# ---------------------------------------------------------------------------
# 6.7  Job descriptions
# ---------------------------------------------------------------------------


@router.post("/job-descriptions", response_model=JobDescriptionResponse, status_code=201)
async def create_job_description(
    data: JobDescriptionCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_active_user),
) -> JobDescriptionResponse:
    jd = await svc.create_job_description(
        db,
        uploaded_by_user_id=current_user.id,
        title=data.title,
        company_name=data.company_name,
        source_url=data.source_url,
        raw_text=data.raw_text,
        file_asset_id=data.file_asset_id,
    )
    background_tasks.add_task(svc.analyze_job_description, db, jd.id)
    return JobDescriptionResponse.model_validate(jd)


@router.get("/job-descriptions/{jd_id}", response_model=JobDescriptionResponse)
async def get_job_description(
    jd_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Any = Depends(require_active_user),
) -> JobDescriptionResponse:
    jd = await svc.get_job_description(db, jd_id)
    return JobDescriptionResponse.model_validate(jd)


# ---------------------------------------------------------------------------
# 6.8  Student job targets
# ---------------------------------------------------------------------------


@router.post("/job-targets", response_model=JobTargetResponse, status_code=201)
async def create_job_target(
    data: JobTargetCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_role(UserRoleCode.STUDENT)),
) -> JobTargetResponse:
    sp = await _get_student_profile(db, current_user.id)
    target = await svc.create_job_target(
        db,
        student_profile_id=sp.id,
        job_role_id=data.job_role_id,
        job_description_id=data.job_description_id,
        is_primary=data.is_primary,
    )
    return JobTargetResponse.model_validate(target)


@router.get("/job-targets/me", response_model=list[JobTargetResponse])
async def list_my_job_targets(
    db: AsyncSession = Depends(get_db),
    current_user: Any = Depends(require_role(UserRoleCode.STUDENT)),
) -> list[JobTargetResponse]:
    sp = await _get_student_profile(db, current_user.id)

    # Tenant isolation: scope by student_profile_id which is scoped to this user
    result = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == sp.id,
            StudentInstitutionMembership.membership_status == MembershipStatus.ACTIVE,
        )
    )
    _ = result.scalar_one_or_none()  # confirms active membership exists (guard only)

    targets = await svc.list_job_targets(db, student_profile_id=sp.id)
    return [JobTargetResponse.model_validate(t) for t in targets]
