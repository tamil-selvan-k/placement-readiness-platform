"""Pydantic schemas for evaluation and report endpoints (Phase 10)."""

from __future__ import annotations

import uuid  # noqa: TC003
from datetime import datetime  # noqa: TC003
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.enums import (
    ConsentScope,
    ConsentStatus,
    EvaluationStatus,
    EvaluationType,
    ExportFormat,
    ExportScope,
    ExportStatus,
    RecommendationStatus,
    ReportSnapshotStatus,
    ReportStatus,
)


class DimensionResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    dimension_code_snapshot: str
    score: float | None
    max_score: float
    confidence: float | None
    evaluation_status: EvaluationStatus
    rationale: str | None


class EvaluationResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    interview_attempt_id: uuid.UUID
    evaluation_type: EvaluationType
    evaluation_status: EvaluationStatus
    score: float | None
    confidence: float | None
    revision_number: int
    evaluated_at: datetime | None
    dimensions: list[DimensionResultResponse] = []


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    interview_attempt_id: uuid.UUID
    report_status: ReportStatus
    snapshot_status: ReportSnapshotStatus
    version_number: int
    report_payload: dict[str, Any] | None = None
    content_sha256: str | None = None
    generated_at: datetime | None = None
    finalized_at: datetime | None = None
    created_at: datetime


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    student_profile_id: uuid.UUID
    recommendation_text: str
    rationale: str | None
    priority: int
    recommendation_status: RecommendationStatus
    created_at: datetime


class ReportExportRequest(BaseModel):
    export_scope: ExportScope
    interview_report_id: uuid.UUID | None = None
    student_group_id: uuid.UUID | None = None
    institution_id: uuid.UUID | None = None
    export_format: ExportFormat = ExportFormat.XLSX


class ReportExportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    export_status: ExportStatus
    export_format: ExportFormat
    export_scope: ExportScope
    requested_at: datetime
    completed_at: datetime | None = None


class ConsentCreateRequest(BaseModel):
    trainer_profile_id: uuid.UUID
    consent_scope: ConsentScope = ConsentScope.VIEW


class ConsentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    interview_report_id: uuid.UUID
    trainer_profile_id: uuid.UUID
    consent_status: ConsentStatus
    consent_scope: ConsentScope
    granted_at: datetime
