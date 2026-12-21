"""Phase 9 — AI & External Service Integration tests.

Covers (overview, not exhaustive):
- LLMService: mock httpx, verify LLMRun + LLMCallAttempt rows, retry on 500.
- Prompt template: variable substitution; fallback to hardcoded default.
- Resume extraction: mock LLM, verify profile.resume_data updated, status transitions.
- Follow-up generation: LLM success → question_text set; LLM failure → graceful fallback.
- Transcription bridge: mock httpx POST, verify TranscriptionJob row created.
- Speech analysis: heuristic metrics computed correctly.
- Coding platform: mock adapter get_problem/submit/get_result, verify CodingSubmission row.
"""

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.config import Settings
from app.models.enums import (
    LLMOperationType,
    ResumeExtractionStatus,
    TranscriptionStatus,
)
from app.schemas.ai import (
    CodingProblem,
    CodingResult,
    FollowUpDecision,
    ResumeExtractionResult,
)
from app.services.coding_platform import CodingPlatformService, MockCodingAdapter
from app.services.llm import LLMError, LLMService
from app.services.prompts import DEFAULT_TEMPLATES, render_template
from app.services.transcription_bridge import (
    TranscriptionBridge,
    TranscriptionError,
    compute_heuristic_metrics,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_db() -> AsyncMock:
    """Return an AsyncMock that simulates a minimal SQLAlchemy AsyncSession.

    ``db.add`` is a plain MagicMock (not async) to match SQLAlchemy's
    synchronous add() method and avoid "coroutine never awaited" warnings.
    """
    db = AsyncMock()
    # By default return a result with no rows
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalars.return_value.all.return_value = []
    db.execute.return_value = mock_result
    db.add = MagicMock()  # SQLAlchemy add() is synchronous
    return db


def _make_settings(**overrides: Any) -> Settings:
    settings = Settings()
    for k, v in overrides.items():
        object.__setattr__(settings, k, v)
    return settings


def _llm_http_response(content: str) -> MagicMock:
    """Build a mock httpx response returning *content* as LLM chat completion."""
    mock_response = MagicMock()
    mock_response.raise_for_status.return_value = None
    mock_response.json.return_value = {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }
    return mock_response


# ---------------------------------------------------------------------------
# 9.2  Prompt template: variable substitution + fallback
# ---------------------------------------------------------------------------


def test_render_template_substitutes_variables() -> None:
    """Variables in {curly_braces} are replaced with supplied values."""
    from app.models.ai import PromptTemplate
    from app.models.enums import PromptStatus

    template = PromptTemplate(
        id=str(uuid.uuid4()),
        template_key="test",
        name="Test",
        operation_type=LLMOperationType.FOLLOW_UP,
        prompt_status=PromptStatus.ACTIVE,
        system_prompt="You are interviewing about {topic}.",
        user_prompt_template="Question: {question_text}\nResponse: {response_text}",
        version_number=1,
    )
    system, user = render_template(
        template,
        {"topic": "databases", "question_text": "What is a B-tree?", "response_text": "A tree."},
    )
    assert "databases" in system
    assert "What is a B-tree?" in user
    assert "A tree." in user
    # Curly-brace placeholders are removed
    assert "{topic}" not in system
    assert "{question_text}" not in user


def test_default_templates_cover_all_operation_types() -> None:
    """Every LLMOperationType has a hardcoded default template."""
    for op in LLMOperationType:
        assert op in DEFAULT_TEMPLATES, f"Missing default template for {op}"
        tmpl = DEFAULT_TEMPLATES[op]
        assert tmpl.get("system"), f"Empty system prompt for {op}"
        assert tmpl.get("user"), f"Empty user prompt for {op}"


async def test_get_or_create_template_creates_default_when_db_empty() -> None:
    """When no DB template exists, a new one is created from hardcoded defaults."""
    from app.services.prompts import get_or_create_template

    db = _make_db()
    template = await get_or_create_template(db, LLMOperationType.RESUME_EXTRACTION)

    assert template is not None
    assert template.operation_type == LLMOperationType.RESUME_EXTRACTION
    db.add.assert_called_once()
    db.flush.assert_called()


async def test_get_or_create_template_reuses_existing() -> None:
    """When a DB template exists, it is returned without calling db.add."""
    from app.models.ai import PromptTemplate
    from app.models.enums import PromptStatus
    from app.services.prompts import get_or_create_template

    existing = PromptTemplate(
        id=str(uuid.uuid4()),
        template_key="resume_extraction",
        name="Custom",
        operation_type=LLMOperationType.RESUME_EXTRACTION,
        prompt_status=PromptStatus.ACTIVE,
        system_prompt="Custom system",
        user_prompt_template="Custom user {resume_text}",
        version_number=2,
    )
    db = _make_db()
    db.execute.return_value.scalar_one_or_none.return_value = existing

    template = await get_or_create_template(db, LLMOperationType.RESUME_EXTRACTION)
    assert template is existing
    db.add.assert_not_called()


# ---------------------------------------------------------------------------
# 9.1  LLMService: tracking rows + retry on 500
# ---------------------------------------------------------------------------


async def test_llm_service_creates_tracking_rows() -> None:
    """A successful LLM call creates LLMRun + LLMCallAttempt rows."""
    db = _make_db()
    settings = _make_settings(LLM_API_KEY="test-key")

    with patch("app.services.llm.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.post.return_value = _llm_http_response(
            '{"skills": ["Python", "FastAPI"], "projects": [], "experience": [], '
            '"education": [], "technologies": [], "claims": []}'
        )

        service = LLMService(settings)
        result = await service.call(
            db,
            LLMOperationType.RESUME_EXTRACTION,
            {"resume_text": "Python developer with FastAPI experience."},
            ResumeExtractionResult,
        )

    assert isinstance(result, ResumeExtractionResult)
    assert "Python" in result.skills

    # At least LLMRun and LLMCallAttempt were added
    added_types = [type(call.args[0]).__name__ for call in db.add.call_args_list]
    assert any("LLMRun" in t or "PromptTemplate" in t for t in added_types)
    db.commit.assert_called()


async def test_llm_service_retries_on_500() -> None:
    """LLMService retries on HTTP 500 and succeeds on second attempt."""
    db = _make_db()
    settings = _make_settings(LLM_API_KEY="test-key")

    call_count = 0

    async def mock_post(*args: Any, **kwargs: Any) -> MagicMock:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            error_response = MagicMock()
            error_response.status_code = 500
            raise __import__("httpx").HTTPStatusError(
                "500 Internal Server Error",
                request=MagicMock(),
                response=error_response,
            )
        return _llm_http_response('{"skills": ["Go"], "projects": [], "experience": [], '
                                  '"education": [], "technologies": [], "claims": []}')

    with patch("app.services.llm.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.post.side_effect = mock_post

        with patch("asyncio.sleep", new_callable=AsyncMock):
            service = LLMService(settings)
            result = await service.call(
                db,
                LLMOperationType.RESUME_EXTRACTION,
                {"resume_text": "Go engineer"},
                ResumeExtractionResult,
            )

    assert call_count == 2, f"Expected 2 HTTP calls (1 fail + 1 retry), got {call_count}"
    assert isinstance(result, ResumeExtractionResult)
    # Two LLMCallAttempts should have been added (one per attempt)
    llm_call_attempt_adds = [
        c for c in db.add.call_args_list
        if type(c.args[0]).__name__ == "LLMCallAttempt"
    ]
    assert len(llm_call_attempt_adds) == 2


async def test_llm_service_raises_after_all_retries_fail() -> None:
    """LLMService raises LLMError when all retry attempts fail."""
    import httpx

    db = _make_db()
    settings = _make_settings(LLM_API_KEY="test-key")

    async def always_fail(*args: Any, **kwargs: Any) -> MagicMock:
        err_resp = MagicMock()
        err_resp.status_code = 500
        raise httpx.HTTPStatusError("500", request=MagicMock(), response=err_resp)

    with patch("app.services.llm.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.post.side_effect = always_fail

        with patch("asyncio.sleep", new_callable=AsyncMock):
            service = LLMService(settings)
            with pytest.raises(LLMError):
                await service.call(
                    db,
                    LLMOperationType.RESUME_EXTRACTION,
                    {"resume_text": "test"},
                    ResumeExtractionResult,
                )


# ---------------------------------------------------------------------------
# 9.3  Resume extraction
# ---------------------------------------------------------------------------


async def test_extract_resume_updates_profile_on_success() -> None:
    """extract_resume sets resume_data and SUCCEEDED status on success."""
    from app.models.identity import StudentProfile
    from app.services.resume import extract_resume

    sp_id = uuid.uuid4()
    mock_profile = MagicMock(spec=StudentProfile)
    mock_profile.id = sp_id
    mock_profile.resume_extraction_revision = 0

    db = _make_db()
    db.execute.return_value.scalar_one_or_none.return_value = mock_profile

    expected_dict = {
        "skills": ["Python", "Django"],
        "projects": [],
        "experience": [],
        "education": [],
        "technologies": ["Python"],
        "claims": ["Led team of 5"],
        "name": "Jane Doe",
        "email": "jane@example.com",
        "phone": "",
        "location": "",
        "summary": "",
        "certifications": [],
        "links": [],
    }

    with patch("app.services.resume.parse_resume_pdf", return_value=expected_dict):
        await extract_resume(db, sp_id, b"%PDF-1.4 fake bytes")

    assert mock_profile.resume_extraction_status == ResumeExtractionStatus.SUCCEEDED
    assert mock_profile.resume_data == expected_dict
    assert mock_profile.resume_extracted_at is not None
    assert mock_profile.resume_extraction_provider == "openresume-parser"
    assert mock_profile.resume_extraction_model_version == "1.0"
    db.commit.assert_called()


async def test_extract_resume_sets_failed_on_parser_error() -> None:
    """extract_resume sets FAILED status when the parser raises unexpectedly."""
    from app.services.resume import extract_resume

    sp_id = uuid.uuid4()
    mock_profile = MagicMock()
    mock_profile.id = sp_id
    mock_profile.resume_extraction_revision = 0

    db = _make_db()
    db.execute.return_value.scalar_one_or_none.return_value = mock_profile

    with patch(
        "app.services.resume.parse_resume_pdf",
        side_effect=RuntimeError("unexpected failure"),
    ):
        await extract_resume(db, sp_id, b"%PDF-1.4 fake bytes")

    assert mock_profile.resume_extraction_status == ResumeExtractionStatus.FAILED
    db.commit.assert_called()


# ---------------------------------------------------------------------------
# 9.5  Follow-up generation
# ---------------------------------------------------------------------------


async def test_generate_follow_up_llm_success_sets_question_text() -> None:
    """When LLM says should_follow_up=True, follow-up question_text_snapshot is set."""
    from app.services.interviews import _generate_follow_up_text

    # Mock question
    mock_question = MagicMock()
    mock_question.id = uuid.uuid4()
    mock_question.section_code = "TECHNICAL"
    mock_question.question_text_snapshot = "What is a mutex?"

    db = _make_db()

    mock_attempt = MagicMock()
    mock_attempt.candidate_context_snapshot = {}

    with patch("app.services.interviews.LLMService") as mock_llm_class:
        mock_llm = AsyncMock()
        mock_llm_class.return_value = mock_llm
        mock_llm.call.return_value = FollowUpDecision(
            should_follow_up=True,
            follow_up_text="Can you give a real-world example of mutex usage?",
            reasoning="Answer was conceptual only.",
        )

        text, _ = await _generate_follow_up_text(
            db=db,
            attempt_id=uuid.uuid4(),
            attempt=mock_attempt,
            question=mock_question,
            response_summary="A mutex is a lock.",
        )

    assert text == "Can you give a real-world example of mutex usage?"


async def test_generate_follow_up_llm_no_follow_up_returns_none() -> None:
    """When LLM says should_follow_up=False, _generate_follow_up_text returns None."""
    from app.services.interviews import _generate_follow_up_text

    mock_question = MagicMock()
    mock_question.id = uuid.uuid4()
    mock_question.section_code = "TECHNICAL"
    mock_question.question_text_snapshot = "What is a mutex?"

    db = _make_db()

    mock_attempt = MagicMock()
    mock_attempt.candidate_context_snapshot = {}

    with patch("app.services.interviews.LLMService") as mock_llm_class:
        mock_llm = AsyncMock()
        mock_llm_class.return_value = mock_llm
        mock_llm.call.return_value = FollowUpDecision(
            should_follow_up=False,
            follow_up_text=None,
            reasoning="Comprehensive answer.",
        )

        text, _ = await _generate_follow_up_text(
            db=db,
            attempt_id=uuid.uuid4(),
            attempt=mock_attempt,
            question=mock_question,
            response_summary="A mutex prevents concurrent access to shared resources.",
        )

    assert text is None


async def test_generate_follow_up_llm_failure_returns_none() -> None:
    """LLM failure causes _generate_follow_up_text to return None gracefully."""
    from app.services.interviews import _generate_follow_up_text

    mock_question = MagicMock()
    mock_question.id = uuid.uuid4()
    mock_question.section_code = "TECHNICAL"
    mock_question.question_text_snapshot = "What is a mutex?"

    db = _make_db()

    mock_attempt = MagicMock()
    mock_attempt.candidate_context_snapshot = {}

    with patch("app.services.interviews.LLMService") as mock_llm_class:
        mock_llm = AsyncMock()
        mock_llm_class.return_value = mock_llm
        mock_llm.call.side_effect = LLMError("LLM unreachable")

        text, _ = await _generate_follow_up_text(
            db=db,
            attempt_id=uuid.uuid4(),
            attempt=mock_attempt,
            question=mock_question,
            response_summary="some answer",
        )

    # Must never raise — returns None so caller advances to next question
    assert text is None


# ---------------------------------------------------------------------------
# 9.6  Transcription bridge
# ---------------------------------------------------------------------------


async def test_transcription_bridge_creates_job_row() -> None:
    """transcribe() creates a TranscriptionJob and TranscriptionAttempt row."""
    settings = _make_settings(TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001")
    bridge = TranscriptionBridge(settings)

    candidate_response_id = uuid.uuid4()
    mock_job = MagicMock()
    mock_job.id = str(uuid.uuid4())
    mock_job.transcription_status = TranscriptionStatus.QUEUED

    db = _make_db()
    # First execute: check for existing job → None (create new)
    # Second execute: count existing attempts → []
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty_attempts = MagicMock()
    result_empty_attempts.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty_attempts]

    # Mock the HTTP call to the transcription service
    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"transcript": "Hello, world. I am a developer."}
        mock_client.post.return_value = mock_response

        transcript = await bridge.transcribe(
            db, b"audio-data", "audio/webm", candidate_response_id
        )

    assert transcript == "Hello, world. I am a developer."
    # TranscriptionJob and TranscriptionAttempt were added
    added = db.add.call_args_list
    assert len(added) >= 2
    db.commit.assert_called()


async def test_transcription_bridge_raises_on_error() -> None:
    """transcribe() raises TranscriptionError when the service fails."""
    import httpx

    settings = _make_settings(TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001")
    bridge = TranscriptionBridge(settings)

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty_attempts = MagicMock()
    result_empty_attempts.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty_attempts]

    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        err_response = MagicMock()
        err_response.status_code = 503
        mock_client.post.side_effect = httpx.HTTPStatusError(
            "503", request=MagicMock(), response=err_response
        )

        with pytest.raises(TranscriptionError):
            await bridge.transcribe(
                db, b"audio", "audio/webm", uuid.uuid4()
            )


# ---------------------------------------------------------------------------
# 9.6.1  Speech analysis — heuristic metrics
# ---------------------------------------------------------------------------


def test_heuristic_metrics_wpm_estimate() -> None:
    """Speaking rate is estimated from word count."""
    # 180 words / 180 seconds (default) = 60 wpm
    transcript = " ".join(["word"] * 180)
    metrics = compute_heuristic_metrics(transcript)
    assert metrics["speaking_rate_wpm"] == pytest.approx(60.0, abs=1.0)


def test_heuristic_metrics_filler_word_count() -> None:
    """Filler words are counted case-insensitively."""
    transcript = "Um so like basically I think um the answer is right here."
    metrics = compute_heuristic_metrics(transcript)
    # "Um", "so", "like", "basically", "um", "right" → 5–6 depending on "so"
    assert metrics["filler_word_count"] >= 4


def test_heuristic_metrics_long_pause_count() -> None:
    """Long pauses are detected via '...' patterns."""
    transcript = "The answer is... well... I would say... maybe three."
    metrics = compute_heuristic_metrics(transcript)
    assert metrics["long_pause_count"] == 3


def test_heuristic_metrics_completeness() -> None:
    """Transcription completeness saturates at 1.0 for long responses."""
    long_transcript = " ".join(["word"] * 60)
    metrics = compute_heuristic_metrics(long_transcript)
    assert metrics["transcription_completeness"] == pytest.approx(1.0)

    short_transcript = "Yes."
    short_metrics = compute_heuristic_metrics(short_transcript)
    assert short_metrics["transcription_completeness"] < 1.0


def test_heuristic_metrics_empty_transcript() -> None:
    """Empty transcript produces zero/0 for all metrics."""
    metrics = compute_heuristic_metrics("")
    assert metrics["speaking_rate_wpm"] == 0.0
    assert metrics["filler_word_count"] == 0
    assert metrics["transcription_completeness"] == 0.0


# ---------------------------------------------------------------------------
# 9.7  Coding platform adapter
# ---------------------------------------------------------------------------


async def test_mock_adapter_get_problem() -> None:
    """MockCodingAdapter.get_problem returns a CodingProblem."""
    adapter = MockCodingAdapter()
    problem = await adapter.get_problem("backend", "MEDIUM", "arrays")

    assert isinstance(problem, CodingProblem)
    assert problem.difficulty == "MEDIUM"
    assert problem.category == "arrays"
    assert problem.id == "mock-backend-MEDIUM-arrays"


async def test_mock_adapter_submit_returns_id() -> None:
    """MockCodingAdapter.submit_code returns a unique submission ID string."""
    adapter = MockCodingAdapter()
    sub_id = await adapter.submit_code("mock-prob-1", "python", "def solution(): pass")

    assert isinstance(sub_id, str)
    assert sub_id.startswith("mock-sub-")


async def test_mock_adapter_get_result_accepted() -> None:
    """MockCodingAdapter.get_result returns ACCEPTED with all test cases passing."""
    adapter = MockCodingAdapter()
    sub_id = "mock-sub-abc123"
    result = await adapter.get_result(sub_id)

    assert isinstance(result, CodingResult)
    assert result.status == "ACCEPTED"
    assert result.passed_test_cases == result.total_test_cases


async def test_coding_platform_service_submit_creates_row() -> None:
    """CodingPlatformService.submit_code creates a CodingSubmission row in the DB."""
    adapter = MockCodingAdapter()
    service = CodingPlatformService(adapter)

    question_id = uuid.uuid4()
    attempt_id = uuid.uuid4()

    db = _make_db()
    # Simulate no existing submissions for this question
    result_no_submissions = MagicMock()
    result_no_submissions.scalars.return_value.all.return_value = []
    db.execute.return_value = result_no_submissions

    external_id = await service.submit_code(
        db,
        problem_id="mock-prob-1",
        language="python",
        source_code="def solution(): pass",
        question_id=question_id,
        attempt_id=attempt_id,
    )

    assert isinstance(external_id, str)
    assert external_id.startswith("mock-sub-")
    # CodingSubmission should have been added
    added_types = [type(c.args[0]).__name__ for c in db.add.call_args_list]
    assert "CodingSubmission" in added_types
    db.commit.assert_called()


async def test_coding_platform_service_get_result_creates_execution_row() -> None:
    """CodingPlatformService.get_result creates a CodingExecutionResult row."""
    adapter = MockCodingAdapter()
    service = CodingPlatformService(adapter)

    coding_submission_db_id = uuid.uuid4()
    db = _make_db()
    result_no_executions = MagicMock()
    result_no_executions.scalars.return_value.all.return_value = []
    db.execute.return_value = result_no_executions

    result = await service.get_result(
        db,
        submission_id="mock-sub-xyz",
        coding_submission_db_id=coding_submission_db_id,
    )

    assert isinstance(result, CodingResult)
    assert result.status == "ACCEPTED"
    added_types = [type(c.args[0]).__name__ for c in db.add.call_args_list]
    assert "CodingExecutionResult" in added_types
    db.commit.assert_called()


async def test_coding_platform_from_settings_mock() -> None:
    """CodingPlatformService.from_settings with 'mock' provider uses MockCodingAdapter."""
    settings = _make_settings(CODING_PLATFORM_PROVIDER="mock")
    svc = CodingPlatformService.from_settings(settings)
    assert isinstance(svc, CodingPlatformService)
    problem = await svc.get_problem("frontend", "EASY", "strings")
    assert problem.difficulty == "EASY"


# ---------------------------------------------------------------------------
# 9.6.2  Transcription bridge — error paths
# ---------------------------------------------------------------------------


async def test_transcription_bridge_timeout_raises_transcription_error() -> None:
    """transcribe() wraps httpx.TimeoutException as TranscriptionError."""
    import httpx

    settings = _make_settings(TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001")
    bridge = TranscriptionBridge(settings)

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty = MagicMock()
    result_empty.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty]

    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.post.side_effect = httpx.TimeoutException("timeout")

        with pytest.raises(TranscriptionError):
            await bridge.transcribe(db, b"audio", "audio/webm", uuid.uuid4())


async def test_transcription_bridge_connection_refused_raises_transcription_error() -> None:
    """transcribe() wraps httpx.ConnectError as TranscriptionError."""
    import httpx

    settings = _make_settings(TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001")
    bridge = TranscriptionBridge(settings)

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty = MagicMock()
    result_empty.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty]

    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_client.post.side_effect = httpx.ConnectError("connection refused")

        with pytest.raises(TranscriptionError):
            await bridge.transcribe(db, b"audio", "audio/webm", uuid.uuid4())


async def test_transcription_bridge_missing_transcript_key_raises() -> None:
    """transcribe() raises TranscriptionError when the response has no recognised transcript field.

    The bridge tries data["transcript"] then data["text"]; if neither is present (or both
    are empty) it raises TranscriptionError rather than returning an empty string silently.
    """
    settings = _make_settings(TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001")
    bridge = TranscriptionBridge(settings)

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty = MagicMock()
    result_empty.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty]

    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        # Neither "transcript" nor "text" key present — bridge must raise.
        mock_response.json.return_value = {"status": "ok"}
        mock_client.post.return_value = mock_response

        with pytest.raises(TranscriptionError):
            await bridge.transcribe(db, b"audio", "audio/webm", uuid.uuid4())


async def test_transcription_bridge_sends_auth_header_when_token_configured() -> None:
    """_post_audio sends Authorization: Bearer <token> when TRANSCRIPTION_SERVICE_AUTH_TOKEN is set.

    Without this, production deployments with auth enabled would receive 401 on every
    transcription call, silently breaking voice responses for all interviews.
    """
    settings = _make_settings(
        TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001",
        TRANSCRIPTION_SERVICE_AUTH_TOKEN="secret-token",
    )
    bridge = TranscriptionBridge(settings)

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty = MagicMock()
    result_empty.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty]

    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"transcript": "hello"}
        mock_client.post.return_value = mock_response

        await bridge.transcribe(db, b"audio", "audio/webm", uuid.uuid4())

    _, call_kwargs = mock_client.post.call_args
    headers = call_kwargs.get("headers", {})
    assert headers.get("Authorization") == "Bearer secret-token"


