"""Tests for Phase 6 — Interview Configuration & Question Banks.

Covers:
- 6.1 Job role and technology CRUD + authorization (Super Admin only for POST)
- 6.2 Competency framework creation, competency parent hierarchy
- 6.3 Question creation, versioning, classification validation
- 6.4 Question bank item management + publish/archive workflow
- 6.5 Rubric dimension validation, publish/archive workflow
- 6.6 Configuration hierarchy resolution (GLOBAL → INSTITUTION → SESSION)
- 6.7 Job description creation with QUEUED analysis status
- 6.8 Student job targets
"""

import uuid
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import (
    AsyncStatus,
    BankStatus,
    ConfigurationScope,
    ConfigurationStatus,
    JobTargetStatus,
    QuestionClassificationType,
    RubricStatus,
)
from app.services import interview_config as svc

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _found(obj: object) -> MagicMock:
    r = MagicMock()
    r.scalar_one_or_none.return_value = obj
    return r


def _scalars_all(items: list[object]) -> MagicMock:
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
    db.delete = AsyncMock()
    return db


def _make_job_role(role_key: str = "backend_engineer") -> MagicMock:
    r = MagicMock()
    r.id = uuid.uuid4()
    r.role_key = role_key
    r.display_name = "Backend Engineer"
    r.description = None
    r.seniority_level = None
    r.is_active = True
    r.created_at = datetime.now(timezone.utc)
    return r


def _make_technology(key: str = "python") -> MagicMock:
    t = MagicMock()
    t.id = uuid.uuid4()
    t.technology_key = key
    t.display_name = "Python"
    t.category = "language"
    t.parent_technology_id = None
    t.is_active = True
    t.created_at = datetime.now(timezone.utc)
    return t


def _make_question(
    q_key: str = "q_001",
    version: int = 1,
) -> MagicMock:
    q = MagicMock()
    q.id = uuid.uuid4()
    q.question_key = q_key
    q.version_number = version
    q.question_status = "DRAFT"
    q.question_type = "FUNDAMENTAL"
    q.question_text = "What is a Python generator?"
    q.difficulty_level = "MEDIUM"
    q.created_at = datetime.now(timezone.utc)
    return q


def _make_bank(status: BankStatus = BankStatus.DRAFT) -> MagicMock:
    b = MagicMock()
    b.id = uuid.uuid4()
    b.name = "Test Bank"
    b.bank_status = status
    b.bank_key = uuid.uuid4()
    b.version_number = 1
    b.created_at = datetime.now(timezone.utc)
    b.updated_at = datetime.now(timezone.utc)
    b.published_at = None
    return b


def _make_rubric(status: RubricStatus = RubricStatus.DRAFT) -> MagicMock:
    r = MagicMock()
    r.id = uuid.uuid4()
    r.name = "Test Rubric"
    r.rubric_status = status
    r.revision_number = 1
    r.evaluation_logic_version = "RUBRIC_LOGIC_V1"
    r.dimensions = []
    r.created_at = datetime.now(timezone.utc)
    r.updated_at = datetime.now(timezone.utc)
    r.published_at = None
    return r


def _make_config(
    scope: ConfigurationScope = ConfigurationScope.GLOBAL,
    status: ConfigurationStatus = ConfigurationStatus.ACTIVE,
) -> MagicMock:
    c = MagicMock()
    c.id = uuid.uuid4()
    c.name = f"{scope.value} Config"
    c.scope_type = scope
    c.configuration_status = status
    c.revision_number = 1
    c.default_duration_minutes = 30
    c.difficulty_level = "MEDIUM"
    c.technical_enabled = True
    c.communication_enabled = True
    c.coding_enabled = True
    c.system_design_enabled = True
    c.behavioural_enabled = True
    c.core_concepts_enabled = True
    c.max_followups_per_question = 2
    c.max_followups_per_section = 4
    c.evaluation_rubric_id = uuid.uuid4()
    c.technical_weight = 0.98
    c.communication_weight = 0.02
    c.behavioural_in_overall = False
    c.scoring_formula_version = "TECH_98_COMM_02_V1"
    c.question_distribution = None
    c.additional_settings = None
    c.institution_id = None
    c.training_session_id = None
    return c


# ---------------------------------------------------------------------------
# 6.1  Job roles
# ---------------------------------------------------------------------------


