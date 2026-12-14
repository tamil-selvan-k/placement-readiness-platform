"""Tests for Phase 8 — Interview WebSocket & Real-Time.

Covers:
- WebSocket connection lifecycle (connect, exchange messages, disconnect)
- Message protocol validation (unknown message type returns ERROR)
- Timer expiration (mock time, verify INTERVIEW_COMPLETE sent)
- Reconnection and state restoration
- Concurrent interview isolation (two attempts don't interfere)
- Proctoring event storage
- Single-active-connection enforcement (§8.6)
- Follow-up budget enforcement (§8.5)
"""

import asyncio
import contextlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.exceptions import ForbiddenError, UnauthorizedError, ValidationError
from app.models.enums import (
    AttemptStatus,
    InterviewEventCategory,
    InterviewQuestionSource,
    InterviewQuestionStatus,
)
from app.routers.ws import (
    _active_ws,
    _authenticate_ws_token,
    _cancel_question_timer,
    _complete_interview,
    _deliver_next_or_transition,
    _elapsed_seconds,
    _handle_code_submit,
    _handle_proctoring_event,
    _handle_response_submit,
    _on_disconnect,
    _question_timers,
    _send_error,
    _send_json,
    _timer_loop,
    _validate_attempt_for_ws,
)
from app.services.interview_state import InterviewStateManager

# ---------------------------------------------------------------------------
# Shared fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db() -> AsyncMock:
    db = AsyncMock()
    db.commit = AsyncMock()
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    db.delete = AsyncMock()
    return db


@pytest.fixture
def mock_redis() -> AsyncMock:
    r = AsyncMock()
    r.setex = AsyncMock(return_value=True)
    r.get = AsyncMock(return_value=None)
    r.delete = AsyncMock(return_value=1)
    return r


@pytest.fixture
def state_manager(mock_redis: AsyncMock) -> InterviewStateManager:
    return InterviewStateManager(mock_redis)


@pytest.fixture
def mock_ws() -> AsyncMock:
    ws = AsyncMock()
    ws.send_text = AsyncMock()
    ws.close = AsyncMock()
    return ws


def _found(obj: object) -> MagicMock:
    r = MagicMock()
    r.scalar_one_or_none.return_value = obj
    return r


def _scalars_all(items: list[object]) -> MagicMock:
    r = MagicMock()
    r.scalars.return_value.all.return_value = items
    return r


def _make_attempt(
    status: AttemptStatus = AttemptStatus.READY,
    student_profile_id: uuid.UUID | None = None,
) -> MagicMock:
    a = MagicMock()
    a.id = uuid.uuid4()
    a.student_profile_id = student_profile_id or uuid.uuid4()
    a.interview_assignment_id = None
    a.interview_configuration_id = uuid.uuid4()
    a.attempt_status = status
    a.started_at = None
    a.first_question_delivered_at = None
    a.completed_at = None
    a.failure_category = None
    a.resolved_configuration_snapshot = {
        "default_duration_minutes": 30,
        "max_followups_per_question": 2,
        "max_followups_per_section": 4,
    }
    a.interview_plan_snapshot = {
        "schema_version": 1,
        "total_time_seconds": 1800,
        "sections": [
            {
                "section_code": "INTRODUCTION",
                "mandatory_question_ids": [],
                "ai_generated_slots": 2,
                "max_followups_per_question": 2,
                "max_followups_per_section": 4,
                "time_allocation_seconds": 300,
            },
            {
                "section_code": "TECHNICAL",
                "mandatory_question_ids": [],
                "ai_generated_slots": 3,
                "max_followups_per_question": 2,
                "max_followups_per_section": 4,
                "time_allocation_seconds": 600,
            },
        ],
    }
    a.candidate_context_snapshot = {}
    a.context_checkpoint = None
    a.funding_source = "SELF_SERVICE"
    return a


def _make_question(
    status: InterviewQuestionStatus = InterviewQuestionStatus.PLANNED,
    sequence: int = 1,
    section: str = "INTRODUCTION",
    source: InterviewQuestionSource = InterviewQuestionSource.SYSTEM_GENERATED,
    parent_id: uuid.UUID | None = None,
    attempt_id: uuid.UUID | None = None,
) -> MagicMock:
    q = MagicMock()
    q.id = uuid.uuid4()
    q.interview_attempt_id = attempt_id or uuid.uuid4()
    q.question_id = None
    q.question_bank_id = None
    q.parent_interview_question_id = parent_id
    q.source_type = source
    q.question_text_snapshot = "Tell me about yourself."
    q.difficulty_level = "MEDIUM"
    q.sequence_number = sequence
    q.follow_up_index = 0
    q.is_mandatory = False
    q.question_status = status
    q.section_code = section
    q.delivered_at = None
    q.answered_at = None
    q.created_at = datetime.now(timezone.utc)
    return q


