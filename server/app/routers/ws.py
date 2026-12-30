"""WebSocket router for live interview communication (Phase 8).

Endpoint: WS /interviews/{attempt_id}/ws?token=<JWT>

Message protocol, timer management, section transitions, reconnection,
single-active-connection enforcement, and proctoring event capture.
"""

import asyncio
import contextlib
import json
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Cookie, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session_factory
from app.dependencies import get_db, get_redis
from app.exceptions import ForbiddenError, NotFoundError, UnauthorizedError, ValidationError
from app.models.enums import (
    AttemptStatus,
    InterviewEventCategory,
    InterviewQuestionSource,
    InterviewQuestionStatus,
    ReportSnapshotStatus,
    ReportStatus,
)
from app.models.identity import AppUser, StudentProfile
from app.models.interview import CandidateResponse, InterviewAttempt, InterviewQuestion
from app.models.report import InterviewReport
from app.services import interviews as svc
from app.services.interview_state import InterviewStateManager
from app.workers.arq_pool import get_arq_pool

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------

# Maps attempt_id → (WebSocket, connection_id)  — single-active-connection registry
_active_ws: dict[uuid.UUID, tuple[WebSocket, str]] = {}

# Maps (attempt_id, question_id_str) → asyncio.Task  — per-question timers (§8.3)
_question_timers: dict[tuple[uuid.UUID, str], "asyncio.Task[None]"] = {}


_WS_LOCK_KEY_PREFIX = "ws:lock:"
_WS_LOCK_TTL = 7200    # 2 hours
_TIMER_INTERVAL = 30   # seconds between TIMER_UPDATE broadcasts
_GRACE_PERIOD = 30     # seconds grace before EXPIRED transition


def _lock_key(attempt_id: uuid.UUID) -> str:
    return f"{_WS_LOCK_KEY_PREFIX}{attempt_id}"


# ---------------------------------------------------------------------------
# Auth helper
# ---------------------------------------------------------------------------


async def _authenticate_ws_token(
    token: str, db: AsyncSession, redis: aioredis.Redis
) -> tuple[AppUser, StudentProfile]:
    """Validate JWT *token*; return (AppUser, StudentProfile) or raise.

    Checks the JTI revocation list and the ``user:token_gen`` timestamp in
    Redis so that logged-out or logout-all-revoked tokens are rejected
    immediately, matching the checks in ``get_current_user``.
    """
    from app.services.auth import decode_token

    try:
        payload = decode_token(token)
    except Exception as exc:
        raise UnauthorizedError("Invalid or expired token") from exc

    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type")

    raw_sub = payload.get("sub")
    if not raw_sub:
        raise UnauthorizedError("Invalid token payload")
    try:
        user_uuid = uuid.UUID(str(raw_sub))
    except (ValueError, AttributeError) as exc:
        raise UnauthorizedError("Invalid token payload: sub is not a valid UUID") from exc
    user_id: str = str(user_uuid)

    # VULN-01 fix: Check JTI revocation list (mirrors get_current_user).
    # Fail closed when Redis is unavailable; revocation state cannot be verified.
    jti = payload.get("jti")
    if jti:
        try:
            revoked = await redis.exists(f"access:revoked:{jti}")
            if revoked:
                raise UnauthorizedError("Token has been revoked")
        except UnauthorizedError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise UnauthorizedError("Session revocation check is unavailable") from exc

    # VULN-01 fix: Check token-generation timestamp (logout-all invalidation).
    iat = payload.get("iat")
    if iat is not None:
        try:
            gen_ts_raw = await redis.get(f"user:token_gen:{user_id}")
        except Exception as exc:  # noqa: BLE001
            raise UnauthorizedError("Session generation check is unavailable") from exc
        if gen_ts_raw is not None:
            try:
                if int(float(str(iat))) < int(str(gen_ts_raw)):
                    raise UnauthorizedError(
                        "Token has been superseded by a newer session"
                    )
            except (ValueError, TypeError) as exc:
                raise UnauthorizedError("Invalid session generation state") from exc

    result = await db.execute(select(AppUser).where(AppUser.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise UnauthorizedError("User not found")

    sp_result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user.id)
    )
    sp = sp_result.scalar_one_or_none()
    if sp is None:
        raise UnauthorizedError("No student profile found for this user")

    return user, sp


# ---------------------------------------------------------------------------
# Attempt validation
# ---------------------------------------------------------------------------


async def _validate_attempt_for_ws(
    db: AsyncSession,
    attempt_id: uuid.UUID,
    student_profile_id: uuid.UUID,
) -> InterviewAttempt:
    """Validate attempt belongs to *student_profile_id* and has a WS-compatible status."""
    result = await db.execute(
        select(InterviewAttempt).where(InterviewAttempt.id == attempt_id)
    )
    attempt = result.scalar_one_or_none()
    if attempt is None:
        raise NotFoundError("InterviewAttempt", str(attempt_id))

    if attempt.student_profile_id != student_profile_id:
        raise ForbiddenError("Attempt does not belong to the current user")

    allowed = {AttemptStatus.READY, AttemptStatus.IN_PROGRESS, AttemptStatus.PAUSED}
    if attempt.attempt_status not in allowed:
        raise ValidationError(
            f"Attempt status '{attempt.attempt_status}' is not valid for a WebSocket "
            "connection. Expected: READY, IN_PROGRESS, or PAUSED."
        )

    return attempt


# ---------------------------------------------------------------------------
# Send helpers
# ---------------------------------------------------------------------------


async def _send_json(ws: WebSocket, payload: dict[str, Any]) -> None:
    """Send *payload* as JSON text; silently swallow errors (client may have disconnected)."""
    with contextlib.suppress(Exception):
        await ws.send_text(json.dumps(payload))


async def _send_error(ws: WebSocket, code: str, message: str) -> None:
    await _send_json(ws, {"type": "ERROR", "code": code, "message": message})


