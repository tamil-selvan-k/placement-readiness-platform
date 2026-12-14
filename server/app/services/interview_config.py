"""Interview configuration service: job roles, technologies, competency frameworks,
questions, question banks, rubrics, configurations, job descriptions, job targets."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import (
    AsyncStatus,
    BankStatus,
    ConfigurationScope,
    ConfigurationStatus,
    JobTargetStatus,
    LLMOperationType,
    QuestionClassificationType,
    QuestionStatus,
    RubricStatus,
)
from app.models.interview_config import (
    Competency,
    CompetencyFramework,
    CompetencyTechnology,
    EvaluationRubric,
    InterviewConfiguration,
    JobDescription,
    JobRole,
    Question,
    QuestionBank,
    QuestionBankItem,
    QuestionClassification,
    StudentJobTarget,
    Technology,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 6.1  Job roles
# ---------------------------------------------------------------------------


async def list_job_roles(db: AsyncSession, *, active_only: bool = True) -> list[JobRole]:
    stmt = select(JobRole)
    if active_only:
        stmt = stmt.where(JobRole.is_active.is_(True))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def create_job_role(
    db: AsyncSession,
    *,
    role_key: str,
    display_name: str,
    description: str | None,
    seniority_level: str | None,
) -> JobRole:
    existing = await db.execute(select(JobRole).where(JobRole.role_key == role_key))
    if existing.scalar_one_or_none() is not None:
        raise ConflictError(f"Job role with key '{role_key}' already exists")
    role = JobRole(
        role_key=role_key,
        display_name=display_name,
        description=description,
        seniority_level=seniority_level,
    )
    db.add(role)
    await db.commit()
    await db.refresh(role)
    return role


# ---------------------------------------------------------------------------
# 6.1  Technologies
# ---------------------------------------------------------------------------


async def list_technologies(
    db: AsyncSession, *, active_only: bool = True
) -> list[Technology]:
    stmt = select(Technology)
    if active_only:
        stmt = stmt.where(Technology.is_active.is_(True))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def create_technology(
    db: AsyncSession,
    *,
    technology_key: str,
    display_name: str,
    category: str | None,
    parent_technology_id: uuid.UUID | None,
) -> Technology:
    existing = await db.execute(
        select(Technology).where(Technology.technology_key == technology_key)
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError(f"Technology with key '{technology_key}' already exists")

    if parent_technology_id is not None:
        parent_result = await db.execute(
            select(Technology).where(Technology.id == parent_technology_id)
        )
        if parent_result.scalar_one_or_none() is None:
            raise NotFoundError("Technology", str(parent_technology_id))

    tech = Technology(
        technology_key=technology_key,
        display_name=display_name,
        category=category,
        parent_technology_id=parent_technology_id,
    )
    db.add(tech)
    await db.commit()
    await db.refresh(tech)
    return tech


# ---------------------------------------------------------------------------
# 6.2  Competency frameworks
# ---------------------------------------------------------------------------


async def create_competency_framework(
    db: AsyncSession,
    *,
    job_role_id: uuid.UUID,
    name: str,
    version_number: int,
    description: str | None,
) -> CompetencyFramework:
    role_result = await db.execute(select(JobRole).where(JobRole.id == job_role_id))
    if role_result.scalar_one_or_none() is None:
        raise NotFoundError("JobRole", str(job_role_id))

    framework = CompetencyFramework(
        job_role_id=job_role_id,
        name=name,
        version_number=version_number,
        description=description,
    )
    db.add(framework)
    await db.commit()
    await db.refresh(framework)
    return framework


async def list_competency_frameworks(
    db: AsyncSession, *, job_role_id: uuid.UUID
) -> list[CompetencyFramework]:
    result = await db.execute(
        select(CompetencyFramework).where(
            CompetencyFramework.job_role_id == job_role_id,
            CompetencyFramework.is_active.is_(True),
        )
    )
    return list(result.scalars().all())


async def create_competency(
    db: AsyncSession,
    *,
    framework_id: uuid.UUID,
    competency_code: str,
    name: str,
    parent_competency_id: uuid.UUID | None,
    description: str | None,
    category: str | None,
    sort_order: int,
) -> Competency:
    fw_result = await db.execute(
        select(CompetencyFramework).where(CompetencyFramework.id == framework_id)
    )
    if fw_result.scalar_one_or_none() is None:
        raise NotFoundError("CompetencyFramework", str(framework_id))

    if parent_competency_id is not None:
        parent_result = await db.execute(
            select(Competency).where(
                Competency.id == parent_competency_id,
                Competency.competency_framework_id == framework_id,
            )
        )
        if parent_result.scalar_one_or_none() is None:
            raise NotFoundError("Parent Competency", str(parent_competency_id))

    competency = Competency(
        competency_framework_id=framework_id,
        competency_code=competency_code,
        name=name,
        parent_competency_id=parent_competency_id,
        description=description,
        category=category,
        sort_order=sort_order,
    )
    db.add(competency)
    await db.commit()
    await db.refresh(competency)
    return competency


async def list_competencies(
    db: AsyncSession, *, framework_id: uuid.UUID
) -> list[Competency]:
    result = await db.execute(
        select(Competency)
        .where(Competency.competency_framework_id == framework_id)
        .order_by(Competency.sort_order)
    )
    return list(result.scalars().all())


async def add_competency_technology(
    db: AsyncSession,
    *,
    competency_id: uuid.UUID,
    technology_id: uuid.UUID,
    relevance_weight: float,
) -> CompetencyTechnology:
    comp_result = await db.execute(
        select(Competency).where(Competency.id == competency_id)
    )
    if comp_result.scalar_one_or_none() is None:
        raise NotFoundError("Competency", str(competency_id))

    tech_result = await db.execute(
        select(Technology).where(Technology.id == technology_id)
    )
    if tech_result.scalar_one_or_none() is None:
        raise NotFoundError("Technology", str(technology_id))

    existing = await db.execute(
        select(CompetencyTechnology).where(
            CompetencyTechnology.competency_id == competency_id,
            CompetencyTechnology.technology_id == technology_id,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise ConflictError("Competency-technology mapping already exists")

    mapping = CompetencyTechnology(
        competency_id=competency_id,
        technology_id=technology_id,
        relevance_weight=relevance_weight,
    )
    db.add(mapping)
    await db.commit()
    return mapping


async def delete_competency_technology(
    db: AsyncSession, *, competency_id: uuid.UUID, technology_id: uuid.UUID
) -> None:
    result = await db.execute(
        select(CompetencyTechnology).where(
            CompetencyTechnology.competency_id == competency_id,
            CompetencyTechnology.technology_id == technology_id,
        )
    )
    mapping = result.scalar_one_or_none()
    if mapping is None:
        raise NotFoundError("CompetencyTechnology mapping")
    await db.delete(mapping)
    await db.commit()


# ---------------------------------------------------------------------------
# 6.3  Questions
# ---------------------------------------------------------------------------


def stub_embedding_task(question_id: uuid.UUID) -> None:
    """Stub: embedding generation deferred to P9."""
    logger.info("embedding generation deferred to P9: question_id=%s", question_id)


async def create_question(
    db: AsyncSession,
    *,
    question_key: str,
    question_type: str,
    question_text: str,
    difficulty_level: str,
    created_by_user_id: uuid.UUID | None,
    expected_answer_criteria: dict[str, Any] | None,
    common_misconceptions: dict[str, Any] | None,
    reference_answer: str | None,
    estimated_duration_seconds: int | None,
    classifications: list[dict[str, Any]],
) -> Question:
    ver_result = await db.execute(
        select(Question)
        .where(Question.question_key == question_key)
        .order_by(Question.version_number.desc())
        .limit(1)
    )
    latest = ver_result.scalar_one_or_none()
    version_number = (latest.version_number + 1) if latest is not None else 1

    question = Question(
        question_key=question_key,
        question_type=question_type,
        question_text=question_text,
        difficulty_level=difficulty_level,
        created_by_user_id=created_by_user_id,
        version_number=version_number,
        expected_answer_criteria=expected_answer_criteria,
        common_misconceptions=common_misconceptions,
        reference_answer=reference_answer,
        estimated_duration_seconds=estimated_duration_seconds,
    )
    db.add(question)
    await db.flush()

    for cls_data in classifications:
        cls_type = cls_data["classification_type"]
        comp_id = cls_data.get("competency_id")
        tech_id = cls_data.get("technology_id")

        if cls_type == QuestionClassificationType.COMPETENCY and comp_id is None:
            raise ValidationError("COMPETENCY classification requires competency_id")
        if cls_type == QuestionClassificationType.TECHNOLOGY and tech_id is None:
            raise ValidationError("TECHNOLOGY classification requires technology_id")

        classification = QuestionClassification(
            question_id=question.id,
            classification_type=cls_type,
            competency_id=comp_id,
            technology_id=tech_id,
            coverage_weight=cls_data.get("coverage_weight"),
            relevance=cls_data.get("relevance"),
        )
        db.add(classification)

    await db.commit()
    await db.refresh(question)
    return question


async def list_questions(
    db: AsyncSession,
    *,
    question_type: str | None = None,
    difficulty_level: str | None = None,
    competency_id: uuid.UUID | None = None,
    technology_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[Question]:
    stmt = select(Question).where(Question.question_status != QuestionStatus.RETIRED)

    if question_type is not None:
        stmt = stmt.where(Question.question_type == question_type)
    if difficulty_level is not None:
        stmt = stmt.where(Question.difficulty_level == difficulty_level)
    if competency_id is not None or technology_id is not None:
        stmt = stmt.join(
            QuestionClassification,
            QuestionClassification.question_id == Question.id,
        )
        if competency_id is not None:
            stmt = stmt.where(QuestionClassification.competency_id == competency_id)
        if technology_id is not None:
            stmt = stmt.where(QuestionClassification.technology_id == technology_id)

    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# 6.4  Question banks
# ---------------------------------------------------------------------------


async def create_question_bank(
    db: AsyncSession,
    *,
    name: str,
    description: str | None,
    job_role_id: uuid.UUID | None,
    scope_type: str,
    institution_id: uuid.UUID | None,
    created_by_user_id: uuid.UUID | None,
) -> QuestionBank:
    bank = QuestionBank(
        name=name,
        description=description,
        job_role_id=job_role_id,
        scope_type=scope_type,
        institution_id=institution_id,
        created_by_user_id=created_by_user_id,
        bank_key=uuid.uuid4(),
        version_number=1,
        bank_status=BankStatus.DRAFT,
    )
    db.add(bank)
    await db.commit()
    await db.refresh(bank)
    return bank


async def list_question_banks(
    db: AsyncSession,
    *,
    institution_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[QuestionBank]:
    stmt = select(QuestionBank)
    if institution_id is not None:
        stmt = stmt.where(
            or_(
                QuestionBank.institution_id == institution_id,
                QuestionBank.scope_type == "GLOBAL",
            )
        )
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_question_bank(
    db: AsyncSession, bank_id: uuid.UUID
) -> QuestionBank:
    result = await db.execute(
        select(QuestionBank).where(QuestionBank.id == bank_id)
    )
    bank = result.scalar_one_or_none()
    if bank is None:
        raise NotFoundError("QuestionBank", str(bank_id))
    return bank


async def add_question_bank_item(
    db: AsyncSession,
    *,
    bank_id: uuid.UUID,
    question_id: uuid.UUID,
    sort_order: int,
    is_mandatory: bool,
    selection_weight: float,
) -> QuestionBankItem:
    bank = await get_question_bank(db, bank_id)
    if bank.bank_status == BankStatus.ARCHIVED:
        raise ValidationError("Cannot add items to an archived question bank")

    q_result = await db.execute(select(Question).where(Question.id == question_id))
    if q_result.scalar_one_or_none() is None:
        raise NotFoundError("Question", str(question_id))

    dup_result = await db.execute(
        select(QuestionBankItem).where(
            QuestionBankItem.question_bank_id == bank_id,
            QuestionBankItem.question_id == question_id,
        )
    )
    if dup_result.scalar_one_or_none() is not None:
        raise ConflictError("Question is already in this bank")

    item = QuestionBankItem(
        question_bank_id=bank_id,
        question_id=question_id,
        sort_order=sort_order,
        is_mandatory=is_mandatory,
        selection_weight=selection_weight,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


async def delete_question_bank_item(
    db: AsyncSession, *, bank_id: uuid.UUID, item_id: uuid.UUID
) -> None:
    result = await db.execute(
        select(QuestionBankItem).where(
            QuestionBankItem.id == item_id,
            QuestionBankItem.question_bank_id == bank_id,
        )
    )
    item = result.scalar_one_or_none()
    if item is None:
        raise NotFoundError("QuestionBankItem", str(item_id))
    await db.delete(item)
    await db.commit()


async def publish_question_bank(
    db: AsyncSession, bank_id: uuid.UUID
) -> QuestionBank:
    bank = await get_question_bank(db, bank_id)
    if bank.bank_status != BankStatus.DRAFT:
        raise ValidationError(
            f"Cannot publish a bank with status {bank.bank_status}"
        )
    bank.bank_status = BankStatus.PUBLISHED
    bank.published_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(bank)
    return bank


async def archive_question_bank(
    db: AsyncSession, bank_id: uuid.UUID
) -> QuestionBank:
    bank = await get_question_bank(db, bank_id)
    if bank.bank_status != BankStatus.PUBLISHED:
        raise ValidationError(
            f"Cannot archive a bank with status {bank.bank_status}"
        )
    bank.bank_status = BankStatus.ARCHIVED
    await db.commit()
    await db.refresh(bank)
    return bank


# ---------------------------------------------------------------------------
# 6.5  Evaluation rubrics
# ---------------------------------------------------------------------------


def _validate_dimensions(dimensions: list[dict[str, Any]]) -> None:
    required_fields = {
        "dimension_code",
        "name",
        "max_score",
        "weight",
        "evaluation_criteria",
    }
    for i, dim in enumerate(dimensions):
        missing = required_fields - set(dim.keys())
        if missing:
            raise ValidationError(
                f"Dimension {i} is missing required fields: {', '.join(sorted(missing))}"
            )


async def create_rubric(
    db: AsyncSession,
    *,
    name: str,
    job_role_id: uuid.UUID | None,
    institution_id: uuid.UUID | None,
    dimensions: list[dict[str, Any]],
    created_by_user_id: uuid.UUID | None,
) -> EvaluationRubric:
    _validate_dimensions(dimensions)

    rubric = EvaluationRubric(
        name=name,
        job_role_id=job_role_id,
        institution_id=institution_id,
        dimensions=dimensions,
        created_by_user_id=created_by_user_id,
        rubric_status=RubricStatus.DRAFT,
    )
    db.add(rubric)
    await db.commit()
    await db.refresh(rubric)
    return rubric


async def list_rubrics(
    db: AsyncSession,
    *,
    institution_id: uuid.UUID | None = None,
    job_role_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[EvaluationRubric]:
    stmt = select(EvaluationRubric)
    if institution_id is not None:
        stmt = stmt.where(
            or_(
                EvaluationRubric.institution_id == institution_id,
                EvaluationRubric.institution_id.is_(None),
            )
        )
    if job_role_id is not None:
        stmt = stmt.where(EvaluationRubric.job_role_id == job_role_id)
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_rubric(db: AsyncSession, rubric_id: uuid.UUID) -> EvaluationRubric:
    result = await db.execute(
        select(EvaluationRubric).where(EvaluationRubric.id == rubric_id)
    )
    rubric = result.scalar_one_or_none()
    if rubric is None:
        raise NotFoundError("EvaluationRubric", str(rubric_id))
    return rubric


async def publish_rubric(
    db: AsyncSession, rubric_id: uuid.UUID
) -> EvaluationRubric:
    rubric = await get_rubric(db, rubric_id)
    if rubric.rubric_status != RubricStatus.DRAFT:
        raise ValidationError(
            f"Cannot publish a rubric with status {rubric.rubric_status}"
        )
    rubric.rubric_status = RubricStatus.PUBLISHED
    rubric.published_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(rubric)
    return rubric


async def archive_rubric(
    db: AsyncSession, rubric_id: uuid.UUID
) -> EvaluationRubric:
    rubric = await get_rubric(db, rubric_id)
    if rubric.rubric_status != RubricStatus.PUBLISHED:
        raise ValidationError(
            f"Cannot archive a rubric with status {rubric.rubric_status}"
        )
    rubric.rubric_status = RubricStatus.ARCHIVED
    await db.commit()
    await db.refresh(rubric)
    return rubric


# ---------------------------------------------------------------------------
# 6.6  Interview configurations
# ---------------------------------------------------------------------------


async def create_interview_configuration(
    db: AsyncSession,
    *,
    name: str,
    scope_type: str,
    institution_id: uuid.UUID | None,
    training_session_id: uuid.UUID | None,
    parent_configuration_id: uuid.UUID | None,
    evaluation_rubric_id: uuid.UUID,
    created_by_user_id: uuid.UUID | None,
    default_duration_minutes: int,
    difficulty_level: str,
    technical_enabled: bool,
    communication_enabled: bool,
    coding_enabled: bool,
    system_design_enabled: bool,
    behavioural_enabled: bool,
    core_concepts_enabled: bool,
    max_followups_per_question: int,
    max_followups_per_section: int,
    technical_weight: float,
    communication_weight: float,
    behavioural_in_overall: bool,
    question_distribution: dict[str, Any] | None,
    additional_settings: dict[str, Any] | None,
) -> InterviewConfiguration:
    rubric_result = await db.execute(
        select(EvaluationRubric).where(EvaluationRubric.id == evaluation_rubric_id)
    )
    if rubric_result.scalar_one_or_none() is None:
        raise NotFoundError("EvaluationRubric", str(evaluation_rubric_id))

    config = InterviewConfiguration(
        name=name,
        scope_type=scope_type,
        institution_id=institution_id,
        training_session_id=training_session_id,
        parent_configuration_id=parent_configuration_id,
        evaluation_rubric_id=evaluation_rubric_id,
        created_by_user_id=created_by_user_id,
        default_duration_minutes=default_duration_minutes,
        difficulty_level=difficulty_level,
        technical_enabled=technical_enabled,
        communication_enabled=communication_enabled,
        coding_enabled=coding_enabled,
        system_design_enabled=system_design_enabled,
        behavioural_enabled=behavioural_enabled,
        core_concepts_enabled=core_concepts_enabled,
        max_followups_per_question=max_followups_per_question,
        max_followups_per_section=max_followups_per_section,
        technical_weight=technical_weight,
        communication_weight=communication_weight,
        behavioural_in_overall=behavioural_in_overall,
        question_distribution=question_distribution,
        additional_settings=additional_settings,
        configuration_status=ConfigurationStatus.ACTIVE,
    )
    db.add(config)
    await db.commit()
    await db.refresh(config)
    return config


async def resolve_configuration(
    db: AsyncSession,
    *,
    scope_type: str,
    institution_id: uuid.UUID | None,
    session_id: uuid.UUID | None,
) -> InterviewConfiguration:
    """Resolve the effective configuration by applying GLOBAL -> INSTITUTION -> SESSION.

    Returns the most specific active configuration found.
    """
    target_scope = ConfigurationScope(scope_type)
    configs: list[InterviewConfiguration] = []

    global_result = await db.execute(
        select(InterviewConfiguration)
        .where(
            InterviewConfiguration.scope_type == ConfigurationScope.GLOBAL,
            InterviewConfiguration.configuration_status == ConfigurationStatus.ACTIVE,
        )
        .order_by(InterviewConfiguration.revision_number.desc())
        .limit(1)
    )
    global_config = global_result.scalar_one_or_none()
    if global_config is not None:
        configs.append(global_config)

    if (
        target_scope in (ConfigurationScope.INSTITUTION, ConfigurationScope.SESSION)
        and institution_id is not None
    ):
        inst_result = await db.execute(
            select(InterviewConfiguration)
            .where(
                InterviewConfiguration.scope_type == ConfigurationScope.INSTITUTION,
                InterviewConfiguration.institution_id == institution_id,
                InterviewConfiguration.configuration_status == ConfigurationStatus.ACTIVE,
            )
            .order_by(InterviewConfiguration.revision_number.desc())
            .limit(1)
        )
        inst_config = inst_result.scalar_one_or_none()
        if inst_config is not None:
            configs.append(inst_config)

    if target_scope == ConfigurationScope.SESSION and session_id is not None:
        sess_result = await db.execute(
            select(InterviewConfiguration)
            .where(
                InterviewConfiguration.scope_type == ConfigurationScope.SESSION,
                InterviewConfiguration.training_session_id == session_id,
                InterviewConfiguration.configuration_status == ConfigurationStatus.ACTIVE,
            )
            .order_by(InterviewConfiguration.revision_number.desc())
            .limit(1)
        )
        sess_config = sess_result.scalar_one_or_none()
        if sess_config is not None:
            configs.append(sess_config)

    if not configs:
        raise NotFoundError(
            "InterviewConfiguration", "no active configuration found"
        )

    return configs[-1]


# ---------------------------------------------------------------------------
# 6.7  Job descriptions
# ---------------------------------------------------------------------------


async def analyze_job_description(db: AsyncSession, jd_id: uuid.UUID) -> None:
    """Analyse a job description using LLM and update the row.

    Status machine: QUEUED → RUNNING → SUCCEEDED / FAILED.
    Safe to call as a FastAPI BackgroundTask — never raises.
    """
    jd = await get_job_description(db, jd_id)

    jd.analysis_status = AsyncStatus.RUNNING
    jd.analysis_started_at = datetime.now(UTC)
    jd.analysis_version = (jd.analysis_version or 0) + 1
    await db.commit()

    from app.config import get_settings
    from app.schemas.ai import JDAnalysisResult
    from app.services.llm import LLMError, LLMService

    settings = get_settings()
    llm = LLMService(settings)

    try:
        result: JDAnalysisResult = await llm.call(
            db,
            LLMOperationType.JOB_DESCRIPTION_ANALYSIS,
            {"jd_text": jd.raw_text},
            JDAnalysisResult,
            job_description_id=jd_id,
        )
        jd.analysis_status = AsyncStatus.SUCCEEDED
        jd.analysis_result = result.model_dump()
        jd.analysis_completed_at = datetime.now(UTC)
        jd.analysis_model_version = settings.LLM_MODEL
        jd.analysis_error_message = None
        logger.info("JD analysis succeeded for job_description_id=%s", jd_id)

    except (LLMError, Exception) as exc:
        logger.error("JD analysis failed for job_description_id=%s: %s", jd_id, exc)
        jd.analysis_status = AsyncStatus.FAILED
        jd.analysis_error_message = str(exc)

    await db.commit()


async def create_job_description(
    db: AsyncSession,
    *,
    uploaded_by_user_id: uuid.UUID | None,
    title: str | None,
    company_name: str | None,
    source_url: str | None,
    raw_text: str,
    file_asset_id: uuid.UUID | None,
) -> JobDescription:
    jd = JobDescription(
        uploaded_by_user_id=uploaded_by_user_id,
        title=title,
        company_name=company_name,
        source_url=source_url,
        raw_text=raw_text,
        file_asset_id=file_asset_id,
        analysis_status=AsyncStatus.QUEUED,
    )
    db.add(jd)
    await db.commit()
    await db.refresh(jd)
    return jd


async def get_job_description(
    db: AsyncSession, jd_id: uuid.UUID
) -> JobDescription:
    result = await db.execute(
        select(JobDescription).where(JobDescription.id == jd_id)
    )
    jd = result.scalar_one_or_none()
    if jd is None:
        raise NotFoundError("JobDescription", str(jd_id))
    return jd


# ---------------------------------------------------------------------------
# 6.8  Student job targets
# ---------------------------------------------------------------------------


async def create_job_target(
    db: AsyncSession,
    *,
    student_profile_id: uuid.UUID,
    job_role_id: uuid.UUID,
    job_description_id: uuid.UUID | None,
    is_primary: bool,
) -> StudentJobTarget:
    role_result = await db.execute(
        select(JobRole).where(JobRole.id == job_role_id)
    )
    if role_result.scalar_one_or_none() is None:
        raise NotFoundError("JobRole", str(job_role_id))

    if job_description_id is not None:
        jd_result = await db.execute(
            select(JobDescription).where(JobDescription.id == job_description_id)
        )
        if jd_result.scalar_one_or_none() is None:
            raise NotFoundError("JobDescription", str(job_description_id))

    target = StudentJobTarget(
        student_profile_id=student_profile_id,
        job_role_id=job_role_id,
        job_description_id=job_description_id,
        is_primary=is_primary,
        target_status=JobTargetStatus.ACTIVE,
    )
    db.add(target)
    await db.commit()
    await db.refresh(target)
    return target


async def list_job_targets(
    db: AsyncSession, *, student_profile_id: uuid.UUID
) -> list[StudentJobTarget]:
    result = await db.execute(
        select(StudentJobTarget)
        .where(
            StudentJobTarget.student_profile_id == student_profile_id,
            StudentJobTarget.target_status == JobTargetStatus.ACTIVE,
        )
        .order_by(StudentJobTarget.created_at.desc())
    )
    return list(result.scalars().all())