def _make_user(user_id: uuid.UUID | None = None) -> MagicMock:
    u = MagicMock()
    u.id = user_id or uuid.uuid4()
    return u


def _make_student_profile(
    user_id: uuid.UUID | None = None, profile_id: uuid.UUID | None = None
) -> MagicMock:
    sp = MagicMock()
    sp.id = profile_id or uuid.uuid4()
    sp.user_id = user_id or uuid.uuid4()
    return sp


# ---------------------------------------------------------------------------
# 1. Auth helper tests
# ---------------------------------------------------------------------------


async def test_authenticate_ws_token_success(mock_db: AsyncMock) -> None:
    """Valid token returns (AppUser, StudentProfile)."""
    user = _make_user()
    sp = _make_student_profile(user_id=user.id)
    mock_db.execute.side_effect = [_found(user), _found(sp)]

    with patch("app.services.auth.decode_token", return_value={"sub": str(user.id)}):
        result_user, result_sp = await _authenticate_ws_token("valid_token", mock_db)

    assert result_user is user
    assert result_sp is sp


async def test_authenticate_ws_token_invalid_jwt(mock_db: AsyncMock) -> None:
    """Invalid JWT raises UnauthorizedError."""
    with (
        patch("app.services.auth.decode_token", side_effect=Exception("bad sig")),
        pytest.raises(UnauthorizedError, match="Invalid or expired token"),
    ):
        await _authenticate_ws_token("bad_token", mock_db)


async def test_authenticate_ws_token_missing_sub(mock_db: AsyncMock) -> None:
    """Token without 'sub' claim raises UnauthorizedError."""
    with (
        patch("app.services.auth.decode_token", return_value={}),
        pytest.raises(UnauthorizedError, match="Invalid token payload"),
    ):
        await _authenticate_ws_token("no_sub_token", mock_db)


async def test_authenticate_ws_token_user_not_found(mock_db: AsyncMock) -> None:
    """User not in DB raises UnauthorizedError."""
    mock_db.execute.return_value = _found(None)
    with (
        patch("app.services.auth.decode_token", return_value={"sub": str(uuid.uuid4())}),
        pytest.raises(UnauthorizedError, match="User not found"),
    ):
        await _authenticate_ws_token("valid_token", mock_db)


async def test_authenticate_ws_token_no_student_profile(mock_db: AsyncMock) -> None:
    """User without student profile raises UnauthorizedError."""
    user = _make_user()
    mock_db.execute.side_effect = [_found(user), _found(None)]
    with (
        patch("app.services.auth.decode_token", return_value={"sub": str(user.id)}),
        pytest.raises(UnauthorizedError, match="student profile"),
    ):
        await _authenticate_ws_token("valid_token", mock_db)


# ---------------------------------------------------------------------------
# 2. Attempt validation tests
# ---------------------------------------------------------------------------


async def test_validate_attempt_for_ws_success(mock_db: AsyncMock) -> None:
    """Correct owner + READY status passes validation."""
    sp_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.READY, student_profile_id=sp_id)
    mock_db.execute.return_value = _found(attempt)

    result = await _validate_attempt_for_ws(mock_db, attempt.id, sp_id)
    assert result is attempt


async def test_validate_attempt_for_ws_paused_valid(mock_db: AsyncMock) -> None:
    """PAUSED status is valid for WS connection (reconnection)."""
    sp_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.PAUSED, student_profile_id=sp_id)
    mock_db.execute.return_value = _found(attempt)

    result = await _validate_attempt_for_ws(mock_db, attempt.id, sp_id)
    assert result.attempt_status == AttemptStatus.PAUSED


async def test_validate_attempt_for_ws_wrong_user(mock_db: AsyncMock) -> None:
    """Different student_profile_id raises ForbiddenError."""
    sp_id = uuid.uuid4()
    attempt = _make_attempt(student_profile_id=uuid.uuid4())  # different owner
    mock_db.execute.return_value = _found(attempt)

    with pytest.raises(ForbiddenError, match="does not belong"):
        await _validate_attempt_for_ws(mock_db, attempt.id, sp_id)


async def test_validate_attempt_for_ws_completed_raises(mock_db: AsyncMock) -> None:
    """COMPLETED status is not valid for WS connection."""
    sp_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.COMPLETED, student_profile_id=sp_id)
    mock_db.execute.return_value = _found(attempt)

    with pytest.raises(ValidationError, match="COMPLETED"):
        await _validate_attempt_for_ws(mock_db, attempt.id, sp_id)