async def _send_question_deliver(
    ws: WebSocket,
    question: InterviewQuestion,
    state_manager: InterviewStateManager | None = None,
    db: AsyncSession | None = None,
) -> None:
    """Serialise and send a QUESTION_DELIVER message; optionally start per-question timer."""
    import random as _random

    from app.services.interviews import _INTRO_QUESTIONS

    # Phase 8: InterviewQuestion has no time_limit_seconds column yet (added in P9).
    time_limit: int | None = None

    # Heal stale "[Pending delivery]" placeholder created by old code path.
    text = question.question_text_snapshot
    if not text or text.strip() == "[Pending delivery]":
        text = _random.choice(_INTRO_QUESTIONS)
        question.question_text_snapshot = text  # update in-place so DB reflects fix too
        # Persist the fix immediately so the corrected text survives reconnects.
        if db is not None:
            await db.flush()

    await _send_json(
        ws,
        {
            "type": "QUESTION_DELIVER",
            "question_id": str(question.id),
            "text": text,
            "section": question.section_code,
            "question_type": str(question.source_type),
            "time_limit_seconds": time_limit,
        },
    )

    # Start per-question timer only when a limit is configured (§8.3)
    if time_limit is not None and state_manager is not None:
        raw_id = question.interview_attempt_id
        attempt_uuid = raw_id if isinstance(raw_id, uuid.UUID) else uuid.UUID(str(raw_id))
        _start_question_timer(ws, attempt_uuid, str(question.id), time_limit, state_manager)


# ---------------------------------------------------------------------------
# Per-question timer management (§8.3)
# ---------------------------------------------------------------------------


def _start_question_timer(
    ws: WebSocket,
    attempt_id: uuid.UUID,
    question_id_str: str,
    time_limit_seconds: int,
    state_manager: InterviewStateManager,
) -> None:
    """Schedule auto-advance if no QUESTION_DELIVERED_ACK arrives within *time_limit_seconds*."""
    key = (attempt_id, question_id_str)

    async def _timeout() -> None:
        await asyncio.sleep(time_limit_seconds)
        async with async_session_factory() as db:
            should_continue = await _deliver_next_or_transition(
                ws, db, state_manager, attempt_id
            )
            if not should_continue:
                await _complete_interview(ws, db, state_manager, attempt_id)
        _question_timers.pop(key, None)

    task: asyncio.Task[None] = asyncio.create_task(_timeout())
    _question_timers[key] = task


def _cancel_question_timer(attempt_id: uuid.UUID, question_id_str: str) -> None:
    key = (attempt_id, question_id_str)
    task = _question_timers.pop(key, None)
    if task is not None:
        task.cancel()


# ---------------------------------------------------------------------------
# Section / question management
# ---------------------------------------------------------------------------


