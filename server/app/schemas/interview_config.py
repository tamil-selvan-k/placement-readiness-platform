"""Pydantic request/response schemas for Phase 6 — interview configuration & question banks."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 6.1  Job roles
# ---------------------------------------------------------------------------


class JobRoleCreate(BaseModel):
    role_key: str = Field(..., min_length=1, max_length=100)
    display_name: str = Field(..., min_length=1, max_length=160)
    description: str | None = None
    seniority_level: str | None = None


class JobRoleResponse(BaseModel):
    id: uuid.UUID
    role_key: str
    display_name: str
    description: str | None = None
    seniority_level: str | None = None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.1  Technologies
# ---------------------------------------------------------------------------


class TechnologyCreate(BaseModel):
    technology_key: str = Field(..., min_length=1, max_length=140)
    display_name: str = Field(..., min_length=1, max_length=160)
    category: str | None = None
    parent_technology_id: uuid.UUID | None = None


class TechnologyResponse(BaseModel):
    id: uuid.UUID
    technology_key: str
    display_name: str
    category: str | None = None
    parent_technology_id: uuid.UUID | None = None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.2  Competency frameworks
# ---------------------------------------------------------------------------


class CompetencyFrameworkCreate(BaseModel):
    job_role_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=180)
    version_number: int = Field(..., ge=1)
    description: str | None = None


class CompetencyFrameworkResponse(BaseModel):
    id: uuid.UUID
    job_role_id: uuid.UUID
    name: str
    version_number: int
    description: str | None = None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class CompetencyCreate(BaseModel):
    competency_code: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=180)
    parent_competency_id: uuid.UUID | None = None
    description: str | None = None
    category: str | None = None
    sort_order: int = Field(default=0, ge=0)


class CompetencyResponse(BaseModel):
    id: uuid.UUID
    competency_framework_id: uuid.UUID
    competency_code: str
    name: str
    parent_competency_id: uuid.UUID | None = None
    description: str | None = None
    category: str | None = None
    sort_order: int

    model_config = {"from_attributes": True}


class CompetencyTechnologyCreate(BaseModel):
    technology_id: uuid.UUID
    relevance_weight: float = Field(default=1.0, ge=0.0)


class CompetencyTechnologyResponse(BaseModel):
    competency_id: uuid.UUID
    technology_id: uuid.UUID
    relevance_weight: float

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.3  Questions
# ---------------------------------------------------------------------------


class QuestionClassificationCreate(BaseModel):
    classification_type: str = Field(..., pattern="^(COMPETENCY|TECHNOLOGY)$")
    competency_id: uuid.UUID | None = None
    technology_id: uuid.UUID | None = None
    coverage_weight: float | None = None
    relevance: str | None = Field(
        default=None, pattern="^(PRIMARY|SECONDARY|CONTEXTUAL)$"
    )


class QuestionClassificationResponse(BaseModel):
    id: uuid.UUID
    question_id: uuid.UUID
    classification_type: str
    competency_id: uuid.UUID | None = None
    technology_id: uuid.UUID | None = None
    coverage_weight: float | None = None
    relevance: str | None = None

    model_config = {"from_attributes": True}


class QuestionCreate(BaseModel):
    question_key: str = Field(..., min_length=1, max_length=140)
    question_type: str
    question_text: str = Field(..., min_length=1)
    difficulty_level: str
    expected_answer_criteria: dict[str, Any] | None = None
    common_misconceptions: dict[str, Any] | None = None
    reference_answer: str | None = None
    estimated_duration_seconds: int | None = None
    classifications: list[QuestionClassificationCreate] = Field(default_factory=list)


class QuestionResponse(BaseModel):
    id: uuid.UUID
    question_key: str
    question_status: str
    version_number: int
    question_type: str
    question_text: str
    difficulty_level: str
    expected_answer_criteria: dict[str, Any] | None = None
    common_misconceptions: dict[str, Any] | None = None
    reference_answer: str | None = None
    estimated_duration_seconds: int | None = None
    embedding_model: str | None = None
    created_by_user_id: uuid.UUID | None = None
    created_at: datetime
    published_at: datetime | None = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.4  Question banks
# ---------------------------------------------------------------------------


class QuestionBankCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    description: str | None = None
    job_role_id: uuid.UUID | None = None
    scope_type: str = Field(default="GLOBAL", pattern="^(GLOBAL|INSTITUTION)$")
    institution_id: uuid.UUID | None = None


class QuestionBankResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None = None
    job_role_id: uuid.UUID | None = None
    scope_type: str
    institution_id: uuid.UUID | None = None
    created_by_user_id: uuid.UUID | None = None
    bank_status: str
    bank_key: uuid.UUID
    version_number: int
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None

    model_config = {"from_attributes": True}


class QuestionBankItemCreate(BaseModel):
    question_id: uuid.UUID
    sort_order: int = Field(..., ge=0)
    is_mandatory: bool = False
    selection_weight: float = Field(default=1.0, ge=0.0)


class QuestionBankItemResponse(BaseModel):
    id: uuid.UUID
    question_bank_id: uuid.UUID
    question_id: uuid.UUID
    sort_order: int
    is_mandatory: bool
    selection_weight: float

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.5  Evaluation rubrics
# ---------------------------------------------------------------------------


class RubricDimension(BaseModel):
    dimension_code: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=180)
    max_score: float = Field(..., gt=0)
    weight: float = Field(..., gt=0)
    evaluation_criteria: str = Field(..., min_length=1)


class RubricCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=180)
    job_role_id: uuid.UUID | None = None
    institution_id: uuid.UUID | None = None
    dimensions: list[RubricDimension] = Field(..., min_length=1)


class RubricResponse(BaseModel):
    id: uuid.UUID
    name: str
    job_role_id: uuid.UUID | None = None
    institution_id: uuid.UUID | None = None
    rubric_status: str
    created_by_user_id: uuid.UUID | None = None
    revision_number: int
    evaluation_logic_version: str
    dimensions: Any
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.6  Interview configurations
# ---------------------------------------------------------------------------


class InterviewConfigCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    scope_type: str = Field(..., pattern="^(GLOBAL|INSTITUTION|SESSION)$")
    institution_id: uuid.UUID | None = None
    training_session_id: uuid.UUID | None = None
    parent_configuration_id: uuid.UUID | None = None
    evaluation_rubric_id: uuid.UUID
    default_duration_minutes: int = Field(default=30, ge=5, le=180)
    difficulty_level: str = "MEDIUM"
    technical_enabled: bool = True
    communication_enabled: bool = True
    coding_enabled: bool = True
    system_design_enabled: bool = True
    behavioural_enabled: bool = True
    core_concepts_enabled: bool = True
    max_followups_per_question: int = Field(default=2, ge=0, le=10)
    max_followups_per_section: int = Field(default=4, ge=0, le=20)
    technical_weight: float = Field(default=0.98, ge=0.0, le=1.0)
    communication_weight: float = Field(default=0.02, ge=0.0, le=1.0)
    behavioural_in_overall: bool = False
    question_distribution: dict[str, Any] | None = None
    additional_settings: dict[str, Any] | None = None


class InterviewConfigResponse(BaseModel):
    id: uuid.UUID
    name: str
    scope_type: str
    institution_id: uuid.UUID | None = None
    training_session_id: uuid.UUID | None = None
    parent_configuration_id: uuid.UUID | None = None
    configuration_status: str
    created_by_user_id: uuid.UUID | None = None
    revision_number: int
    default_duration_minutes: int
    difficulty_level: str
    technical_enabled: bool
    communication_enabled: bool
    coding_enabled: bool
    system_design_enabled: bool
    behavioural_enabled: bool
    core_concepts_enabled: bool
    max_followups_per_question: int
    max_followups_per_section: int
    evaluation_rubric_id: uuid.UUID
    technical_weight: float
    communication_weight: float
    behavioural_in_overall: bool
    scoring_formula_version: str
    question_distribution: dict[str, Any] | None = None
    additional_settings: dict[str, Any] | None = None
    schema_version: int
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None

    model_config = {"from_attributes": True}


class ResolvedConfigResponse(BaseModel):
    """Merged effective configuration from GLOBAL -> INSTITUTION -> SESSION hierarchy."""

    effective_scope: str
    configuration_id: uuid.UUID
    name: str
    default_duration_minutes: int
    difficulty_level: str
    technical_enabled: bool
    communication_enabled: bool
    coding_enabled: bool
    system_design_enabled: bool
    behavioural_enabled: bool
    core_concepts_enabled: bool
    max_followups_per_question: int
    max_followups_per_section: int
    evaluation_rubric_id: uuid.UUID
    technical_weight: float
    communication_weight: float
    behavioural_in_overall: bool
    scoring_formula_version: str
    question_distribution: dict[str, Any] | None = None
    additional_settings: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# 6.7  Job descriptions
# ---------------------------------------------------------------------------


class JobDescriptionCreate(BaseModel):
    title: str | None = None
    company_name: str | None = None
    source_url: str | None = None
    raw_text: str = Field(..., min_length=1)
    file_asset_id: uuid.UUID | None = None


class JobDescriptionResponse(BaseModel):
    id: uuid.UUID
    uploaded_by_user_id: uuid.UUID | None = None
    file_asset_id: uuid.UUID | None = None
    title: str | None = None
    company_name: str | None = None
    source_url: str | None = None
    raw_text: str
    created_at: datetime
    analysis_status: str | None = None
    analysis_version: int
    analysis_result: dict[str, Any] | None = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# 6.8  Student job targets
# ---------------------------------------------------------------------------


class JobTargetCreate(BaseModel):
    job_role_id: uuid.UUID
    job_description_id: uuid.UUID | None = None
    is_primary: bool = False


class JobTargetResponse(BaseModel):
    id: uuid.UUID
    student_profile_id: uuid.UUID
    job_role_id: uuid.UUID
    job_description_id: uuid.UUID | None = None
    target_status: str
    is_primary: bool
    created_at: datetime
    archived_at: datetime | None = None

    model_config = {"from_attributes": True}