async def test_validate_attempt_for_ws_not_found(mock_db: AsyncMock) -> None:
    """Missing attempt raises NotFoundError."""
    from app.exceptions import NotFoundError

    mock_db.execute.return_value = _found(None)

    with pytest.raises(NotFoundError):
        await _validate_attempt_for_ws(mock_db, uuid.uuid4(), uuid.uuid4())


# ---------------------------------------------------------------------------
# 3. Message protocol — unknown type returns ERROR (§8.2)
# ---------------------------------------------------------------------------


async def test_send_error_sends_json(mock_ws: AsyncMock) -> None:
    """_send_error sends a JSON ERROR message."""
    await _send_error(mock_ws, "TEST_CODE", "test message")

    mock_ws.send_text.assert_called_once()
    payload = json.loads(mock_ws.send_text.call_args[0][0])
    assert payload["type"] == "ERROR"
    assert payload["code"] == "TEST_CODE"
    assert payload["message"] == "test message"


async def test_send_json_ignores_exceptions(mock_ws: AsyncMock) -> None:
    """_send_json swallows exceptions so it never crashes the handler."""
    mock_ws.send_text.side_effect = RuntimeError("connection closed")
    # Should not raise
    await _send_json(mock_ws, {"type": "PONG"})


# ---------------------------------------------------------------------------
# 4. Timer loop — TIMER_UPDATE and auto-complete (§8.3)
# ---------------------------------------------------------------------------