async def _get_next_planned_question(
    db: AsyncSession, attempt_id: uuid.UUID
) -> InterviewQuestion | None:
    result = await db.execute(
        select(InterviewQuestion)
        .where(
            InterviewQuestion.interview_attempt_id == attempt_id,
            InterviewQuestion.question_status == InterviewQuestionStatus.PLANNED,
        )
        .order_by(InterviewQuestion.sequence_number)
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _get_last_sequence(db: AsyncSession, attempt_id: uuid.UUID) -> int:
    result = await db.execute(
        select(InterviewQuestion)
        .where(InterviewQuestion.interview_attempt_id == attempt_id)
        .order_by(InterviewQuestion.sequence_number.desc())
        .limit(1)
    )
    last = result.scalar_one_or_none()
    return last.sequence_number if last else 0


async def _deliver_next_or_transition(
    ws: WebSocket,
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> bool:
    """Deliver the next question, emitting SECTION_TRANSITION if needed.

    Returns *True* if a question was delivered, *False* when no more sections
    remain and the interview should be completed.
    """
    next_q = await _get_next_planned_question(db, attempt_id)
    state = await state_manager.get_state(attempt_id) or {}
    current_section: str = state.get("current_section", "")

    if next_q is not None:
        # Detect section boundary
        if next_q.section_code != current_section and current_section:
            await _send_json(
                ws,
                {
                    "type": "SECTION_TRANSITION",
                    "from_section": current_section,
                    "to_section": next_q.section_code,
                    "message": f"Moving to {next_q.section_code} section",
                },
            )
        delivered = await svc.deliver_next_question(db, state_manager, attempt_id)
        await _send_question_deliver(ws, delivered, state_manager, db)
        return True

    # No planned questions — look for the next section in the plan
    attempt = await svc.get_attempt(db, attempt_id)
    plan = attempt.interview_plan_snapshot or {}
    all_sections = [s["section_code"] for s in plan.get("sections", [])]

    try:
        current_idx = all_sections.index(current_section)
    except ValueError:
        current_idx = len(all_sections) - 1

    next_section_idx = current_idx + 1
    if next_section_idx < len(all_sections):
        next_section = all_sections[next_section_idx]

        await _send_json(
            ws,
            {
                "type": "SECTION_TRANSITION",
                "from_section": current_section,
                "to_section": next_section,
                "message": f"Moving to {next_section} section",
            },
        )

        # Create a placeholder question for the new section
        last_seq = await _get_last_sequence(db, attempt_id)
        placeholder = InterviewQuestion(
            interview_attempt_id=attempt_id,
            source_type=InterviewQuestionSource.SYSTEM_GENERATED,
            question_text_snapshot=f"[{next_section}] Tell me about your experience.",
            difficulty_level="MEDIUM",
            sequence_number=last_seq + 1,
            section_code=next_section,
            question_status=InterviewQuestionStatus.PLANNED,
        )
        db.add(placeholder)
        await db.commit()
        await db.refresh(placeholder)

        delivered = await svc.deliver_next_question(db, state_manager, attempt_id)
        await _send_question_deliver(ws, delivered, state_manager, db)
        return True

    return False  # All sections exhausted → caller should complete the interview


# ---------------------------------------------------------------------------
# Interview completion (§8.4)
# ---------------------------------------------------------------------------


async def _complete_interview(
    ws: WebSocket,
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> None:
    """Transition attempt to COMPLETED and send INTERVIEW_COMPLETE.

    If the attempt is already COMPLETED, re-sends INTERVIEW_COMPLETE (idempotent).
    If the transition is rejected (invalid state machine transition), sends ERROR
    and returns without sending INTERVIEW_COMPLETE — the client is not told the
    interview is done when the backend rejected the state change.
    """
    attempt = await svc.get_attempt(db, attempt_id)
    already_completed = attempt.attempt_status == AttemptStatus.COMPLETED
    transitioned = False

    if not already_completed:
        try:
            await svc.transition_attempt(db, attempt_id, AttemptStatus.COMPLETED)
            transitioned = True
        except Exception as exc:
            logger.exception(
                "Could not transition attempt %s to COMPLETED", attempt_id
            )
            from app.config import get_settings as _get_settings
            _comp_detail = f"Interview completion rejected: {exc}" if _get_settings().ENVIRONMENT in ("development", "test") else "Interview completion rejected"
            await _send_error(
                ws,
                "COMPLETION_FAILED",
                _comp_detail,
            )
            return

    # Bug 2 fix: create report stub BEFORE sending INTERVIEW_COMPLETE so the
    # client never hits a 404 on /reports/{attempt_id}.  Uses the same DB
    # session; transition_attempt already committed, so this is a fresh tx.
    if transitioned:
        try:
            existing_report = (
                await db.execute(
                    select(InterviewReport).where(
                        InterviewReport.interview_attempt_id == str(attempt_id)
                    )
                )
            ).scalar_one_or_none()
            if existing_report is None:
                db.add(
                    InterviewReport(
                        id=str(uuid.uuid4()),
                        interview_attempt_id=str(attempt_id),
                        report_status=ReportStatus.PENDING,
                        snapshot_status=ReportSnapshotStatus.DRAFT,
                        version_number=1,
                    )
                )
                await db.commit()
        except Exception as _stub_exc:  # noqa: BLE001
            # Fail-open: INTERVIEW_COMPLETE must still be delivered.
            # The recovery worker will create the stub within 15 minutes.
            logger.error(
                "ws: failed to create report stub for attempt %s: %s — "
                "recovery worker will retry within 15 minutes",
                attempt_id, _stub_exc,
            )

    now = datetime.now(UTC)
    await _send_json(
        ws,
        {
            "type": "INTERVIEW_COMPLETE",
            "attempt_id": str(attempt_id),
            "completed_at": now.isoformat(),
            "message": "Interview completed successfully",
        },
    )

    with contextlib.suppress(Exception):
        await svc.record_event(
            db,
            attempt_id=attempt_id,
            event_category=InterviewEventCategory.WORKFLOW,
            event_type="INTERVIEW_COMPLETE",
            payload={"completed_at": now.isoformat()},
            idempotency_key=f"ic-{attempt_id}",
        )

    # Enqueue the pipeline job via ARQ. ARQ persists the job in Redis so it
    # survives a server restart; the recovery worker (report_pipeline_worker.py)
    # re-enqueues if Redis drops it before the ARQ worker picks it up.
    if transitioned:
        try:
            pool = await get_arq_pool()
            # job_id = attempt_id deduplicates: re-enqueuing the same attempt
            # is a no-op if the job is already queued or running.
            await pool.enqueue_job(
                "run_post_interview_pipeline",
                str(attempt_id),
                _job_id=f"pipeline:{attempt_id}",
            )
            logger.info("Pipeline job enqueued for attempt %s", attempt_id)
        except Exception as exc:
            logger.error(
                "Failed to enqueue pipeline job for attempt %s: %s — "
                "recovery worker will retry within 15 minutes",
                attempt_id, exc,
            )


# ---------------------------------------------------------------------------
# Timer loop (§8.3)
# ---------------------------------------------------------------------------


def _elapsed_seconds(started_at: datetime | None) -> int:
    if started_at is None:
        return 0
    return int((datetime.now(UTC) - started_at).total_seconds())


async def _timer_loop(
    ws: WebSocket,
    attempt_id: uuid.UUID,
    state_manager: InterviewStateManager,
    started_at: datetime | None,
    time_limit_minutes: int | None,
) -> None:
    """Background task: broadcast TIMER_UPDATE every 30 s and auto-complete on expiry."""
    total_seconds = (time_limit_minutes or 0) * 60

    try:
        while True:
            await asyncio.sleep(_TIMER_INTERVAL)

            elapsed = _elapsed_seconds(started_at)
            remaining = max(0, total_seconds - elapsed) if time_limit_minutes else 0

            await _send_json(
                ws,
                {
                    "type": "TIMER_UPDATE",
                    "elapsed_seconds": elapsed,
                    "remaining_seconds": remaining,
                    "scope": "overall",
                },
            )

            # Auto-complete when overall limit reached
            if time_limit_minutes is not None and elapsed >= total_seconds:
                async with async_session_factory() as db:
                    await _complete_interview(ws, db, state_manager, attempt_id)
                return

    except asyncio.CancelledError:
        pass
    except Exception as exc:
        logger.warning("Timer loop error for attempt %s: %s", attempt_id, exc)


# ---------------------------------------------------------------------------
# Message handlers
# ---------------------------------------------------------------------------


async def _resend_active_question(
    ws: WebSocket,
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
) -> None:
    """Recover the current prompt when a client retries an already-recorded submission."""
    result = await db.execute(
        select(InterviewQuestion)
        .where(
            InterviewQuestion.interview_attempt_id == attempt_id,
            InterviewQuestion.question_status == InterviewQuestionStatus.DELIVERED,
        )
        .order_by(InterviewQuestion.sequence_number.desc())
        .limit(1)
    )
    active_question = result.scalar_one_or_none()
    if active_question is not None:
        await _send_question_deliver(ws, active_question, state_manager, db)
        return

    attempt = await svc.get_attempt(db, attempt_id)
    if attempt.attempt_status == AttemptStatus.COMPLETED:
        await _send_json(
            ws,
            {
                "type": "INTERVIEW_COMPLETE",
                "attempt_id": str(attempt_id),
                "completed_at": attempt.completed_at.isoformat() if attempt.completed_at else None,
                "message": "Interview completed successfully",
            },
        )
        return

    await _send_error(
        ws,
        "RESPONSE_ALREADY_RECORDED",
        "This response was already recorded; reconnect to resume the interview.",
    )


async def _handle_response_submit(
    ws: WebSocket,
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    msg: dict[str, Any],
) -> None:
    """Handle RESPONSE_SUBMIT: record response, check follow-up budget, advance."""
    question_id_str: str = msg.get("question_id", "")
    response_text: str = (msg.get("response_text") or "")[:50_000]
    response_type: str = msg.get("response_type", "text")

    try:
        question_id = uuid.UUID(question_id_str)
    except (ValueError, AttributeError):
        await _send_error(ws, "INVALID_QUESTION_ID", "Invalid question_id format")
        return

    # Intercept repeat/clarify requests before recording — re-deliver the question
    # without consuming a response slot or triggering follow-up logic.
    if _is_repeat_intent(response_text):
        await _handle_repeat_question(ws, db, attempt_id, state_manager, question_id_str)
        return

    input_mode = "TEXT" if response_type == "text" else "VOICE"
    idem_key = f"resp-{attempt_id}-{question_id}-ws"

    # --- Idempotency / race-condition guard ---
    # Check the question state BEFORE recording so we can detect replays.
    # If the question is already ANSWERED, this is a duplicate RESPONSE_SUBMIT
    # (e.g. client retransmitting after a network glitch or reconnect).  In that
    # case we must NOT regenerate follow-ups or advance the interview again — we
    # re-deliver the current active question so the client stays in sync.
    pre_q_result = await db.execute(
        select(InterviewQuestion).where(
            InterviewQuestion.id == question_id,
            InterviewQuestion.interview_attempt_id == attempt_id,
        )
    )
    pre_question = pre_q_result.scalar_one_or_none()
    if pre_question is None:
        await _send_error(ws, "QUESTION_NOT_FOUND", f"Question {question_id} not found")
        return
    is_replay = pre_question.question_status == InterviewQuestionStatus.ANSWERED

    if is_replay:
        # Re-deliver the most recently DELIVERED question so the client stays in
        # sync.  If none is DELIVERED, the interview has fully advanced (or the
        # attempt is COMPLETED) — send a neutral ack.
        delivered_q_result = await db.execute(
            select(InterviewQuestion)
            .where(
                InterviewQuestion.interview_attempt_id == attempt_id,
                InterviewQuestion.question_status == InterviewQuestionStatus.DELIVERED,
            )
            .order_by(InterviewQuestion.sequence_number.desc())
            .limit(1)
        )
        active_q = delivered_q_result.scalar_one_or_none()
        if active_q is not None:
            await _send_question_deliver(ws, active_q, state_manager, db)
        else:
            # No DELIVERED question — the interview has advanced past this point
            # (or is COMPLETED).  Send a neutral acknowledgement so the client
            # knows the response was received and does not block.
            await _send_json(
                ws,
                {
                    "type": "RESPONSE_ALREADY_RECORDED",
                    "question_id": str(question_id),
                    "message": "Response already recorded; interview state is current",
                },
            )
        return

    try:
        await svc.record_response(
            db,
            attempt_id,
            question_id,
            input_mode=input_mode,
            response_text=response_text,
            audio_asset_id=None,
            response_language=None,
            is_final=True,
            idempotency_key=idem_key,
        )
    except Exception as exc:
        logger.exception("Failed to record response for attempt %s", attempt_id)
        from app.config import get_settings as _get_settings
        _detail = str(exc) if _get_settings().ENVIRONMENT in ("development", "test") else "Failed to record response"
        await _send_error(ws, "RESPONSE_RECORD_FAILED", _detail)
        return

    # Re-fetch the question to get its current state after record_response committed.
    # (pre_question was fetched before the update; this ensures we see ANSWERED status.)
    q_result = await db.execute(
        select(InterviewQuestion).where(
            InterviewQuestion.id == question_id,
            InterviewQuestion.interview_attempt_id == attempt_id,
        )
    )
    question = q_result.scalar_one_or_none()
    if question is None:
        await _send_error(ws, "QUESTION_NOT_FOUND", f"Question {question_id} not found")
        return

    # Record Q&A pair to episodic memory (best-effort — never crashes the interview)
    try:
        from app.services.memory import record_qa_pair as _record_qa_pair

        await _record_qa_pair(
            db,
            attempt_id=str(attempt_id),
            question_text=question.question_text_snapshot,
            response_text=response_text,
            section_code=question.section_code,
        )
    except Exception as _mem_exc:  # noqa: BLE001
        logger.warning(
            "Episodic memory record_qa_pair failed for attempt %s: %s",
            attempt_id,
            _mem_exc,
        )

    # Determine which question to base follow-up budget checks on.
    # For a top-level question, that's the question itself.
    # For a follow-up, we check the ROOT (top-level) ancestor's budget so that
    # multiple follow-ups can chain: Q → FU1 → FU2 → next question.
    is_follow_up = question.parent_interview_question_id is not None
    root_question_id = question_id
    if is_follow_up:
        # Walk up to find the root (top-level) question for this chain
        ancestor_id = question.parent_interview_question_id
        while ancestor_id is not None:
            anc_result = await db.execute(
                select(InterviewQuestion).where(
                    InterviewQuestion.id == ancestor_id,
                    InterviewQuestion.interview_attempt_id == attempt_id,
                )
            )
            anc = anc_result.scalar_one_or_none()
            if anc is None:
                break
            root_question_id = uuid.UUID(str(ancestor_id))
            ancestor_id = anc.parent_interview_question_id

    state = await state_manager.get_state(attempt_id) or {}
    fu_per_q: dict[str, int] = state.get("follow_ups_used_per_question", {})
    fu_per_s: dict[str, int] = state.get("follow_ups_used_per_section", {})

    attempt = await svc.get_attempt(db, attempt_id)
    plan = attempt.interview_plan_snapshot or {}
    section_map = {s["section_code"]: s for s in plan.get("sections", [])}
    section_plan = section_map.get(question.section_code, {})
    max_per_q: int = section_plan.get("max_followups_per_question", 5)
    max_per_s: int = section_plan.get("max_followups_per_section", 15)
    used_q = fu_per_q.get(str(root_question_id), 0)
    used_s = fu_per_s.get(question.section_code, 0)

    if used_q < max_per_q and used_s < max_per_s:
        try:
            delivered = await svc.generate_follow_up(
                db, state_manager, attempt_id, root_question_id,
                response_summary=response_text,
                # Pass the actual question the candidate answered (may differ from root
                # when chaining follow-ups) so the LLM sees a matching Q/A pair.
                delivered_question_text=question.question_text_snapshot,
            )
        except Exception as exc:
            # "No planned questions remaining" is a natural end-of-interview event,
            # not a system error — don't send FOLLOW_UP_FAILED to the client for it.
            from app.exceptions import ValidationError as _AppValidationError
            if not isinstance(exc, _AppValidationError):
                logger.exception("Follow-up generation failed for attempt %s", attempt_id)
                from app.config import get_settings as _get_settings
                _fu_detail = str(exc) if _get_settings().ENVIRONMENT in ("development", "test") else "Failed to generate follow-up"
                await _send_error(ws, "FOLLOW_UP_FAILED", _fu_detail)
            else:
                logger.info(
                    "No planned questions remaining for attempt %s — advancing/completing", attempt_id
                )
            # do NOT return here — fall through to advance/complete the interview
        else:
            # Follow-up generated successfully — deliver it and return.
            if delivered.parent_interview_question_id is not None:
                await _send_json(
                    ws,
                    {
                        "type": "FOLLOW_UP",
                        "question_id": str(delivered.id),
                        "text": delivered.question_text_snapshot,
                        "parent_question_id": str(root_question_id),
                    },
                )
            else:
                await _send_question_deliver(ws, delivered, state_manager, db)
            return

    # Budget exhausted OR follow-up generation failed — advance to next question / section / complete
    should_continue = await _deliver_next_or_transition(ws, db, state_manager, attempt_id)
    if not should_continue:
        await _complete_interview(ws, db, state_manager, attempt_id)


async def _handle_code_submit(
    ws: WebSocket,
    db: AsyncSession,
    state_manager: InterviewStateManager,
    attempt_id: uuid.UUID,
    msg: dict[str, Any],
) -> None:
    """Handle CODE_SUBMIT: record code as response, then advance."""
    question_id_str: str = msg.get("question_id", "")
    code: str = (msg.get("code") or "")[:100_000]
    language: str = msg.get("language", "python")

    try:
        question_id = uuid.UUID(question_id_str)
    except (ValueError, AttributeError):
        await _send_error(ws, "INVALID_QUESTION_ID", "Invalid question_id format")
        return

    response_text = f"[CODE:{language}]\n{code}"
    idem_key = f"code-{attempt_id}-{question_id}-ws"

    existing_response = await db.execute(
        select(CandidateResponse).where(CandidateResponse.idempotency_key == idem_key)
    )
    if existing_response.scalar_one_or_none() is not None:
        await _resend_active_question(ws, db, state_manager, attempt_id)
        return

    try:
        await svc.record_response(
            db,
            attempt_id,
            question_id,
            input_mode="TEXT",
            response_text=response_text,
            audio_asset_id=None,
            response_language=language,
            is_final=True,
            idempotency_key=idem_key,
        )
    except Exception as exc:
        logger.exception("Failed to record code submission for attempt %s", attempt_id)
        from app.config import get_settings as _get_settings
        _code_detail = str(exc) if _get_settings().ENVIRONMENT in ("development", "test") else "Failed to record code submission"
        await _send_error(ws, "CODE_RECORD_FAILED", _code_detail)
        return

    should_continue = await _deliver_next_or_transition(ws, db, state_manager, attempt_id)
    if not should_continue:
        await _complete_interview(ws, db, state_manager, attempt_id)


async def _handle_repeat_question(
    ws: WebSocket,
    db: AsyncSession,
    attempt_id: uuid.UUID,
    state_manager: "InterviewStateManager",
    question_id_str: str,
) -> None:
    """Re-deliver the current question verbatim without recording a response."""
    try:
        q_id = uuid.UUID(question_id_str)
    except (ValueError, AttributeError):
        await _send_error(ws, "INVALID_QUESTION_ID", "Invalid question_id format")
        return

    q_result = await db.execute(
        select(InterviewQuestion).where(
            InterviewQuestion.id == q_id,
            InterviewQuestion.interview_attempt_id == attempt_id,
        )
    )
    question = q_result.scalar_one_or_none()
    if question is None:
        await _send_error(ws, "QUESTION_NOT_FOUND", f"Question {q_id} not found")
        return

    await _send_question_deliver(ws, question, state_manager, db)


# Phrases that indicate the candidate wants the question repeated, not an actual answer.
# These are anchored to the START of the message and only trigger for short messages
# (≤ 120 chars) to avoid false-positives on real answers like
# "I didn't understand why the algorithm is O(n log n)..."
_REPEAT_PATTERNS: tuple[str, ...] = (
    "can you repeat",
    "could you repeat",
    "please repeat",
    "repeat that",
    "repeat the question",
    "say that again",
    "say it again",
    "can you say that again",
    "can't hear",
    "can you rephrase",
    "could you rephrase",
    "what was the question",
    "what is the question",
)


def _is_repeat_intent(text: str) -> bool:
    """Return True when the response text is clearly a repeat/clarify request.

    Only fires for short messages (≤ 120 chars) that START with a repeat phrase,
    so real answers that happen to contain these words are not misclassified.
    """
    stripped = text.strip()
    if len(stripped) > 120:
        return False
    normalised = stripped.lower()
    return any(normalised.startswith(pat) for pat in _REPEAT_PATTERNS)


async def _handle_clarification_request(
    ws: WebSocket,
    db: AsyncSession,
    attempt_id: uuid.UUID,
    msg: dict[str, Any],
) -> None:
    """Handle CLARIFICATION_REQUEST: rephrase the current question via LLM without recording a response."""
    question_id_str: str = msg.get("question_id", "")
    candidate_text: str = msg.get("text", "")

    try:
        question_id = uuid.UUID(question_id_str)
    except (ValueError, AttributeError):
        await _send_error(ws, "INVALID_QUESTION_ID", "Invalid question_id format")
        return

    try:
        clarification = await svc.generate_clarification(
            db, attempt_id, question_id, candidate_text
        )
    except Exception as exc:
        logger.exception("Clarification generation failed for attempt %s", attempt_id)
        from app.config import get_settings as _get_settings
        _clar_detail = str(exc) if _get_settings().ENVIRONMENT in ("development", "test") else "Failed to generate clarification"
        await _send_error(ws, "CLARIFICATION_FAILED", _clar_detail)
        return

    await _send_json(
        ws,
        {
            "type": "CLARIFICATION",
            "question_id": str(question_id),
            "text": clarification,
        },
    )


async def _handle_proctoring_event(
    ws: WebSocket,
    db: AsyncSession,
    attempt_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    msg: dict[str, Any],
) -> None:
    """Handle PROCTORING_EVENT: insert interview_event with INTEGRITY category (§8.7)."""
    event_subtype: str = msg.get("event_subtype", "")
    metadata: dict[str, Any] | None = msg.get("metadata")

    valid_subtypes = {"tab_switch", "visibility_change", "fullscreen_exit", "copy_paste"}
    if event_subtype not in valid_subtypes:
        await _send_error(
            ws,
            "INVALID_PROCTORING_SUBTYPE",
            f"Unknown proctoring subtype: {event_subtype!r}. "
            f"Valid: {sorted(valid_subtypes)}",
        )
        return

    # VULN-08 fix: Reject oversized metadata to prevent unbounded storage.
    _MAX_METADATA_BYTES = 4096
    if len(json.dumps(metadata or {})) > _MAX_METADATA_BYTES:
        await _send_error(
            ws,
            "METADATA_TOO_LARGE",
            f"Proctoring metadata exceeds the maximum allowed size of {_MAX_METADATA_BYTES} bytes",
        )
        return

    await svc.record_event(
        db,
        attempt_id=attempt_id,
        event_category=InterviewEventCategory.INTEGRITY,
        event_type=event_subtype,
        payload=metadata or {},
        idempotency_key=None,
        actor_user_id=actor_user_id,
    )


# ---------------------------------------------------------------------------
# Disconnect handler (§8.6)
# ---------------------------------------------------------------------------


async def _on_disconnect(
    attempt_id: uuid.UUID,
    conn_id: str,
    state_manager: InterviewStateManager,
    redis: aioredis.Redis,
) -> None:
    """Checkpoint, pause, start grace-period task on disconnect."""
    # Determine whether this is the active connection (not a kicked/superseded one)
    entry = _active_ws.get(attempt_id)
    is_active = entry is not None and entry[1] == conn_id
    if is_active:
        del _active_ws[attempt_id]

    async with async_session_factory() as db:
        # Checkpoint must complete before status change (§8.6); always safe to checkpoint
        try:
            await svc.checkpoint_context(db, state_manager, attempt_id)
        except Exception as exc:
            logger.warning("Checkpoint failed for attempt %s: %s", attempt_id, exc)

        # Only pause and start grace period for the connection that was actually active;
        # a kicked (superseded) connection must not interfere with the new active session.
        if is_active:
            try:
                attempt = await svc.get_attempt(db, attempt_id)
                if attempt.attempt_status == AttemptStatus.IN_PROGRESS:
                    await svc.transition_attempt(db, attempt_id, AttemptStatus.PAUSED)
            except Exception as exc:
                logger.warning("Pause failed for attempt %s: %s", attempt_id, exc)

    if is_active:
        async def _grace_period() -> None:
            """After 30 s, transition to EXPIRED if still PAUSED and not reconnected."""
            await asyncio.sleep(_GRACE_PERIOD)
            if _active_ws.get(attempt_id) is not None:
                return  # Reconnected on this process.

            # The in-process registry cannot see a reconnect handled by another
            # API instance. Compare the shared Redis owner before expiring the attempt.
            try:
                current_owner = await redis.get(_lock_key(attempt_id))
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Cannot verify WebSocket owner for grace-period attempt %s: %s",
                    attempt_id,
                    exc,
                )
                return  # Fail safe: never expire while ownership is unknown.

            if current_owner is not None and str(current_owner) != conn_id:
                return  # A different API instance owns the reconnected session.

            async with async_session_factory() as db2:
                try:
                    attempt = await svc.get_attempt(db2, attempt_id)
                    if attempt.attempt_status == AttemptStatus.PAUSED:
                        await svc.transition_attempt(db2, attempt_id, AttemptStatus.EXPIRED)
                except Exception as exc:
                    logger.warning(
                        "Grace-period EXPIRED transition failed for %s: %s", attempt_id, exc
                    )

        asyncio.create_task(_grace_period())


# ---------------------------------------------------------------------------
# Cross-instance kick listener (Fix 2)
# ---------------------------------------------------------------------------


async def _listen_for_kick(
    ws: WebSocket,
    attempt_id: uuid.UUID,
    conn_id: str,
    redis: aioredis.Redis,
) -> None:
    """Subscribe to the Redis kick channel; close WS if another instance claims the slot.

    When a new connection on a *different* server instance takes over the slot it
    publishes ``{"conn_id": <new_conn_id>}`` on ``ws:kick:{attempt_id}``.  Any
    existing connection that sees a ``conn_id`` different from its own knows it has
    been superseded and must close.
    """
    channel = f"ws:kick:{attempt_id}"
    pubsub = redis.pubsub()
    try:
        await pubsub.subscribe(channel)
        async for message in pubsub.listen():
            if message["type"] == "message":
                try:
                    data = json.loads(message["data"])
                except (json.JSONDecodeError, TypeError):
                    continue
                # If the announced conn_id differs from ours, we are the kicked side
                if data.get("conn_id") != conn_id:
                    await _send_error(
                        ws,
                        "KICKED",
                        "New connection established — this connection has been replaced",
                    )
                    with contextlib.suppress(Exception):
                        await ws.close(code=4000)
                    return
    except asyncio.CancelledError:
        pass
    except Exception as exc:  # noqa: BLE001
        # Redis unavailable — cross-instance kick disabled; same-instance dict still works
        logger.warning(
            "Cross-instance kick listener failed for attempt %s: %s", attempt_id, exc,
        )
    finally:
        with contextlib.suppress(Exception):
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()  # type: ignore[no-untyped-call]


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------


@router.websocket("/interviews/{attempt_id}/ws")
async def interview_ws(
    websocket: WebSocket,
    attempt_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    access_token_cookie: str | None = Cookie(default=None, alias="access_token"),
) -> None:
    """Live interview WebSocket.

    Authentication is performed exclusively via the HTTP-only ``access_token`` cookie
    (SameSite=Strict, same-origin).  The cookie is included automatically on the
    WebSocket upgrade request by the browser, so no token needs to be passed in the URL.
    Passing tokens in query parameters exposes them in proxy/CDN logs and browser history.
    Single-active-connection per attempt enforced via Redis lock + in-process registry.
    """
    resolved_token = access_token_cookie

    # 1. Auth and attempt validation (before accept — allows clean close with code)
    sp: StudentProfile
    user: AppUser
    attempt: InterviewAttempt
    try:
        if not resolved_token:
            await websocket.accept()
            await _send_error(websocket, "AUTH_ERROR", "Missing authentication token")
            await websocket.close(code=4001, reason="Missing authentication token")
            return
        user, sp = await _authenticate_ws_token(resolved_token, db, redis)
        attempt = await _validate_attempt_for_ws(db, attempt_id, sp.id)
    except (UnauthorizedError, ForbiddenError) as exc:
        await websocket.accept()
        await _send_error(websocket, "AUTH_ERROR", str(exc))
        await websocket.close(code=4001, reason=str(exc))
        return
    except ValidationError as exc:
        await websocket.accept()
        await _send_error(websocket, "INVALID_STATE", str(exc))
        await websocket.close(code=4002, reason=str(exc))
        return
    except NotFoundError as exc:
        await websocket.accept()
        await _send_error(websocket, "NOT_FOUND", str(exc))
        await websocket.close(code=4003, reason=str(exc))
        return
    except Exception as exc:
        await websocket.accept()
        await _send_error(websocket, "INTERNAL_ERROR", str(exc))
        await websocket.close(code=4003, reason=str(exc))
        return

    config_snapshot = attempt.resolved_configuration_snapshot or {}
    time_limit_minutes: int | None = config_snapshot.get("default_duration_minutes")
    initial_status = attempt.attempt_status

    # 2. Accept WebSocket connection
    await websocket.accept()

    # 3. Single-active-connection enforcement (§8.6)
    # Snapshot same-instance registry before claiming the slot.
    conn_id = str(uuid.uuid4())
    existing = _active_ws.get(attempt_id)

    # Atomically claim the Redis lock and retrieve the previous holder's conn_id
    # in a single SET … EX … GET command (Redis ≥ 6.2).  This eliminates the
    # GET + SETEX TOCTOU window where two instances could both see no lock and
    # both proceed.
    # decode_responses=True means the pool returns str, but mypy sees the broader
    # overload signature (bool | str | bytes | None); narrow at runtime is safe.
    try:
        _raw_old = await redis.set(
            _lock_key(attempt_id), conn_id, ex=_WS_LOCK_TTL, get=True
        )
        existing_lock_conn_id: str | None = str(_raw_old) if _raw_old else None
    except Exception as exc:  # noqa: BLE001
        logger.error("WebSocket coordination unavailable for attempt %s: %s", attempt_id, exc)
        await _send_error(
            websocket,
            "SESSION_COORDINATION_UNAVAILABLE",
            "Interview session coordination is temporarily unavailable. Please retry.",
        )
        with contextlib.suppress(Exception):
            await websocket.close(code=1013, reason="Session coordination unavailable")
        return

    # Claim the slot FIRST so that _on_disconnect of the kicked connection sees the
    # new conn_id and skips the pause/grace-period path.
    _active_ws[attempt_id] = (websocket, conn_id)

    if existing is not None:
        # Same-instance kick: directly close the old WebSocket.
        old_ws, _old_id = existing
        await _send_error(
            old_ws,
            "KICKED",
            "New connection established — this connection has been replaced",
        )
        with contextlib.suppress(Exception):
            await old_ws.close(code=4000)
    elif existing_lock_conn_id is not None:
        # Cross-instance duplicate: publish a kick signal so the other server
        # instance closes its WebSocket.
        logger.warning(
            "Cross-instance duplicate WebSocket for attempt %s (lock=%s); claiming lock.",
            attempt_id,
            existing_lock_conn_id,
        )
        with contextlib.suppress(Exception):
            await redis.publish(
                f"ws:kick:{attempt_id}",
                json.dumps({"conn_id": conn_id, "attempt_id": str(attempt_id)}),
            )

    state_manager = InterviewStateManager(redis)
    started_at: datetime | None = None

    # 4. Restore Redis state from DB checkpoint if needed
    await svc.restore_from_checkpoint(db, state_manager, attempt_id)

    # 5. Handle initial state
    if initial_status == AttemptStatus.PAUSED:
        # Reconnection: restore state, resume, notify client (§8.6)
        await svc.transition_attempt(db, attempt_id, AttemptStatus.IN_PROGRESS)

        last_q_result = await db.execute(
            select(InterviewQuestion)
            .where(
                InterviewQuestion.interview_attempt_id == attempt_id,
                InterviewQuestion.question_status.in_(
                    [InterviewQuestionStatus.DELIVERED, InterviewQuestionStatus.ANSWERED]
                ),
            )
            .order_by(InterviewQuestion.sequence_number.desc())
            .limit(1)
        )
        last_q = last_q_result.scalar_one_or_none()
        started_at = attempt.started_at

        await _send_json(
            websocket,
            {
                "type": "RECONNECTED",
                "attempt_id": str(attempt_id),
                "resumed_from_question_id": str(last_q.id) if last_q else None,
                "elapsed_seconds": _elapsed_seconds(started_at),
            },
        )

        # Re-deliver the active question so the client can display it immediately.
        # Without this the client sits on "Waiting for your first question…" forever.
        if last_q is not None and last_q.question_status == InterviewQuestionStatus.DELIVERED:
            await _send_question_deliver(websocket, last_q, state_manager, db)
        else:
            # Last question was already answered (or no history) — deliver the next one
            should_continue = await _deliver_next_or_transition(
                websocket, db, state_manager, attempt_id
            )
            if not should_continue:
                await _complete_interview(websocket, db, state_manager, attempt_id)

    elif initial_status == AttemptStatus.READY:
        # Fresh start: deliver first question (transitions attempt → IN_PROGRESS).
        # IMPORTANT-1: wrap entirely in try/except so that any failure (ConflictError,
        # ValidationError from debit, etc.) still calls _on_disconnect which removes the
        # dead entry from _active_ws and prevents the attempt staying IN_PROGRESS forever.
        try:
            # deliver_next_question commits the first question and self-service
            # debit atomically; a failed debit leaves the attempt READY.
            question = await svc.deliver_next_question(db, state_manager, attempt_id)
            await _send_question_deliver(websocket, question, state_manager, db)
            await db.refresh(attempt)
            started_at = attempt.started_at
        except Exception:
            logger.exception(
                "READY-branch setup failed for attempt %s; disconnecting cleanly", attempt_id
            )
            await _on_disconnect(attempt_id, conn_id, state_manager, redis)
            with contextlib.suppress(Exception):
                await websocket.close(code=4003, reason="Interview setup failed")
            raise

    else:
        # IN_PROGRESS: browser refresh or duplicate tab — re-deliver active question.
        # Previously this branch did nothing, leaving the client stuck on
        # "Waiting for your first question…" with no QUESTION_DELIVER message.
        started_at = attempt.started_at

        active_q_result = await db.execute(
            select(InterviewQuestion)
            .where(
                InterviewQuestion.interview_attempt_id == attempt_id,
                InterviewQuestion.question_status == InterviewQuestionStatus.DELIVERED,
            )
            .order_by(InterviewQuestion.sequence_number.desc())
            .limit(1)
        )
        active_q = active_q_result.scalar_one_or_none()

        await _send_json(
            websocket,
            {
                "type": "RECONNECTED",
                "attempt_id": str(attempt_id),
                "resumed_from_question_id": str(active_q.id) if active_q else None,
                "elapsed_seconds": _elapsed_seconds(started_at),
            },
        )

        if active_q is not None:
            await _send_question_deliver(websocket, active_q, state_manager, db)
        else:
            # No active DELIVERED question — deliver the next one
            should_continue = await _deliver_next_or_transition(
                websocket, db, state_manager, attempt_id
            )
            if not should_continue:
                await _complete_interview(websocket, db, state_manager, attempt_id)

    # Send an immediate TIMER_UPDATE so the client displays the correct time
    # from the start, rather than waiting 30 s for the first timer loop tick.
    if started_at is not None:
        _imm_elapsed = _elapsed_seconds(started_at)
        _imm_total = (time_limit_minutes or 0) * 60
        _imm_remaining = max(0, _imm_total - _imm_elapsed) if time_limit_minutes else 0
        await _send_json(
            websocket,
            {
                "type": "TIMER_UPDATE",
                "elapsed_seconds": _imm_elapsed,
                "remaining_seconds": _imm_remaining,
                "scope": "overall",
            },
        )

    # 6. Start background tasks: timer + cross-instance kick listener (Fix 2)
    timer_task: asyncio.Task[None] = asyncio.create_task(
        _timer_loop(websocket, attempt_id, state_manager, started_at, time_limit_minutes)
    )
    kick_task: asyncio.Task[None] = asyncio.create_task(
        _listen_for_kick(websocket, attempt_id, conn_id, redis)
    )

    # 7. Main message loop
    try:
        while True:
            try:
                raw = await websocket.receive_text()
            except WebSocketDisconnect:
                break

            _WS_MAX_MSG_BYTES = 200_000
            if len(raw) > _WS_MAX_MSG_BYTES:
                await _send_error(
                    websocket, "MESSAGE_TOO_LARGE",
                    f"Message exceeds {_WS_MAX_MSG_BYTES} byte limit",
                )
                continue

            try:
                msg: dict[str, Any] = json.loads(raw)
            except json.JSONDecodeError:
                await _send_error(
                    websocket, "INVALID_JSON", "Message must be valid JSON"
                )
                continue

            msg_type: str = msg.get("type", "")

            if msg_type == "PING":
                await _send_json(websocket, {"type": "PONG"})

            elif msg_type == "QUESTION_DELIVERED_ACK":
                q_id_str: str = msg.get("question_id", "")
                _cancel_question_timer(attempt_id, q_id_str)

            elif msg_type == "RESPONSE_SUBMIT":
                await _handle_response_submit(
                    websocket, db, state_manager, attempt_id, user.id, msg
                )

            elif msg_type == "CODE_SUBMIT":
                await _handle_code_submit(
                    websocket, db, state_manager, attempt_id, msg
                )

            elif msg_type == "INTERVIEW_COMPLETE_REQUEST":
                await _complete_interview(websocket, db, state_manager, attempt_id)

            elif msg_type == "CLARIFICATION_REQUEST":
                await _handle_clarification_request(
                    websocket, db, attempt_id, msg
                )

            elif msg_type == "REPEAT_QUESTION":
                await _handle_repeat_question(
                    websocket, db, attempt_id, state_manager,
                    msg.get("question_id", ""),
                )

            elif msg_type == "PROCTORING_EVENT":
                await _handle_proctoring_event(
                    websocket, db, attempt_id, user.id, msg
                )

            else:
                await _send_error(
                    websocket,
                    "UNKNOWN_MESSAGE_TYPE",
                    f"Unknown message type: {msg_type!r}",
                )

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("WebSocket error for attempt %s: %s", attempt_id, exc)
    finally:
        # Cancel all per-question timers for this attempt so stale timers cannot
        # fire after disconnect and advance/complete a PAUSED or EXPIRED interview.
        for _key in list(_question_timers.keys()):
            if _key[0] == attempt_id:
                _task = _question_timers.pop(_key, None)
                if _task is not None:
                    _task.cancel()
        timer_task.cancel()
        kick_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await timer_task
        with contextlib.suppress(asyncio.CancelledError):
            await kick_task
        await _on_disconnect(attempt_id, conn_id, state_manager, redis)
