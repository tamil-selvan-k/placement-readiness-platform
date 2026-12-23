"""Pydantic message schemas for WebSocket protocol (Phase 8).

Server → Client:
  QUESTION_DELIVER, SECTION_TRANSITION, FOLLOW_UP, INTERVIEW_COMPLETE,
  TIMER_UPDATE, ERROR, RECONNECTED, PONG

Client → Server:
  QUESTION_DELIVERED_ACK, RESPONSE_SUBMIT, CODE_SUBMIT,
  INTERVIEW_COMPLETE_REQUEST, PROCTORING_EVENT, PING, REPEAT_QUESTION
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

# ---------------------------------------------------------------------------
# Server → Client message types
# ---------------------------------------------------------------------------


class WsServerMessage(BaseModel):
    """Base class for server-sent WebSocket messages."""

    model_config = ConfigDict(frozen=True)


class QuestionDeliverMessage(WsServerMessage):
    type: Literal["QUESTION_DELIVER"] = "QUESTION_DELIVER"
    question_id: str
    text: str
    section: str
    question_type: str
    time_limit_seconds: int | None = None


class SectionTransitionMessage(WsServerMessage):
    type: Literal["SECTION_TRANSITION"] = "SECTION_TRANSITION"
    from_section: str
    to_section: str
    message: str


class FollowUpMessage(WsServerMessage):
    type: Literal["FOLLOW_UP"] = "FOLLOW_UP"
    question_id: str
    text: str
    parent_question_id: str


class InterviewCompleteMessage(WsServerMessage):
    type: Literal["INTERVIEW_COMPLETE"] = "INTERVIEW_COMPLETE"
    attempt_id: str
    completed_at: str
    message: str


class TimerUpdateMessage(WsServerMessage):
    type: Literal["TIMER_UPDATE"] = "TIMER_UPDATE"
    elapsed_seconds: int
    remaining_seconds: int
    scope: Literal["overall", "section"]


class ErrorMessage(WsServerMessage):
    type: Literal["ERROR"] = "ERROR"
    code: str
    message: str


class ReconnectedMessage(WsServerMessage):
    type: Literal["RECONNECTED"] = "RECONNECTED"
    attempt_id: str
    resumed_from_question_id: str | None = None
    elapsed_seconds: int


class PongMessage(WsServerMessage):
    type: Literal["PONG"] = "PONG"


# ---------------------------------------------------------------------------
# Client → Server message types
# ---------------------------------------------------------------------------


class WsClientMessage(BaseModel):
    """Base class for client-sent WebSocket messages."""

    model_config = ConfigDict(frozen=True)


class QuestionDeliveredAckMessage(WsClientMessage):
    type: Literal["QUESTION_DELIVERED_ACK"]
    question_id: str


class ResponseSubmitMessage(WsClientMessage):
    type: Literal["RESPONSE_SUBMIT"]
    question_id: str
    response_text: str
    response_type: Literal["text", "voice"]


class CodeSubmitMessage(WsClientMessage):
    type: Literal["CODE_SUBMIT"]
    question_id: str
    code: str
    language: str


class InterviewCompleteRequestMessage(WsClientMessage):
    type: Literal["INTERVIEW_COMPLETE_REQUEST"]


class ProctoringEventMessage(WsClientMessage):
    type: Literal["PROCTORING_EVENT"]
    event_subtype: Literal[
        "tab_switch", "visibility_change", "fullscreen_exit", "copy_paste"
    ]
    metadata: dict[str, Any] | None = None


class RepeatQuestionMessage(WsClientMessage):
    type: Literal["REPEAT_QUESTION"]
    question_id: str


class PingMessage(WsClientMessage):
    type: Literal["PING"]