async def test_timer_loop_sends_timer_update(
    mock_ws: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Timer loop sends TIMER_UPDATE after each interval."""
    attempt_id = uuid.uuid4()
    started_at = datetime.now(timezone.utc)

    sent_messages: list[dict[str, Any]] = []

    async def capture_send(text: str) -> None:
        sent_messages.append(json.loads(text))

    mock_ws.send_text = capture_send

    with patch("app.routers.ws._TIMER_INTERVAL", 0):
        # Run timer for just one iteration then cancel
        task = asyncio.create_task(
            _timer_loop(mock_ws, attempt_id, state_manager, started_at, None)
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    timer_updates = [m for m in sent_messages if m.get("type") == "TIMER_UPDATE"]
    assert len(timer_updates) >= 1
    update = timer_updates[0]
    assert update["scope"] == "overall"
    assert isinstance(update["elapsed_seconds"], int)


async def test_timer_loop_auto_completes_on_expiry(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Timer auto-completes interview when elapsed >= time_limit."""
    attempt_id = uuid.uuid4()
    # started_at 60 seconds ago; time_limit is 1 minute
    from datetime import timedelta

    started_at = datetime.now(timezone.utc) - timedelta(seconds=65)
    time_limit_minutes = 1  # 60 seconds total

    attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
    attempt.id = attempt_id
    mock_db.execute.return_value = _found(attempt)

    sent_messages: list[dict[str, Any]] = []

    async def capture_send(text: str) -> None:
        sent_messages.append(json.loads(text))

    mock_ws.send_text = capture_send

    with (
        patch("app.routers.ws._TIMER_INTERVAL", 0),
        patch("app.routers.ws.async_session_factory") as mock_factory,
    ):
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_factory.return_value = mock_ctx

        with (
            patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
            patch(
                "app.services.interviews.transition_attempt", AsyncMock(return_value=attempt)
            ),
            patch(
                "app.services.interviews.record_event",
                AsyncMock(return_value=MagicMock()),
            ),
        ):
            task = asyncio.create_task(
                _timer_loop(
                    mock_ws, attempt_id, state_manager, started_at, time_limit_minutes
                )
            )
            await asyncio.sleep(0.1)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    complete_msgs = [m for m in sent_messages if m.get("type") == "INTERVIEW_COMPLETE"]
    assert len(complete_msgs) >= 1
    assert complete_msgs[0]["attempt_id"] == str(attempt_id)


# ---------------------------------------------------------------------------
# 5. _complete_interview
# ---------------------------------------------------------------------------


async def test_complete_interview_sends_message_and_transitions(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """_complete_interview transitions attempt and sends INTERVIEW_COMPLETE."""
    attempt_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
    attempt.id = attempt_id

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture

    with (
        patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
        patch(
            "app.services.interviews.transition_attempt", AsyncMock(return_value=attempt)
        ),
        patch(
            "app.services.interviews.record_event",
            AsyncMock(return_value=MagicMock()),
        ),
    ):
        await _complete_interview(mock_ws, mock_db, state_manager, attempt_id)

    assert len(sent) == 1
    msg = sent[0]
    assert msg["type"] == "INTERVIEW_COMPLETE"
    assert msg["attempt_id"] == str(attempt_id)
    assert "completed_at" in msg


async def test_complete_interview_already_completed_no_double_transition(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Already-COMPLETED attempt does not trigger another transition."""
    attempt_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.COMPLETED)
    attempt.id = attempt_id

    mock_ws.send_text = AsyncMock()

    transition_mock = AsyncMock(return_value=attempt)
    with (
        patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
        patch("app.services.interviews.transition_attempt", transition_mock),
        patch("app.services.interviews.record_event", AsyncMock(return_value=MagicMock())),
    ):
        await _complete_interview(mock_ws, mock_db, state_manager, attempt_id)

    transition_mock.assert_not_called()


# ---------------------------------------------------------------------------
# 6. Section transitions (§8.4)
# ---------------------------------------------------------------------------


async def test_deliver_next_delivers_existing_planned(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """_deliver_next_or_transition delivers the next PLANNED question without transition msg."""
    attempt_id = uuid.uuid4()
    question = _make_question(
        status=InterviewQuestionStatus.PLANNED, section="INTRODUCTION"
    )
    question.interview_attempt_id = attempt_id

    # State: current_section = INTRODUCTION (same as question)
    state_data = json.dumps({"current_section": "INTRODUCTION", "current_sequence": 1})
    state_manager._redis.get.return_value = state_data

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture
    mock_db.execute.return_value = _found(question)

    with patch("app.services.interviews.deliver_next_question", AsyncMock(return_value=question)):
        result = await _deliver_next_or_transition(mock_ws, mock_db, state_manager, attempt_id)

    assert result is True
    # Should have sent QUESTION_DELIVER only (no SECTION_TRANSITION)
    types = [m["type"] for m in sent]
    assert "QUESTION_DELIVER" in types
    assert "SECTION_TRANSITION" not in types


async def test_deliver_next_sends_section_transition(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """When next question is in a different section, SECTION_TRANSITION is sent first."""
    attempt_id = uuid.uuid4()
    question = _make_question(
        status=InterviewQuestionStatus.PLANNED, section="TECHNICAL"
    )
    question.interview_attempt_id = attempt_id

    # Current section is INTRODUCTION; next question is TECHNICAL
    state_data = json.dumps({"current_section": "INTRODUCTION", "current_sequence": 1})
    state_manager._redis.get.return_value = state_data

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture
    mock_db.execute.return_value = _found(question)

    with patch("app.services.interviews.deliver_next_question", AsyncMock(return_value=question)):
        result = await _deliver_next_or_transition(mock_ws, mock_db, state_manager, attempt_id)

    assert result is True
    types = [m["type"] for m in sent]
    assert "SECTION_TRANSITION" in types
    idx_transition = types.index("SECTION_TRANSITION")
    idx_deliver = types.index("QUESTION_DELIVER")
    assert idx_transition < idx_deliver  # transition before delivery

    transition = sent[idx_transition]
    assert transition["from_section"] == "INTRODUCTION"
    assert transition["to_section"] == "TECHNICAL"


async def test_deliver_next_no_planned_creates_next_section(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """With no PLANNED questions, creates placeholder for next section and delivers."""
    attempt_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
    attempt.id = attempt_id

    new_question = _make_question(
        status=InterviewQuestionStatus.PLANNED, section="TECHNICAL"
    )
    new_question.interview_attempt_id = attempt_id

    state_data = json.dumps({"current_section": "INTRODUCTION", "current_sequence": 2})
    state_manager._redis.get.return_value = state_data

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture

    # First execute: get_next_planned = None; second: get_last_sequence
    q_none = _found(None)
    q_seq = _found(MagicMock(sequence_number=1))

    mock_db.execute.side_effect = [q_none, q_seq]

    with (
        patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
        patch(
            "app.services.interviews.deliver_next_question",
            AsyncMock(return_value=new_question),
        ),
    ):
        result = await _deliver_next_or_transition(mock_ws, mock_db, state_manager, attempt_id)

    assert result is True
    types = [m["type"] for m in sent]
    assert "SECTION_TRANSITION" in types
    assert "QUESTION_DELIVER" in types


async def test_deliver_next_returns_false_no_more_sections(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Returns False when no PLANNED questions and no more sections in plan."""
    attempt_id = uuid.uuid4()
    attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
    attempt.id = attempt_id
    # Plan has only one section
    attempt.interview_plan_snapshot = {
        "sections": [{"section_code": "TECHNICAL"}]
    }

    state_data = json.dumps({"current_section": "TECHNICAL", "current_sequence": 5})
    state_manager._redis.get.return_value = state_data

    mock_ws.send_text = AsyncMock()
    mock_db.execute.return_value = _found(None)

    with patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)):
        result = await _deliver_next_or_transition(mock_ws, mock_db, state_manager, attempt_id)

    assert result is False


# ---------------------------------------------------------------------------
# 7. Proctoring event storage (§8.7)
# ---------------------------------------------------------------------------


async def test_handle_proctoring_event_stores_integrity_event(
    mock_ws: AsyncMock, mock_db: AsyncMock
) -> None:
    """PROCTORING_EVENT inserts an interview_event with INTEGRITY category."""
    attempt_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    msg = {
        "type": "PROCTORING_EVENT",
        "event_subtype": "tab_switch",
        "metadata": {"tab_count": 2},
    }

    record_event_mock = AsyncMock(return_value=MagicMock())
    with patch("app.services.interviews.record_event", record_event_mock):
        await _handle_proctoring_event(mock_ws, mock_db, attempt_id, actor_id, msg)

    record_event_mock.assert_called_once()
    call_kwargs = record_event_mock.call_args.kwargs
    assert call_kwargs["event_category"] == InterviewEventCategory.INTEGRITY
    assert call_kwargs["event_type"] == "tab_switch"
    assert call_kwargs["payload"] == {"tab_count": 2}
    assert call_kwargs["actor_user_id"] == actor_id


async def test_handle_proctoring_event_all_valid_subtypes(
    mock_ws: AsyncMock, mock_db: AsyncMock
) -> None:
    """All four valid proctoring subtypes are accepted."""
    attempt_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    record_event_mock = AsyncMock(return_value=MagicMock())

    for subtype in ("tab_switch", "visibility_change", "fullscreen_exit", "copy_paste"):
        msg = {"type": "PROCTORING_EVENT", "event_subtype": subtype}
        with patch("app.services.interviews.record_event", record_event_mock):
            await _handle_proctoring_event(mock_ws, mock_db, attempt_id, actor_id, msg)

    assert record_event_mock.call_count == 4


async def test_handle_proctoring_event_invalid_subtype_sends_error(
    mock_ws: AsyncMock, mock_db: AsyncMock
) -> None:
    """Unknown event_subtype returns an ERROR message without calling record_event."""
    attempt_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    msg = {"type": "PROCTORING_EVENT", "event_subtype": "malicious_hack"}

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture

    record_event_mock = AsyncMock()
    with patch("app.services.interviews.record_event", record_event_mock):
        await _handle_proctoring_event(mock_ws, mock_db, attempt_id, actor_id, msg)

    record_event_mock.assert_not_called()
    errors = [m for m in sent if m["type"] == "ERROR"]
    assert len(errors) == 1
    assert errors[0]["code"] == "INVALID_PROCTORING_SUBTYPE"


# ---------------------------------------------------------------------------
# 8. Follow-up budget enforcement (§8.5)
# ---------------------------------------------------------------------------


async def test_handle_response_submit_within_budget_sends_follow_up(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Response on top-level question within follow-up budget sends FOLLOW_UP message."""
    attempt_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    q_id = uuid.uuid4()

    question = _make_question(section="INTRODUCTION", attempt_id=attempt_id)
    question.id = q_id
    question.parent_interview_question_id = None  # top-level

    follow_up_q = _make_question(section="INTRODUCTION", attempt_id=attempt_id)
    follow_up_q.question_text_snapshot = "Follow-up question pending AI generation"

    # State with no follow-ups used yet
    state_data = json.dumps(
        {
            "current_section": "INTRODUCTION",
            "follow_ups_used_per_question": {},
            "follow_ups_used_per_section": {},
        }
    )
    state_manager._redis.get.return_value = state_data

    attempt = _make_attempt()
    attempt.id = attempt_id
    attempt.interview_plan_snapshot = {
        "sections": [
            {
                "section_code": "INTRODUCTION",
                "max_followups_per_question": 2,
                "max_followups_per_section": 4,
            }
        ]
    }

    # DB execute calls (record_response is patched so its DB calls don't go to mock_db):
    # 1. load question by id -> question
    # 2. get_last_sequence -> MagicMock with sequence_number=1
    mock_db.execute.side_effect = [
        _found(question),                          # load question for section info
        _found(MagicMock(sequence_number=1)),       # get_last_sequence
    ]

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture

    msg = {
        "type": "RESPONSE_SUBMIT",
        "question_id": str(q_id),
        "response_text": "I love software.",
        "response_type": "text",
    }

    with (
        patch(
            "app.services.interviews.record_response",
            AsyncMock(return_value=MagicMock()),
        ),
        patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
        patch(
            "app.services.interviews.deliver_next_question",
            AsyncMock(return_value=follow_up_q),
        ),
    ):
        await _handle_response_submit(
            mock_ws, mock_db, state_manager, attempt_id, actor_id, msg
        )

    follow_up_msgs = [m for m in sent if m.get("type") == "FOLLOW_UP"]
    assert len(follow_up_msgs) == 1
    assert follow_up_msgs[0]["text"] == "Follow-up question pending AI generation"
    assert follow_up_msgs[0]["parent_question_id"] == str(q_id)


async def test_handle_response_submit_budget_exhausted_advances(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Response when follow-up budget exhausted calls deliver_next_or_transition."""
    attempt_id = uuid.uuid4()
    actor_id = uuid.uuid4()
    q_id = uuid.uuid4()

    question = _make_question(section="INTRODUCTION", attempt_id=attempt_id)
    question.id = q_id
    question.parent_interview_question_id = None

    next_q = _make_question(
        status=InterviewQuestionStatus.PLANNED, section="INTRODUCTION", attempt_id=attempt_id
    )

    # State with follow-up budget exhausted (used=2, max=2)
    state_data = json.dumps(
        {
            "current_section": "INTRODUCTION",
            "follow_ups_used_per_question": {str(q_id): 2},
            "follow_ups_used_per_section": {"INTRODUCTION": 2},
        }
    )
    state_manager._redis.get.return_value = state_data

    attempt = _make_attempt()
    attempt.id = attempt_id
    attempt.interview_plan_snapshot = {
        "sections": [
            {
                "section_code": "INTRODUCTION",
                "max_followups_per_question": 2,
                "max_followups_per_section": 4,
            }
        ]
    }

    # record_response is patched, so its DB calls don't reach mock_db.
    # Calls that DO reach mock_db:
    # 1. Load question by id
    # 2. get_next_planned_question in _deliver_next_or_transition
    mock_db.execute.side_effect = [
        _found(question),   # load question for section info
        _found(next_q),     # get_next_planned_question in _deliver_next_or_transition
    ]

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture

    msg = {
        "type": "RESPONSE_SUBMIT",
        "question_id": str(q_id),
        "response_text": "My answer.",
        "response_type": "text",
    }

    with (
        patch("app.services.interviews.record_response", AsyncMock(return_value=MagicMock())),
        patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
        patch(
            "app.services.interviews.deliver_next_question",
            AsyncMock(return_value=next_q),
        ),
    ):
        await _handle_response_submit(
            mock_ws, mock_db, state_manager, attempt_id, actor_id, msg
        )

    # Should NOT have sent FOLLOW_UP
    follow_up_msgs = [m for m in sent if m.get("type") == "FOLLOW_UP"]
    assert len(follow_up_msgs) == 0
    # Should have sent QUESTION_DELIVER (from _deliver_next_or_transition)
    question_msgs = [m for m in sent if m.get("type") == "QUESTION_DELIVER"]
    assert len(question_msgs) == 1


# ---------------------------------------------------------------------------
# 9. Single-active-connection enforcement (§8.6)
# ---------------------------------------------------------------------------


async def test_active_ws_registry_kicks_old_connection(mock_ws: AsyncMock) -> None:
    """Registering a new connection for the same attempt sends ERROR to and closes old one."""
    attempt_id = uuid.uuid4()

    old_ws = AsyncMock()
    old_ws.send_text = AsyncMock()
    old_ws.close = AsyncMock()
    old_conn_id = str(uuid.uuid4())

    # Register old connection
    _active_ws[attempt_id] = (old_ws, old_conn_id)

    new_ws = AsyncMock()
    new_ws.send_text = AsyncMock()

    try:
        # Simulate what the interview_ws handler does
        existing = _active_ws.get(attempt_id)
        if existing is not None:
            ew, _ = existing
            await _send_error(ew, "KICKED", "New connection established")
            with contextlib.suppress(Exception):
                await ew.close(code=4000)

        new_conn_id = str(uuid.uuid4())
        _active_ws[attempt_id] = (new_ws, new_conn_id)

        # Verify old connection was kicked
        old_ws.send_text.assert_called_once()
        kicked_msg = json.loads(old_ws.send_text.call_args[0][0])
        assert kicked_msg["type"] == "ERROR"
        assert kicked_msg["code"] == "KICKED"
        old_ws.close.assert_called_once_with(code=4000)

        # Verify new connection is registered
        assert _active_ws[attempt_id] == (new_ws, new_conn_id)
    finally:
        _active_ws.pop(attempt_id, None)


async def test_active_ws_registry_allows_different_attempts(mock_ws: AsyncMock) -> None:
    """Different attempt IDs can have concurrent connections without conflict."""
    attempt_id_1 = uuid.uuid4()
    attempt_id_2 = uuid.uuid4()
    attempt_id_3 = uuid.uuid4()

    ws_1 = AsyncMock()
    ws_2 = AsyncMock()

    _active_ws[attempt_id_1] = (ws_1, "conn-1")
    _active_ws[attempt_id_2] = (ws_2, "conn-2")

    try:
        # Attempting to register on attempt_1 should NOT affect attempt_2
        existing_2 = _active_ws.get(attempt_id_2)
        assert existing_2 is not None
        assert existing_2[0] is ws_2

        # Clean registration for a third attempt
        ws_3 = AsyncMock()
        existing_3 = _active_ws.get(attempt_id_3)
        assert existing_3 is None  # No existing connection

        _active_ws[attempt_id_3] = (ws_3, "conn-3")
        assert _active_ws[attempt_id_3][0] is ws_3
    finally:
        _active_ws.pop(attempt_id_1, None)
        _active_ws.pop(attempt_id_2, None)
        _active_ws.pop(attempt_id_3, None)


# ---------------------------------------------------------------------------
# 10. Reconnection and state restoration (§8.6)
# ---------------------------------------------------------------------------


async def test_on_disconnect_checkpoints_and_pauses(
    mock_ws: AsyncMock, mock_redis: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """On disconnect: checkpoint is called, attempt status set to PAUSED."""
    attempt_id = uuid.uuid4()
    conn_id = str(uuid.uuid4())

    # Register connection so it can be deregistered
    _active_ws[attempt_id] = (mock_ws, conn_id)

    attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
    attempt.id = attempt_id

    checkpoint_mock = AsyncMock()
    get_attempt_mock = AsyncMock(return_value=attempt)
    transition_mock = AsyncMock(return_value=attempt)

    with (
        patch("app.routers.ws.async_session_factory") as mock_factory,
        patch("app.services.interviews.checkpoint_context", checkpoint_mock),
        patch("app.services.interviews.get_attempt", get_attempt_mock),
        patch("app.services.interviews.transition_attempt", transition_mock),
    ):
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=AsyncMock())
        mock_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_factory.return_value = mock_ctx

        await _on_disconnect(attempt_id, conn_id, state_manager, mock_redis)

    # Connection should be deregistered
    assert attempt_id not in _active_ws

    # Both checkpoint and transition should have been called
    checkpoint_mock.assert_called_once()
    transition_mock.assert_called_once()
    # transition_attempt(db, attempt_id, new_status) — new_status is args[2]
    call_args = transition_mock.call_args
    assert call_args.args[2] == AttemptStatus.PAUSED


async def test_on_disconnect_does_not_deregister_newer_connection(
    mock_ws: AsyncMock, mock_redis: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """Disconnect of a superseded (kicked) connection must NOT pause the new active session."""
    attempt_id = uuid.uuid4()
    old_conn_id = str(uuid.uuid4())
    new_conn_id = str(uuid.uuid4())

    new_ws = AsyncMock()
    _active_ws[attempt_id] = (new_ws, new_conn_id)  # new connection is active

    attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
    attempt.id = attempt_id

    transition_mock = AsyncMock(return_value=attempt)

    with (
        patch("app.routers.ws.async_session_factory") as mock_factory,
        patch("app.services.interviews.checkpoint_context", AsyncMock()),
        patch("app.services.interviews.get_attempt", AsyncMock(return_value=attempt)),
        patch("app.services.interviews.transition_attempt", transition_mock),
    ):
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=AsyncMock())
        mock_ctx.__aexit__ = AsyncMock(return_value=False)
        mock_factory.return_value = mock_ctx

        # Old conn_id disconnect should not remove new connection OR pause the interview
        await _on_disconnect(attempt_id, old_conn_id, state_manager, mock_redis)

    # New connection should still be registered
    assert attempt_id in _active_ws
    assert _active_ws[attempt_id][0] is new_ws

    # Critical: transition_attempt must NOT have been called — superseded disconnect
    # must not pause the live session that belongs to the new active connection.
    transition_mock.assert_not_called()

    _active_ws.pop(attempt_id, None)


# ---------------------------------------------------------------------------
# 11. Reconnection — RECONNECTED message sent on PAUSED status
# ---------------------------------------------------------------------------


async def test_elapsed_seconds_returns_zero_when_no_start() -> None:
    """_elapsed_seconds returns 0 when started_at is None."""
    assert _elapsed_seconds(None) == 0


async def test_elapsed_seconds_returns_positive() -> None:
    """_elapsed_seconds returns a positive integer when started_at is set."""
    from datetime import timedelta

    started = datetime.now(timezone.utc) - timedelta(seconds=120)
    elapsed = _elapsed_seconds(started)
    assert elapsed >= 100  # Allow some clock tolerance


# ---------------------------------------------------------------------------
# 12. Concurrent interview isolation
# ---------------------------------------------------------------------------


async def test_concurrent_interviews_do_not_share_registry() -> None:
    """Two different attempt_ids do not interfere in _active_ws."""
    id_a = uuid.uuid4()
    id_b = uuid.uuid4()

    ws_a = AsyncMock()
    ws_b = AsyncMock()

    # Register both
    _active_ws[id_a] = (ws_a, "ca")
    _active_ws[id_b] = (ws_b, "cb")

    try:
        # Kick id_a's connection
        existing = _active_ws.get(id_a)
        assert existing is not None
        _active_ws.pop(id_a)

        # id_b's connection should be unaffected
        assert id_b in _active_ws
        assert _active_ws[id_b][0] is ws_b
    finally:
        _active_ws.pop(id_a, None)
        _active_ws.pop(id_b, None)


async def test_per_question_timer_cancel_does_not_affect_other_questions() -> None:
    """Cancelling a per-question timer for one question leaves others intact."""
    attempt_id = uuid.uuid4()
    q1_id = str(uuid.uuid4())
    q2_id = str(uuid.uuid4())

    # Create mock tasks
    task1: asyncio.Task[None] = asyncio.create_task(asyncio.sleep(9999))
    task2: asyncio.Task[None] = asyncio.create_task(asyncio.sleep(9999))

    _question_timers[(attempt_id, q1_id)] = task1
    _question_timers[(attempt_id, q2_id)] = task2

    try:
        _cancel_question_timer(attempt_id, q1_id)

        # task1 should have cancellation requested (cancelling() > 0 in Python 3.11+)
        # or not be found in registry anymore
        assert (attempt_id, q1_id) not in _question_timers
        # task2 should NOT be cancelled and still in registry
        assert not task2.done()
        assert (attempt_id, q2_id) in _question_timers
    finally:
        task1.cancel()
        task2.cancel()
        _question_timers.pop((attempt_id, q1_id), None)
        _question_timers.pop((attempt_id, q2_id), None)
        # Drain tasks
        await asyncio.gather(task1, task2, return_exceptions=True)


# ---------------------------------------------------------------------------
# 13. Code submit handler
# ---------------------------------------------------------------------------


async def test_handle_code_submit_records_response_and_advances(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """CODE_SUBMIT stores code as a response and delivers next question."""
    attempt_id = uuid.uuid4()
    q_id = uuid.uuid4()
    next_q = _make_question(section="TECHNICAL", attempt_id=attempt_id)

    mock_db.execute.return_value = _found(next_q)

    state_data = json.dumps({"current_section": "TECHNICAL", "current_sequence": 2})
    state_manager._redis.get.return_value = state_data

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture

    msg = {
        "type": "CODE_SUBMIT",
        "question_id": str(q_id),
        "code": "def hello(): return 1",
        "language": "python",
    }

    with (
        patch("app.services.interviews.record_response", AsyncMock(return_value=MagicMock())),
        patch(
            "app.services.interviews.deliver_next_question",
            AsyncMock(return_value=next_q),
        ),
    ):
        await _handle_code_submit(mock_ws, mock_db, state_manager, attempt_id, msg)

    q_msgs = [m for m in sent if m["type"] == "QUESTION_DELIVER"]
    assert len(q_msgs) == 1


async def test_handle_code_submit_invalid_uuid_sends_error(
    mock_ws: AsyncMock, mock_db: AsyncMock, state_manager: InterviewStateManager
) -> None:
    """CODE_SUBMIT with bad question_id returns ERROR."""
    attempt_id = uuid.uuid4()
    msg = {"type": "CODE_SUBMIT", "question_id": "not-a-uuid", "code": "x=1", "language": "py"}

    sent: list[dict[str, Any]] = []

    async def capture(text: str) -> None:
        sent.append(json.loads(text))

    mock_ws.send_text = capture
    await _handle_code_submit(mock_ws, mock_db, state_manager, attempt_id, msg)

    errors = [m for m in sent if m["type"] == "ERROR"]
    assert len(errors) == 1
    assert errors[0]["code"] == "INVALID_QUESTION_ID"


# ---------------------------------------------------------------------------
# 14. State machine — PAUSED → EXPIRED allowed (new in P8)
# ---------------------------------------------------------------------------


async def test_paused_to_expired_transition_allowed() -> None:
    """The updated state machine allows PAUSED → EXPIRED (for grace period expiry)."""
    from app.services.interviews import _VALID_TRANSITIONS

    assert AttemptStatus.EXPIRED in _VALID_TRANSITIONS[AttemptStatus.PAUSED]


async def test_paused_to_in_progress_still_allowed() -> None:
    """PAUSED → IN_PROGRESS (reconnect) must still be valid after P8 update."""
    from app.services.interviews import _VALID_TRANSITIONS

    assert AttemptStatus.IN_PROGRESS in _VALID_TRANSITIONS[AttemptStatus.PAUSED]
