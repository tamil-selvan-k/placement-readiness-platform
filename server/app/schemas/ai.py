"""AI and external-service integration schemas (Phase 9)."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ResumeExtractionResult(BaseModel):
    """Structured output from the RESUME_EXTRACTION LLM operation."""

    model_config = ConfigDict(from_attributes=True)

    skills: list[str] = []
    projects: list[dict[str, Any]] = []
    experience: list[dict[str, Any]] = []
    education: list[dict[str, Any]] = []
    technologies: list[str] = []
    claims: list[str] = []


class JDAnalysisResult(BaseModel):
    """Structured output from the JOB_DESCRIPTION_ANALYSIS LLM operation."""

    model_config = ConfigDict(from_attributes=True)

    required_skills: list[str] = []
    technologies: list[str] = []
    experience_level: str = ""
    competencies: list[str] = []
    seniority: str = ""


class MemoryUpdate(BaseModel):
    """Memory observations extracted from an LLM follow-up decision."""

    model_config = ConfigDict(from_attributes=True)

    new_covered_topics: list[str] = []
    strengths_observed: list[str] = []
    weaknesses_observed: list[str] = []
    misconceptions: list[str] = []
    unresolved_topics: list[str] = []


class FollowUpDecision(BaseModel):
    """Structured output from the FOLLOW_UP LLM operation."""

    model_config = ConfigDict(from_attributes=True)

    should_follow_up: bool
    follow_up_text: str | None = None
    reasoning: str = ""
    request_extra_followup: bool = False  # LLM can request one extra beyond the budget when evaluation requires it
    memory_update: MemoryUpdate = Field(default_factory=MemoryUpdate)


class ClarificationDecision(BaseModel):
    """Structured output from the CLARIFICATION LLM operation."""

    model_config = ConfigDict(from_attributes=True)

    clarification_text: str


class IntentClassification(BaseModel):
    """Structured output from the INTENT_CLASSIFICATION LLM operation."""

    model_config = ConfigDict(from_attributes=True)

    intent: Literal["GENUINE", "ANSWER_SEEKING", "IRRELEVANT", "INJECTION"]
    confidence: float = 1.0
    reasoning: str = ""


class SpeechAnalysisResult(BaseModel):
    """Structured output from the SPEECH_ANALYSIS LLM operation."""

    model_config = ConfigDict(from_attributes=True)

    clarity_score: float
    relevance_score: float
    speech_feedback: dict[str, Any] = {}


class CodingProblem(BaseModel):
    """A coding problem returned by the coding platform adapter."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str
    difficulty: str
    category: str
    examples: list[dict[str, Any]] = []
    constraints: list[str] = []


class CodingResult(BaseModel):
    """Result from a coding submission."""

    model_config = ConfigDict(from_attributes=True)

    submission_id: str
    status: str
    passed_test_cases: int = 0
    total_test_cases: int = 0
    runtime_ms: int | None = None
    memory_kb: int | None = None
    compile_error: str | None = None
    output_summary: str | None = None


class TranscriptionJobResponse(BaseModel):
    """Response schema for transcription job status and speech metrics."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    transcription_status: str
    transcript_text: str | None = None
    speaking_rate_wpm: float | None = None
    filler_word_count: int | None = None
    long_pause_count: int | None = None
    clarity_score: float | None = None
    relevance_score: float | None = None
    speech_feedback: dict[str, Any] | None = None
    speech_analysis_status: str | None = None