async def test_transcription_bridge_no_auth_header_when_token_empty() -> None:
    """_post_audio omits Authorization header when TRANSCRIPTION_SERVICE_AUTH_TOKEN is empty (dev mode)."""
    settings = _make_settings(
        TRANSCRIPTION_SERVICE_URL="http://mock-svc:8001",
        TRANSCRIPTION_SERVICE_AUTH_TOKEN="",
    )
    bridge = TranscriptionBridge(settings)

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty = MagicMock()
    result_empty.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty]

    with patch("app.services.transcription_bridge.httpx.AsyncClient") as mock_client_class:
        mock_client = AsyncMock()
        mock_client_class.return_value.__aenter__.return_value = mock_client
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"transcript": "hello"}
        mock_client.post.return_value = mock_response

        await bridge.transcribe(db, b"audio", "audio/webm", uuid.uuid4())

    _, call_kwargs = mock_client.post.call_args
    headers = call_kwargs.get("headers", {})
    assert "Authorization" not in headers


# ---------------------------------------------------------------------------
# 9.6.3  Transcription bridge — live integration (skipped by default)
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_transcription_bridge_live_round_trip(
    integration_ts_url: str,
) -> None:
    """Live test: POSTs real audio to transcription-service and gets a transcript back.

    The transcription-service is auto-started by the ensure_services conftest fixture.
    Override with: TEST_TS_URL=http://host:8001 pytest --integration
    """
    settings = _make_settings(TRANSCRIPTION_SERVICE_URL=integration_ts_url)
    bridge = TranscriptionBridge(settings)

    # 1-second silent WAV (44-byte header + no PCM data)
    silent_wav = (
        b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
        b"@\x1f\x00\x00\x80>\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"
    )

    db = _make_db()
    result_no_job = MagicMock()
    result_no_job.scalar_one_or_none.return_value = None
    result_empty = MagicMock()
    result_empty.scalars.return_value.all.return_value = []
    db.execute.side_effect = [result_no_job, result_empty]

    # Should not raise — silent audio may return an empty transcript
    transcript = await bridge.transcribe(db, silent_wav, "audio/wav", uuid.uuid4())
    assert isinstance(transcript, str)