async def test_list_job_roles(mock_db: AsyncMock) -> None:
    role1 = _make_job_role("backend")
    role2 = _make_job_role("frontend")
    mock_db.execute.return_value = _scalars_all([role1, role2])

    result = await svc.list_job_roles(mock_db)

    assert len(result) == 2
    mock_db.execute.assert_called_once()


async def test_create_job_role_new_key(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    await svc.create_job_role(
        mock_db,
        role_key="data_engineer",
        display_name="Data Engineer",
        description=None,
        seniority_level="MID",
    )

    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


async def test_create_job_role_duplicate_key(mock_db: AsyncMock) -> None:
    existing = _make_job_role("data_engineer")
    mock_db.execute.return_value = _found(existing)

    with pytest.raises(ConflictError, match="data_engineer"):
        await svc.create_job_role(
            mock_db,
            role_key="data_engineer",
            display_name="Data Engineer",
            description=None,
            seniority_level=None,
        )

    mock_db.add.assert_not_called()


# ---------------------------------------------------------------------------
# 6.1  Technologies
# ---------------------------------------------------------------------------


async def test_list_technologies(mock_db: AsyncMock) -> None:
    t1 = _make_technology("python")
    t2 = _make_technology("javascript")
    mock_db.execute.return_value = _scalars_all([t1, t2])

    result = await svc.list_technologies(mock_db)

    assert len(result) == 2


async def test_create_technology_new_key(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    await svc.create_technology(
        mock_db,
        technology_key="rust",
        display_name="Rust",
        category="language",
        parent_technology_id=None,
    )

    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


async def test_create_technology_duplicate_key(mock_db: AsyncMock) -> None:
    existing = _make_technology("rust")
    mock_db.execute.return_value = _found(existing)

    with pytest.raises(ConflictError, match="rust"):
        await svc.create_technology(
            mock_db,
            technology_key="rust",
            display_name="Rust",
            category="language",
            parent_technology_id=None,
        )


async def test_create_technology_bad_parent(mock_db: AsyncMock) -> None:
    parent_id = uuid.uuid4()
    mock_db.execute.side_effect = [
        _found(None),     # no duplicate key
        _found(None),     # parent not found
    ]

    with pytest.raises(NotFoundError, match="Technology"):
        await svc.create_technology(
            mock_db,
            technology_key="new_tech",
            display_name="New Tech",
            category=None,
            parent_technology_id=parent_id,
        )


# ---------------------------------------------------------------------------
# 6.2  Competency frameworks
# ---------------------------------------------------------------------------


async def test_create_competency_framework(mock_db: AsyncMock) -> None:
    role = _make_job_role()
    mock_db.execute.return_value = _found(role)

    await svc.create_competency_framework(
        mock_db,
        job_role_id=role.id,
        name="Core Competencies",
        version_number=1,
        description="Core framework",
    )

    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


async def test_create_competency_framework_bad_role(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    with pytest.raises(NotFoundError, match="JobRole"):
        await svc.create_competency_framework(
            mock_db,
            job_role_id=uuid.uuid4(),
            name="Core",
            version_number=1,
            description=None,
        )


async def test_create_competency_no_parent(mock_db: AsyncMock) -> None:
    framework_id = uuid.uuid4()
    fw = MagicMock()
    fw.id = framework_id
    mock_db.execute.return_value = _found(fw)

    await svc.create_competency(
        mock_db,
        framework_id=framework_id,
        competency_code="ALGO",
        name="Algorithms",
        parent_competency_id=None,
        description=None,
        category="technical",
        sort_order=0,
    )

    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


async def test_create_competency_with_parent(mock_db: AsyncMock) -> None:
    framework_id = uuid.uuid4()
    parent_id = uuid.uuid4()
    fw = MagicMock()
    fw.id = framework_id
    parent_comp = MagicMock()
    parent_comp.id = parent_id
    parent_comp.competency_framework_id = framework_id

    mock_db.execute.side_effect = [
        _found(fw),          # framework lookup
        _found(parent_comp), # parent lookup
    ]

    await svc.create_competency(
        mock_db,
        framework_id=framework_id,
        competency_code="SORTING",
        name="Sorting Algorithms",
        parent_competency_id=parent_id,
        description=None,
        category=None,
        sort_order=1,
    )

    mock_db.add.assert_called_once()


async def test_create_competency_parent_not_in_framework(mock_db: AsyncMock) -> None:
    framework_id = uuid.uuid4()
    parent_id = uuid.uuid4()
    fw = MagicMock()
    fw.id = framework_id

    mock_db.execute.side_effect = [
        _found(fw),    # framework lookup
        _found(None),  # parent not found in this framework
    ]

    with pytest.raises(NotFoundError, match="Parent Competency"):
        await svc.create_competency(
            mock_db,
            framework_id=framework_id,
            competency_code="SORTING",
            name="Sorting",
            parent_competency_id=parent_id,
            description=None,
            category=None,
            sort_order=1,
        )


# ---------------------------------------------------------------------------
# 6.3  Questions
# ---------------------------------------------------------------------------


async def test_create_question_first_version(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)  # no existing version

    q = MagicMock()
    q.id = uuid.uuid4()

    def _add_side_effect(obj: Any) -> None:
        if hasattr(obj, "question_key"):
            obj.id = uuid.uuid4()

    mock_db.add.side_effect = _add_side_effect

    await svc.create_question(
        mock_db,
        question_key="q_generators",
        question_type="FUNDAMENTAL",
        question_text="What is a generator?",
        difficulty_level="MEDIUM",
        created_by_user_id=None,
        expected_answer_criteria=None,
        common_misconceptions=None,
        reference_answer=None,
        estimated_duration_seconds=None,
        classifications=[],
    )

    mock_db.commit.assert_called_once()
    # flush called once for the question
    mock_db.flush.assert_called_once()


async def test_create_question_new_version(mock_db: AsyncMock) -> None:
    existing_q = _make_question(q_key="q_generators", version=1)
    mock_db.execute.return_value = _found(existing_q)

    def _add_side_effect(obj: Any) -> None:
        if hasattr(obj, "question_key"):
            obj.id = uuid.uuid4()
            # Version should have been set to 2 before add
            assert obj.version_number == 2

    mock_db.add.side_effect = _add_side_effect

    await svc.create_question(
        mock_db,
        question_key="q_generators",
        question_type="FUNDAMENTAL",
        question_text="Updated: What is a generator?",
        difficulty_level="EASY",
        created_by_user_id=None,
        expected_answer_criteria=None,
        common_misconceptions=None,
        reference_answer=None,
        estimated_duration_seconds=None,
        classifications=[],
    )

    mock_db.commit.assert_called_once()


async def test_create_question_competency_classification_requires_id(
    mock_db: AsyncMock,
) -> None:
    mock_db.execute.return_value = _found(None)
    mock_db.add.side_effect = lambda obj: setattr(obj, "id", uuid.uuid4()) if hasattr(obj, "question_key") else None

    with pytest.raises(ValidationError, match="COMPETENCY classification requires competency_id"):
        await svc.create_question(
            mock_db,
            question_key="q_comp_test",
            question_type="FUNDAMENTAL",
            question_text="Test question",
            difficulty_level="EASY",
            created_by_user_id=None,
            expected_answer_criteria=None,
            common_misconceptions=None,
            reference_answer=None,
            estimated_duration_seconds=None,
            classifications=[
                {
                    "classification_type": QuestionClassificationType.COMPETENCY,
                    "competency_id": None,
                    "technology_id": None,
                }
            ],
        )


async def test_create_question_technology_classification_requires_id(
    mock_db: AsyncMock,
) -> None:
    mock_db.execute.return_value = _found(None)
    mock_db.add.side_effect = lambda obj: setattr(obj, "id", uuid.uuid4()) if hasattr(obj, "question_key") else None

    with pytest.raises(ValidationError, match="TECHNOLOGY classification requires technology_id"):
        await svc.create_question(
            mock_db,
            question_key="q_tech_test",
            question_type="FUNDAMENTAL",
            question_text="Test question",
            difficulty_level="EASY",
            created_by_user_id=None,
            expected_answer_criteria=None,
            common_misconceptions=None,
            reference_answer=None,
            estimated_duration_seconds=None,
            classifications=[
                {
                    "classification_type": QuestionClassificationType.TECHNOLOGY,
                    "competency_id": None,
                    "technology_id": None,
                }
            ],
        )


# ---------------------------------------------------------------------------
# 6.4  Question banks
# ---------------------------------------------------------------------------


async def test_create_question_bank(mock_db: AsyncMock) -> None:
    await svc.create_question_bank(
        mock_db,
        name="Python Fundamentals Bank",
        description=None,
        job_role_id=None,
        scope_type="GLOBAL",
        institution_id=None,
        created_by_user_id=None,
    )

    mock_db.add.assert_called_once()
    # Verify DRAFT status set on the added object
    added_obj = mock_db.add.call_args[0][0]
    assert added_obj.bank_status == BankStatus.DRAFT


async def test_add_question_bank_item(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.DRAFT)
    question = _make_question()

    mock_db.execute.side_effect = [
        _found(bank),     # get_question_bank
        _found(question), # question exists
        _found(None),     # no duplicate
    ]

    await svc.add_question_bank_item(
        mock_db,
        bank_id=bank.id,
        question_id=question.id,
        sort_order=0,
        is_mandatory=True,
        selection_weight=1.5,
    )

    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


async def test_add_question_bank_item_to_archived_bank(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.ARCHIVED)
    mock_db.execute.return_value = _found(bank)

    with pytest.raises(ValidationError, match="archived"):
        await svc.add_question_bank_item(
            mock_db,
            bank_id=bank.id,
            question_id=uuid.uuid4(),
            sort_order=0,
            is_mandatory=False,
            selection_weight=1.0,
        )


async def test_add_question_bank_item_duplicate(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.DRAFT)
    question = _make_question()
    existing_item = MagicMock()

    mock_db.execute.side_effect = [
        _found(bank),          # get_question_bank
        _found(question),      # question exists
        _found(existing_item), # duplicate found
    ]

    with pytest.raises(ConflictError, match="already in this bank"):
        await svc.add_question_bank_item(
            mock_db,
            bank_id=bank.id,
            question_id=question.id,
            sort_order=0,
            is_mandatory=False,
            selection_weight=1.0,
        )


async def test_delete_question_bank_item(mock_db: AsyncMock) -> None:
    item = MagicMock()
    item.id = uuid.uuid4()
    mock_db.execute.return_value = _found(item)

    await svc.delete_question_bank_item(
        mock_db, bank_id=uuid.uuid4(), item_id=item.id
    )

    mock_db.delete.assert_called_once_with(item)
    mock_db.commit.assert_called_once()


async def test_delete_question_bank_item_not_found(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    with pytest.raises(NotFoundError, match="QuestionBankItem"):
        await svc.delete_question_bank_item(
            mock_db, bank_id=uuid.uuid4(), item_id=uuid.uuid4()
        )


async def test_publish_question_bank_from_draft(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.DRAFT)
    mock_db.execute.return_value = _found(bank)

    await svc.publish_question_bank(mock_db, bank.id)

    assert bank.bank_status == BankStatus.PUBLISHED
    assert bank.published_at is not None
    mock_db.commit.assert_called_once()


async def test_publish_question_bank_not_draft(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.PUBLISHED)
    mock_db.execute.return_value = _found(bank)

    with pytest.raises(ValidationError, match="Cannot publish"):
        await svc.publish_question_bank(mock_db, bank.id)


async def test_archive_question_bank_from_published(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.PUBLISHED)
    mock_db.execute.return_value = _found(bank)

    await svc.archive_question_bank(mock_db, bank.id)

    assert bank.bank_status == BankStatus.ARCHIVED
    mock_db.commit.assert_called_once()


async def test_archive_question_bank_not_published(mock_db: AsyncMock) -> None:
    bank = _make_bank(BankStatus.DRAFT)
    mock_db.execute.return_value = _found(bank)

    with pytest.raises(ValidationError, match="Cannot archive"):
        await svc.archive_question_bank(mock_db, bank.id)


# ---------------------------------------------------------------------------
# 6.5  Rubric dimension validation
# ---------------------------------------------------------------------------


def test_validate_dimensions_valid() -> None:
    dimensions: list[dict[str, Any]] = [
        {
            "dimension_code": "TECH_DEPTH",
            "name": "Technical Depth",
            "max_score": 100,
            "weight": 0.5,
            "evaluation_criteria": "Evaluate depth of technical knowledge",
        }
    ]
    svc._validate_dimensions(dimensions)  # should not raise


def test_validate_dimensions_missing_field() -> None:
    dimensions: list[dict[str, Any]] = [
        {
            "dimension_code": "TECH_DEPTH",
            "name": "Technical Depth",
            # missing max_score, weight, evaluation_criteria
        }
    ]
    with pytest.raises(ValidationError, match="Dimension 0 is missing required fields"):
        svc._validate_dimensions(dimensions)


async def test_create_rubric_valid(mock_db: AsyncMock) -> None:
    dimensions: list[dict[str, Any]] = [
        {
            "dimension_code": "TECH",
            "name": "Technical",
            "max_score": 100,
            "weight": 1.0,
            "evaluation_criteria": "Technical criteria",
        }
    ]

    await svc.create_rubric(
        mock_db,
        name="Technical Rubric",
        job_role_id=None,
        institution_id=None,
        dimensions=dimensions,
        created_by_user_id=None,
    )

    mock_db.add.assert_called_once()
    added = mock_db.add.call_args[0][0]
    assert added.rubric_status == RubricStatus.DRAFT


async def test_create_rubric_invalid_dimensions(mock_db: AsyncMock) -> None:
    with pytest.raises(ValidationError, match="missing required fields"):
        await svc.create_rubric(
            mock_db,
            name="Bad Rubric",
            job_role_id=None,
            institution_id=None,
            dimensions=[{"dimension_code": "TECH"}],
            created_by_user_id=None,
        )

    mock_db.add.assert_not_called()


async def test_publish_rubric_from_draft(mock_db: AsyncMock) -> None:
    rubric = _make_rubric(RubricStatus.DRAFT)
    mock_db.execute.return_value = _found(rubric)

    await svc.publish_rubric(mock_db, rubric.id)

    assert rubric.rubric_status == RubricStatus.PUBLISHED
    assert rubric.published_at is not None
    mock_db.commit.assert_called_once()


async def test_publish_rubric_not_draft(mock_db: AsyncMock) -> None:
    rubric = _make_rubric(RubricStatus.PUBLISHED)
    mock_db.execute.return_value = _found(rubric)

    with pytest.raises(ValidationError, match="Cannot publish"):
        await svc.publish_rubric(mock_db, rubric.id)


async def test_archive_rubric_from_published(mock_db: AsyncMock) -> None:
    rubric = _make_rubric(RubricStatus.PUBLISHED)
    mock_db.execute.return_value = _found(rubric)

    await svc.archive_rubric(mock_db, rubric.id)

    assert rubric.rubric_status == RubricStatus.ARCHIVED
    mock_db.commit.assert_called_once()


async def test_archive_rubric_not_published(mock_db: AsyncMock) -> None:
    rubric = _make_rubric(RubricStatus.DRAFT)
    mock_db.execute.return_value = _found(rubric)

    with pytest.raises(ValidationError, match="Cannot archive"):
        await svc.archive_rubric(mock_db, rubric.id)


# ---------------------------------------------------------------------------
# 6.6  Configuration hierarchy resolution
# ---------------------------------------------------------------------------


async def test_resolve_configuration_global_only(mock_db: AsyncMock) -> None:
    global_config = _make_config(ConfigurationScope.GLOBAL)

    mock_db.execute.return_value = _found(global_config)

    result = await svc.resolve_configuration(
        mock_db,
        scope_type="GLOBAL",
        institution_id=None,
        session_id=None,
    )

    assert result.scope_type == ConfigurationScope.GLOBAL
    assert result.id == global_config.id


async def test_resolve_configuration_institution_scope(mock_db: AsyncMock) -> None:
    global_config = _make_config(ConfigurationScope.GLOBAL)
    inst_config = _make_config(ConfigurationScope.INSTITUTION)
    institution_id = uuid.uuid4()
    inst_config.institution_id = institution_id

    mock_db.execute.side_effect = [
        _found(global_config),  # GLOBAL lookup
        _found(inst_config),    # INSTITUTION lookup
    ]

    result = await svc.resolve_configuration(
        mock_db,
        scope_type="INSTITUTION",
        institution_id=institution_id,
        session_id=None,
    )

    assert result.scope_type == ConfigurationScope.INSTITUTION
    assert result.id == inst_config.id


async def test_resolve_configuration_session_scope(mock_db: AsyncMock) -> None:
    global_config = _make_config(ConfigurationScope.GLOBAL)
    inst_config = _make_config(ConfigurationScope.INSTITUTION)
    sess_config = _make_config(ConfigurationScope.SESSION)
    institution_id = uuid.uuid4()
    session_id = uuid.uuid4()
    inst_config.institution_id = institution_id
    sess_config.training_session_id = session_id

    mock_db.execute.side_effect = [
        _found(global_config),  # GLOBAL lookup
        _found(inst_config),    # INSTITUTION lookup
        _found(sess_config),    # SESSION lookup
    ]

    result = await svc.resolve_configuration(
        mock_db,
        scope_type="SESSION",
        institution_id=institution_id,
        session_id=session_id,
    )

    assert result.scope_type == ConfigurationScope.SESSION
    assert result.id == sess_config.id


async def test_resolve_configuration_no_config_found(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    with pytest.raises(NotFoundError, match="InterviewConfiguration"):
        await svc.resolve_configuration(
            mock_db,
            scope_type="GLOBAL",
            institution_id=None,
            session_id=None,
        )


async def test_resolve_configuration_institution_fallback_to_global(
    mock_db: AsyncMock,
) -> None:
    global_config = _make_config(ConfigurationScope.GLOBAL)
    institution_id = uuid.uuid4()

    mock_db.execute.side_effect = [
        _found(global_config),  # GLOBAL lookup
        _found(None),           # INSTITUTION lookup — not found
    ]

    result = await svc.resolve_configuration(
        mock_db,
        scope_type="INSTITUTION",
        institution_id=institution_id,
        session_id=None,
    )

    # Falls back to global since no institution config exists
    assert result.scope_type == ConfigurationScope.GLOBAL
    assert result.id == global_config.id


# ---------------------------------------------------------------------------
# 6.7  Job descriptions
# ---------------------------------------------------------------------------


async def test_create_job_description_sets_queued_status(
    mock_db: AsyncMock,
) -> None:
    await svc.create_job_description(
        mock_db,
        uploaded_by_user_id=None,
        title="Senior Backend Engineer",
        company_name="Acme Corp",
        source_url=None,
        raw_text="We are looking for a senior backend engineer...",
        file_asset_id=None,
    )

    mock_db.add.assert_called_once()
    added = mock_db.add.call_args[0][0]
    assert added.analysis_status == AsyncStatus.QUEUED
    mock_db.commit.assert_called_once()


async def test_get_job_description_not_found(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    with pytest.raises(NotFoundError, match="JobDescription"):
        await svc.get_job_description(mock_db, uuid.uuid4())


# ---------------------------------------------------------------------------
# 6.8  Student job targets
# ---------------------------------------------------------------------------


async def test_create_job_target(mock_db: AsyncMock) -> None:
    role = _make_job_role()
    student_profile_id = uuid.uuid4()

    mock_db.execute.return_value = _found(role)  # job_role lookup

    await svc.create_job_target(
        mock_db,
        student_profile_id=student_profile_id,
        job_role_id=role.id,
        job_description_id=None,
        is_primary=True,
    )

    mock_db.add.assert_called_once()
    added = mock_db.add.call_args[0][0]
    assert added.target_status == JobTargetStatus.ACTIVE
    assert added.is_primary is True
    mock_db.commit.assert_called_once()


async def test_create_job_target_bad_role(mock_db: AsyncMock) -> None:
    mock_db.execute.return_value = _found(None)

    with pytest.raises(NotFoundError, match="JobRole"):
        await svc.create_job_target(
            mock_db,
            student_profile_id=uuid.uuid4(),
            job_role_id=uuid.uuid4(),
            job_description_id=None,
            is_primary=False,
        )


async def test_create_job_target_bad_jd(mock_db: AsyncMock) -> None:
    role = _make_job_role()
    jd_id = uuid.uuid4()

    mock_db.execute.side_effect = [
        _found(role),   # job_role lookup
        _found(None),   # jd not found
    ]

    with pytest.raises(NotFoundError, match="JobDescription"):
        await svc.create_job_target(
            mock_db,
            student_profile_id=uuid.uuid4(),
            job_role_id=role.id,
            job_description_id=jd_id,
            is_primary=False,
        )


async def test_list_job_targets(mock_db: AsyncMock) -> None:
    student_profile_id = uuid.uuid4()
    target1 = MagicMock()
    target2 = MagicMock()
    mock_db.execute.return_value = _scalars_all([target1, target2])

    result = await svc.list_job_targets(mock_db, student_profile_id=student_profile_id)

    assert len(result) == 2
    mock_db.execute.assert_called_once()
