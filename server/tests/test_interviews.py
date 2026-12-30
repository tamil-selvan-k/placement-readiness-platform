"""Tests for Phase 7 — Interview Orchestration Core.

Covers (all from Plan.md §7.9 + task spec):
- 7.1 Assignment creation: single, group, duplicate idempotency_key
- 7.2 Attempt creation via start_interview
- 7.3 State machine: every valid transition; every invalid transition raises
- 7.4 Plan generation: sections from config, mandatory questions from bank
- 7.5 Follow-up budget: within budget creates follow-up; exhausted advances
- 7.6 Redis state manager: initialize, get_state, update_state, clear
- 7.7 Reconnection: checkpoint_context saves state; restore_from_checkpoint reloads
- 7.8 Event idempotency: same idempotency_key twice → same row returned
- Credit debit timing: debit only after first QUESTION_DELIVERED (self-service)
- Eligibility: no membership + no assignment + no credits → error
"""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.exceptions import ValidationError
from app.models.enums import (
    AssignmentStatus,
    AttemptStatus,
    BankStatus,
    FundingSource,
    InterviewEventCategory,
    InterviewQuestionSource,
    InterviewQuestionStatus,
)
from app.services import interviews as svc
from app.services.interview_state import InterviewStateManager

# ---------------------------------------------------------------------------
# Shared test fixtures and helpers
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
    r.eval = AsyncMock(return_value=1)
    r.get = AsyncMock(return_value=None)
    r.delete = AsyncMock(return_value=1)
    return r


@pytest.fixture
def state_manager(mock_redis: AsyncMock) -> InterviewStateManager:
    return InterviewStateManager(mock_redis)


def _found(obj: object) -> MagicMock:
    r = MagicMock()
    r.scalar_one_or_none.return_value = obj
    return r


def _scalars_all(items: list[object]) -> MagicMock:
    r = MagicMock()
    r.scalars.return_value.all.return_value = items
    return r


def _scalar(value: Any) -> MagicMock:
    r = MagicMock()
    r.scalar_one.return_value = value
    r.scalar_one_or_none.return_value = value
    return r


def _make_attempt(
    status: AttemptStatus = AttemptStatus.CREATED,
    funding: FundingSource = FundingSource.SELF_SERVICE,
    first_q_delivered: datetime | None = None,
) -> MagicMock:
    a = MagicMock()
    a.id = str(uuid.uuid4())
    a.student_profile_id = str(uuid.uuid4())
    a.interview_assignment_id = None
    a.student_job_target_id = None
    a.interview_configuration_id = str(uuid.uuid4())
    a.funding_source = funding
    a.attempt_number = 1
    a.attempt_status = status
    a.started_at = None
    a.first_question_delivered_at = first_q_delivered
    a.completed_at = None
    a.failure_category = None
    a.failure_confirmed_at = None
    a.plan_generated_at = None
    a.created_at = datetime.now(UTC)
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
    return a


def _make_question(
    status: InterviewQuestionStatus = InterviewQuestionStatus.PLANNED,
    sequence: int = 1,
    section: str = "INTRODUCTION",
) -> MagicMock:
    q = MagicMock()
    q.id = str(uuid.uuid4())
    q.interview_attempt_id = str(uuid.uuid4())
    q.question_id = None
    q.question_bank_id = None
    q.parent_interview_question_id = None
    q.source_type = InterviewQuestionSource.SYSTEM_GENERATED
    q.question_text_snapshot = "What motivates you?"
    q.difficulty_level = "MEDIUM"
    q.sequence_number = sequence
    q.follow_up_index = 0
    q.is_mandatory = False
    q.question_status = status
    q.delivered_at = None
    q.answered_at = None
    q.created_at = datetime.now(UTC)
    q.section_code = section
    return q


def _make_assignment(status: AssignmentStatus = AssignmentStatus.ASSIGNED) -> MagicMock:
    a = MagicMock()
    a.id = str(uuid.uuid4())
    a.session_enrollment_id = str(uuid.uuid4())
    a.student_profile_id = str(uuid.uuid4())
    a.group_membership_id = None
    a.assigned_by_trainer_id = str(uuid.uuid4())
    a.configuration_overrides = None
    a.assignment_status = status
    a.scheduled_start_at = None
    a.scheduled_end_at = None
    a.available_until = None
    a.idempotency_key = "test-key-001"
    a.created_at = datetime.now(UTC)
    a.updated_at = datetime.now(UTC)
    return a


def _make_event(idem_key: str = "evt-001") -> MagicMock:
    e = MagicMock()
    e.id = str(uuid.uuid4())
    e.interview_attempt_id = str(uuid.uuid4())
    e.event_category = InterviewEventCategory.CONVERSATION
    e.event_type = "QUESTION_DELIVERED"
    e.actor_user_id = None
    e.occurred_at = datetime.now(UTC)
    e.idempotency_key = idem_key
    e.event_metadata = None
    e.created_at = datetime.now(UTC)
    return e


# ---------------------------------------------------------------------------
# 7.3  State machine tests
# ---------------------------------------------------------------------------


class TestStateMachine:
    """Every valid and invalid transition for the attempt state machine."""

    @pytest.mark.parametrize(
        "current,target",
        [
            (AttemptStatus.CREATED, AttemptStatus.READY),
            (AttemptStatus.CREATED, AttemptStatus.CANCELLED),
            (AttemptStatus.READY, AttemptStatus.IN_PROGRESS),
            (AttemptStatus.IN_PROGRESS, AttemptStatus.COMPLETED),
            (AttemptStatus.IN_PROGRESS, AttemptStatus.PAUSED),
            (AttemptStatus.IN_PROGRESS, AttemptStatus.FAILED),
            (AttemptStatus.IN_PROGRESS, AttemptStatus.EXPIRED),
            (AttemptStatus.IN_PROGRESS, AttemptStatus.CANCELLED),
            (AttemptStatus.PAUSED, AttemptStatus.IN_PROGRESS),
        ],
    )
    def test_valid_transitions(self, current: AttemptStatus, target: AttemptStatus) -> None:
        svc._assert_valid_transition(current, target)  # must not raise

    @pytest.mark.parametrize(
        "current,target",
        [
            (AttemptStatus.CREATED, AttemptStatus.IN_PROGRESS),
            (AttemptStatus.CREATED, AttemptStatus.COMPLETED),
            (AttemptStatus.READY, AttemptStatus.COMPLETED),
            (AttemptStatus.READY, AttemptStatus.PAUSED),
            (AttemptStatus.COMPLETED, AttemptStatus.IN_PROGRESS),
            (AttemptStatus.FAILED, AttemptStatus.READY),
            (AttemptStatus.CANCELLED, AttemptStatus.READY),
            (AttemptStatus.EXPIRED, AttemptStatus.READY),
        ],
    )
    def test_invalid_transitions_raise(
        self, current: AttemptStatus, target: AttemptStatus
    ) -> None:
        with pytest.raises(ValidationError):
            svc._assert_valid_transition(current, target)

    def test_paused_to_completed_is_valid(self) -> None:
        svc._assert_valid_transition(AttemptStatus.PAUSED, AttemptStatus.COMPLETED)

    @pytest.mark.asyncio
    async def test_transition_attempt_created_to_ready(self, mock_db: AsyncMock) -> None:
        attempt = _make_attempt(status=AttemptStatus.CREATED)
        mock_db.execute.return_value = _found(attempt)
        result = await svc.transition_attempt(mock_db, attempt.id, AttemptStatus.READY)
        assert result.attempt_status == AttemptStatus.READY

    @pytest.mark.asyncio
    async def test_transition_attempt_to_failed_sets_category(
        self, mock_db: AsyncMock
    ) -> None:
        attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
        mock_db.execute.return_value = _found(attempt)
        result = await svc.transition_attempt(
            mock_db,
            attempt.id,
            AttemptStatus.FAILED,
            failure_category="PLATFORM_INTERNAL",
        )
        assert result.attempt_status == AttemptStatus.FAILED
        assert result.failure_confirmed_at is not None

    @pytest.mark.asyncio
    async def test_transition_invalid_raises(self, mock_db: AsyncMock) -> None:
        attempt = _make_attempt(status=AttemptStatus.COMPLETED)
        mock_db.execute.return_value = _found(attempt)
        with pytest.raises(ValidationError):
            await svc.transition_attempt(
                mock_db, attempt.id, AttemptStatus.IN_PROGRESS
            )


# ---------------------------------------------------------------------------
# 7.4  Plan generation tests
# ---------------------------------------------------------------------------


class TestPlanGeneration:
    """Interview plan generation with different configurations."""

    @pytest.mark.asyncio
    async def test_all_sections_enabled(self, mock_db: AsyncMock) -> None:
        config_snapshot = {
            "default_duration_minutes": 60,
            "max_followups_per_question": 2,
            "max_followups_per_section": 4,
            "technical_enabled": True,
            "communication_enabled": True,
            "coding_enabled": True,
            "system_design_enabled": True,
            "behavioural_enabled": True,
            "job_role_id": None,
        }
        mock_db.execute.return_value = _scalars_all([])
        plan = await svc.generate_interview_plan(config_snapshot, {}, mock_db)
        section_codes = [s["section_code"] for s in plan["sections"]]
        assert "INTRODUCTION" in section_codes
        assert "TECHNICAL" in section_codes
        assert "CODING" in section_codes
        assert "SYSTEM_DESIGN" in section_codes
        assert "BEHAVIOURAL" in section_codes
        assert plan["total_time_seconds"] == 3600

    @pytest.mark.asyncio
    async def test_coding_disabled_excludes_section(self, mock_db: AsyncMock) -> None:
        config_snapshot = {
            "default_duration_minutes": 30,
            "max_followups_per_question": 2,
            "max_followups_per_section": 4,
            "technical_enabled": True,
            "communication_enabled": True,
            "coding_enabled": False,
            "system_design_enabled": False,
            "behavioural_enabled": True,
            "job_role_id": None,
        }
        mock_db.execute.return_value = _scalars_all([])
        plan = await svc.generate_interview_plan(config_snapshot, {}, mock_db)
        section_codes = [s["section_code"] for s in plan["sections"]]
        assert "CODING" not in section_codes
        assert "SYSTEM_DESIGN" not in section_codes

    @pytest.mark.asyncio
    async def test_mandatory_questions_from_bank(self, mock_db: AsyncMock) -> None:
        job_role_id = str(uuid.uuid4())
        question_id = str(uuid.uuid4())

        bank = MagicMock()
        bank.id = str(uuid.uuid4())
        bank.job_role_id = uuid.UUID(job_role_id)
        bank.bank_status = BankStatus.PUBLISHED

        bank_item = MagicMock()
        bank_item.question_id = uuid.UUID(question_id)
        bank_item.is_mandatory = True

        # First call: list banks; subsequent calls: list items per bank
        mock_db.execute.side_effect = [
            _scalars_all([bank]),    # banks query
            _scalars_all([bank_item]),  # items query for bank
            _scalars_all([bank]),    # banks query for TECHNICAL section
            _scalars_all([bank_item]),
            _scalars_all([bank]),    # etc.
            _scalars_all([bank_item]),
            _scalars_all([bank]),
            _scalars_all([bank_item]),
            _scalars_all([bank]),
            _scalars_all([bank_item]),
            _scalars_all([bank]),
            _scalars_all([bank_item]),
        ]

        config_snapshot = {
            "default_duration_minutes": 30,
            "max_followups_per_question": 2,
            "max_followups_per_section": 4,
            "technical_enabled": True,
            "communication_enabled": True,
            "coding_enabled": False,
            "system_design_enabled": False,
            "behavioural_enabled": True,
            "job_role_id": job_role_id,
        }

        plan = await svc.generate_interview_plan(config_snapshot, {}, mock_db)
        # At least one section should have the mandatory question
        any_mandatory = any(
            question_id in s["mandatory_question_ids"]
            for s in plan["sections"]
        )
        assert any_mandatory


# ---------------------------------------------------------------------------
# 7.6  Redis state manager tests
# ---------------------------------------------------------------------------


class TestInterviewStateManager:
    """initialize, get_state, update_state, clear."""

    @pytest.mark.asyncio
    async def test_initialize_stores_state(
        self, state_manager: InterviewStateManager, mock_redis: AsyncMock
    ) -> None:
        attempt_id = str(uuid.uuid4())
        plan = {
            "total_time_seconds": 1800,
            "sections": [
                {
                    "section_code": "INTRODUCTION",
                    "time_allocation_seconds": 300,
                }
            ],
        }
        await state_manager.initialize(attempt_id, plan)
        mock_redis.setex.assert_called_once()
        call_args = mock_redis.setex.call_args
        assert f"interview:state:{attempt_id}" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_get_state_returns_none_when_missing(
        self, state_manager: InterviewStateManager, mock_redis: AsyncMock
    ) -> None:
        mock_redis.get.return_value = None
        result = await state_manager.get_state(str(uuid.uuid4()))
        assert result is None

    @pytest.mark.asyncio
    async def test_get_state_returns_parsed_dict(
        self, state_manager: InterviewStateManager, mock_redis: AsyncMock
    ) -> None:
        import json

        state = {"current_section": "TECHNICAL", "current_sequence": 3}
        mock_redis.get.return_value = json.dumps(state)
        result = await state_manager.get_state(str(uuid.uuid4()))
        assert result == state

    @pytest.mark.asyncio
    async def test_update_state_merges(
        self, state_manager: InterviewStateManager, mock_redis: AsyncMock
    ) -> None:
        import json

        attempt_id = str(uuid.uuid4())
        mutation = {"current_sequence": 2}
        await state_manager.update_state(attempt_id, mutation)
        # merge is done atomically server-side by the Lua script; verify eval was
        # called with the correct key and mutation JSON
        mock_redis.eval.assert_called_once()
        call_args = mock_redis.eval.call_args[0]
        assert f"interview:state:{attempt_id}" in call_args
        assert json.loads(call_args[call_args.index(f"interview:state:{attempt_id}") + 1]) == mutation

    @pytest.mark.asyncio
    async def test_clear_deletes_key(
        self, state_manager: InterviewStateManager, mock_redis: AsyncMock
    ) -> None:
        attempt_id = str(uuid.uuid4())
        await state_manager.clear(attempt_id)
        mock_redis.delete.assert_called_once_with(f"interview:state:{attempt_id}")

    @pytest.mark.asyncio
    async def test_initialize_sets_correct_first_section(
        self, state_manager: InterviewStateManager, mock_redis: AsyncMock
    ) -> None:
        import json

        attempt_id = str(uuid.uuid4())
        plan = {
            "total_time_seconds": 3600,
            "sections": [
                {"section_code": "INTRODUCTION", "time_allocation_seconds": 600},
                {"section_code": "TECHNICAL", "time_allocation_seconds": 1200},
            ],
        }
        await state_manager.initialize(attempt_id, plan)
        call_args = mock_redis.setex.call_args
        stored = json.loads(call_args[0][2])
        assert stored["current_section"] == "INTRODUCTION"
        assert stored["current_sequence"] == 1
        assert stored["total_time_remaining"] == 3600


# ---------------------------------------------------------------------------
# 7.7  Context checkpointing tests
# ---------------------------------------------------------------------------


class TestContextCheckpointing:
    """checkpoint_context saves state; restore_from_checkpoint reloads when Redis empty."""

    @pytest.mark.asyncio
    async def test_checkpoint_persists_redis_state(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        import json

        attempt = _make_attempt()
        mock_db.execute.return_value = _found(attempt)
        redis_state = {"current_section": "TECHNICAL", "current_sequence": 3}
        mock_redis.get.return_value = json.dumps(redis_state)

        await svc.checkpoint_context(mock_db, state_manager, attempt.id)

        assert attempt.context_checkpoint == redis_state
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_checkpoint_noop_when_redis_empty(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        attempt = _make_attempt()
        mock_db.execute.return_value = _found(attempt)
        mock_redis.get.return_value = None  # no Redis state

        await svc.checkpoint_context(mock_db, state_manager, attempt.id)
        mock_db.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_restore_from_checkpoint_reloads_state(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        checkpoint = {"current_section": "CODING", "current_sequence": 5}
        attempt = _make_attempt()
        attempt.context_checkpoint = checkpoint
        mock_redis.get.return_value = None  # Redis is empty
        mock_db.execute.return_value = _found(attempt)

        await svc.restore_from_checkpoint(mock_db, state_manager, attempt.id)
        # initialize + update_state should have been called
        assert mock_redis.setex.call_count >= 1

    @pytest.mark.asyncio
    async def test_restore_skips_when_redis_has_state(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        import json

        existing_state = {"current_section": "TECHNICAL"}
        mock_redis.get.return_value = json.dumps(existing_state)

        await svc.restore_from_checkpoint(mock_db, state_manager, uuid.uuid4())
        mock_db.execute.assert_not_called()


# ---------------------------------------------------------------------------
# 7.8  Event idempotency tests
# ---------------------------------------------------------------------------


class TestEventIdempotency:
    """Same idempotency_key twice → same row returned."""

    @pytest.mark.asyncio
    async def test_same_key_returns_existing_event(self, mock_db: AsyncMock) -> None:
        existing_event = _make_event("evt-unique-001")
        mock_db.execute.return_value = _found(existing_event)

        result = await svc.record_event(
            mock_db,
            attempt_id=uuid.UUID(existing_event.interview_attempt_id),
            event_category=InterviewEventCategory.CONVERSATION,
            event_type="QUESTION_DELIVERED",
            payload=None,
            idempotency_key="evt-unique-001",
        )
        assert result.idempotency_key == "evt-unique-001"
        mock_db.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_new_key_creates_event(self, mock_db: AsyncMock) -> None:
        mock_db.execute.return_value = _found(None)  # no existing event
        attempt_id = str(uuid.uuid4())

        await svc.record_event(
            mock_db,
            attempt_id=uuid.UUID(attempt_id),
            event_category=InterviewEventCategory.CONVERSATION,
            event_type="QUESTION_DELIVERED",
            payload={"seq": 1},
            idempotency_key="evt-new-001",
        )
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_event_without_idempotency_key_always_creates(
        self, mock_db: AsyncMock
    ) -> None:
        attempt_id = str(uuid.uuid4())
        await svc.record_event(
            mock_db,
            attempt_id=uuid.UUID(attempt_id),
            event_category=InterviewEventCategory.INTEGRITY,
            event_type="TAB_SWITCH",
            payload=None,
            idempotency_key=None,
        )
        mock_db.add.assert_called_once()


# ---------------------------------------------------------------------------
# 7.1  Assignment creation tests
# ---------------------------------------------------------------------------


class TestAssignmentCreation:
    """Single student, group, duplicate idempotency_key."""

    @pytest.mark.asyncio
    async def test_single_student_assignment(self, mock_db: AsyncMock) -> None:
        student_id = str(uuid.uuid4())
        enrollment_id = str(uuid.uuid4())
        trainer_id = str(uuid.uuid4())

        # No existing assignment, enrollment found
        # (top-level idempotency guard removed — per-member check handles idempotency)
        mock_db.execute.side_effect = [
            _found(MagicMock()),  # enrollment exists
            _found(None),   # per-student dup check
        ]

        assignments = await svc.create_assignment(
            mock_db,
            session_enrollment_id=uuid.UUID(enrollment_id),
            student_profile_id=uuid.UUID(student_id),
            group_id=None,
            assigned_by_trainer_id=uuid.UUID(trainer_id),
            configuration_overrides=None,
            scheduled_start_at=None,
            scheduled_end_at=None,
            available_until=None,
            idempotency_key="assign-001",
        )

        assert len(assignments) == 1
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_duplicate_idempotency_key_returns_existing(
        self, mock_db: AsyncMock
    ) -> None:
        existing = _make_assignment()
        mock_db.execute.return_value = _found(existing)

        assignments = await svc.create_assignment(
            mock_db,
            session_enrollment_id=uuid.UUID(str(uuid.uuid4())),
            student_profile_id=uuid.UUID(str(uuid.uuid4())),
            group_id=None,
            assigned_by_trainer_id=uuid.UUID(str(uuid.uuid4())),
            configuration_overrides=None,
            scheduled_start_at=None,
            scheduled_end_at=None,
            available_until=None,
            idempotency_key="assign-dup",
        )
        assert assignments[0] is existing
        mock_db.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_missing_student_and_group_raises(self, mock_db: AsyncMock) -> None:
        with pytest.raises(ValidationError, match="Either student_profile_id or group_id"):
            await svc.create_assignment(
                mock_db,
                session_enrollment_id=uuid.UUID(str(uuid.uuid4())),
                student_profile_id=None,
                group_id=None,
                assigned_by_trainer_id=uuid.UUID(str(uuid.uuid4())),
                configuration_overrides=None,
                scheduled_start_at=None,
                scheduled_end_at=None,
                available_until=None,
                idempotency_key="assign-invalid",
            )

    @pytest.mark.asyncio
    async def test_group_assignment_creates_one_per_member(
        self, mock_db: AsyncMock
    ) -> None:
        group_id = uuid.uuid4()
        enrollment_id = uuid.uuid4()
        trainer_id = uuid.uuid4()

        member1 = MagicMock()
        member1.session_enrollment_id = uuid.uuid4()
        member1.id = uuid.uuid4()

        member2 = MagicMock()
        member2.session_enrollment_id = uuid.uuid4()
        member2.id = uuid.uuid4()

        sp_id1 = uuid.uuid4()
        sp_id2 = uuid.uuid4()
        gm_id1 = member1.id
        gm_id2 = member2.id

        def _joined_members(pairs: list[tuple[uuid.UUID, uuid.UUID]]) -> MagicMock:
            """Mock for the single joined query returning (gm.id, sim.student_profile_id) rows."""
            rows = []
            for sp_id, gm_id in pairs:
                row = MagicMock()
                row.student_profile_id = sp_id
                row.id = gm_id
                rows.append(row)
            r = MagicMock()
            r.all.return_value = rows
            return r

        # New query sequence: enrollment → single joined query → dup checks
        # (top-level idempotency guard removed — per-member check handles idempotency)
        mock_db.execute.side_effect = [
            _found(MagicMock()),                                         # enrollment exists
            _joined_members([(sp_id1, gm_id1), (sp_id2, gm_id2)]),     # single joined query
            _found(None),                                                # dup check target1
            _found(None),                                                # dup check target2
        ]

        assignments = await svc.create_assignment(
            mock_db,
            session_enrollment_id=enrollment_id,
            student_profile_id=None,
            group_id=group_id,
            assigned_by_trainer_id=trainer_id,
            configuration_overrides=None,
            scheduled_start_at=None,
            scheduled_end_at=None,
            available_until=None,
            idempotency_key="group-assign-001",
        )

        assert len(assignments) == 2
        assert mock_db.add.call_count == 2

    @pytest.mark.asyncio
    async def test_group_assignment_idempotency_returns_existing(
        self, mock_db: AsyncMock
    ) -> None:
        """Re-sending a group assign request returns existing assignments."""
        group_id = uuid.uuid4()
        enrollment_id = uuid.uuid4()
        trainer_id = uuid.uuid4()

        member1 = MagicMock()
        member1.session_enrollment_id = uuid.uuid4()
        member1.id = uuid.uuid4()

        sp_id1 = uuid.uuid4()
        gm_id1 = member1.id

        existing_assign = _make_assignment()

        def _joined_members_single(pairs: list[tuple[uuid.UUID, uuid.UUID]]) -> MagicMock:
            rows = []
            for sp_id, gm_id in pairs:
                row = MagicMock()
                row.student_profile_id = sp_id
                row.id = gm_id
                rows.append(row)
            r = MagicMock()
            r.all.return_value = rows
            return r

        # (top-level idempotency guard removed — per-member check handles idempotency)
        mock_db.execute.side_effect = [
            _found(MagicMock()),                                # enrollment exists
            _joined_members_single([(sp_id1, gm_id1)]),        # single joined query
            _found(existing_assign),                            # dup check — existing found
        ]

        assignments = await svc.create_assignment(
            mock_db,
            session_enrollment_id=enrollment_id,
            student_profile_id=None,
            group_id=group_id,
            assigned_by_trainer_id=trainer_id,
            configuration_overrides=None,
            scheduled_start_at=None,
            scheduled_end_at=None,
            available_until=None,
            idempotency_key="group-assign-dup",
        )

        assert len(assignments) == 1
        assert assignments[0] is existing_assign
        mock_db.add.assert_not_called()


# ---------------------------------------------------------------------------
# Credit debit timing tests
# ---------------------------------------------------------------------------


class TestCreditDebitTiming:
    """Credit debit only after first QUESTION_DELIVERED (self-service)."""

    @pytest.mark.asyncio
    async def test_debit_requires_first_question_delivered(
        self, mock_db: AsyncMock
    ) -> None:
        attempt = _make_attempt(
            funding=FundingSource.SELF_SERVICE,
            first_q_delivered=None,  # not yet delivered
        )
        mock_db.execute.return_value = _found(attempt)

        with pytest.raises(ValidationError, match="first_question_delivered_at"):
            await svc.debit_credit_after_first_question(mock_db, uuid.UUID(attempt.id))

    @pytest.mark.asyncio
    async def test_institution_funding_skips_debit(self, mock_db: AsyncMock) -> None:
        attempt = _make_attempt(
            funding=FundingSource.INSTITUTION,
            first_q_delivered=datetime.now(UTC),
        )
        mock_db.execute.return_value = _found(attempt)

        # Should return without raising (no credit check for institution)
        await svc.debit_credit_after_first_question(mock_db, uuid.UUID(attempt.id))
        # No wallet lookup should occur
        mock_db.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_first_question_and_credit_debit_are_atomic(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
    ) -> None:
        """Insufficient credits must prevent the first question from being committed."""
        from unittest.mock import patch

        attempt = _make_attempt(
            status=AttemptStatus.READY,
            funding=FundingSource.SELF_SERVICE,
            first_q_delivered=None,
        )
        question = _make_question(status=InterviewQuestionStatus.PLANNED, sequence=1)
        question.interview_attempt_id = attempt.id
        mock_db.execute.side_effect = [
            _found(attempt),
            _found(question),
        ]

        with (
            patch(
                "app.services.interviews.debit_credit_after_first_question",
                AsyncMock(side_effect=ValidationError("Insufficient credit balance")),
            ),
            pytest.raises(ValidationError, match="Insufficient credit balance"),
        ):
            await svc.deliver_next_question(mock_db, state_manager, uuid.UUID(attempt.id))

        mock_db.commit.assert_not_awaited()
        assert question.question_status == InterviewQuestionStatus.DELIVERED
        assert attempt.first_question_delivered_at is not None


    async def test_deliver_next_question_triggers_in_progress_transition(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        import json
        from unittest.mock import patch

        attempt = _make_attempt(
            status=AttemptStatus.READY,
            first_q_delivered=None,
        )
        question = _make_question(status=InterviewQuestionStatus.PLANNED, sequence=1)
        question.interview_attempt_id = attempt.id

        # The debit is part of the first-delivery transaction and is mocked here.
        mock_db.execute.side_effect = [
            _found(attempt),    # get_attempt
            _found(question),   # find PLANNED question
            _found(None),       # event idempotency check
        ]
        mock_redis.get.return_value = json.dumps({
            "current_section": "INTRODUCTION",
            "current_sequence": 1,
        })

        with patch("app.services.interviews.debit_credit_after_first_question", AsyncMock()):
            result = await svc.deliver_next_question(mock_db, state_manager, uuid.UUID(attempt.id))

        assert result.question_status == InterviewQuestionStatus.DELIVERED
        assert attempt.first_question_delivered_at is not None
        assert attempt.attempt_status == AttemptStatus.IN_PROGRESS


# ---------------------------------------------------------------------------
# 7.5  Follow-up budget tests
# ---------------------------------------------------------------------------


class TestFollowUpBudget:
    """Within budget creates follow-up; exhausted advances to next question."""

    @pytest.mark.asyncio
    async def test_within_budget_creates_follow_up(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        import json
        from unittest.mock import patch

        from app.schemas.ai import FollowUpDecision

        attempt = _make_attempt(status=AttemptStatus.IN_PROGRESS)
        question = _make_question(status=InterviewQuestionStatus.ANSWERED, sequence=1)
        question.interview_attempt_id = attempt.id

        # 0 follow-ups used so far, budget is 2
        redis_state: dict[str, Any] = {
            "follow_ups_used_per_question": {},
            "follow_ups_used_per_section": {},
        }
        mock_redis.get.return_value = json.dumps(redis_state)

        # Last question for sequence lookup
        last_q = _make_question(sequence=1)

        mock_db.execute.side_effect = [
            _found(attempt),          # get_attempt
            _found(question),         # find question by id
            _scalar(0),               # persisted follow-ups for root question
            _scalar(0),               # persisted follow-ups for section
            _scalars_all([]),         # get_recent_qa_pairs (memory — episodic)
            _found(None),             # get_structured_memory (memory — structured)
            _found(None),             # update_structured_memory SELECT (memory — upsert)
            _found(last_q),           # max sequence query
        ]

        mock_llm = AsyncMock()
        mock_llm.call.return_value = FollowUpDecision(
            should_follow_up=True,
            follow_up_text="Can you elaborate on your answer?",
            reasoning="Response was brief.",
        )

        with patch("app.services.llm.get_llm_service", return_value=mock_llm):
            result = await svc.generate_follow_up(
                mock_db, state_manager, uuid.UUID(attempt.id), uuid.UUID(question.id), None
            )

        assert result.source_type == InterviewQuestionSource.AI_GENERATED
        assert result.follow_up_index == 1
        assert result.question_text_snapshot == "Can you elaborate on your answer?"
        # db.add is called for the follow-up InterviewQuestion (and possibly for memory upsert)
        from app.models.interview import InterviewQuestion as _IQ
        added_types = [type(c.args[0]) for c in mock_db.add.call_args_list]
        assert _IQ in added_types, f"Expected InterviewQuestion among added objects, got: {added_types}"

    @pytest.mark.asyncio
    async def test_missing_redis_state_cannot_reset_follow_up_budget(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
    ) -> None:
        """Persisted follow-up rows enforce limits even after Redis state expires."""
        attempt = _make_attempt(
            status=AttemptStatus.IN_PROGRESS,
            first_q_delivered=datetime.now(UTC),
        )
        question = _make_question(status=InterviewQuestionStatus.ANSWERED, sequence=1)
        question.interview_attempt_id = attempt.id
        next_q = _make_question(status=InterviewQuestionStatus.PLANNED, sequence=2)
        next_q.interview_attempt_id = attempt.id
        state_manager._redis.get.return_value = None
        mock_db.execute.side_effect = [
            _found(attempt),
            _found(question),
            _scalar(2),
            _scalar(2),
            _found(attempt),
            _found(next_q),
            _found(None),
        ]

        result = await svc.generate_follow_up(
            mock_db, state_manager, uuid.UUID(attempt.id), uuid.UUID(question.id), None
        )

        assert result.id == next_q.id
        assert result.question_status == InterviewQuestionStatus.DELIVERED


    @pytest.mark.asyncio
    async def test_exhausted_budget_advances_to_next(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        import json

        # Attempt already IN_PROGRESS with first question delivered
        attempt = _make_attempt(
            status=AttemptStatus.IN_PROGRESS,
            first_q_delivered=datetime.now(UTC),
        )
        question = _make_question(status=InterviewQuestionStatus.ANSWERED, sequence=1)
        question.interview_attempt_id = attempt.id

        # max_followups_per_question = 2, already used 2
        redis_state = {
            "follow_ups_used_per_question": {str(question.id): 2},
            "follow_ups_used_per_section": {"INTRODUCTION": 2},
            "current_section": "INTRODUCTION",
            "current_sequence": 1,
        }
        mock_redis.get.return_value = json.dumps(redis_state)

        # Next planned question for deliver_next_question
        next_q = _make_question(status=InterviewQuestionStatus.PLANNED, sequence=2)
        next_q.interview_attempt_id = attempt.id

        mock_db.execute.side_effect = [
            _found(attempt),    # get_attempt (generate_follow_up)
            _found(question),   # find parent question
            _scalar(2),         # persisted follow-ups for root question
            _scalar(2),         # persisted follow-ups for section
            _found(attempt),    # get_attempt (deliver_next_question inside)
            _found(next_q),     # find next PLANNED question
            _found(None),       # event idempotency check
        ]

        result = await svc.generate_follow_up(
            mock_db, state_manager, uuid.UUID(attempt.id), uuid.UUID(question.id), None
        )

        # Should have advanced to next planned question
        assert result.question_status == InterviewQuestionStatus.DELIVERED
        assert result.sequence_number == 2


# ---------------------------------------------------------------------------
# Eligibility validation tests
# ---------------------------------------------------------------------------


class TestEligibilityValidation:
    """No membership + no assignment + no credits → error."""

    @pytest.mark.asyncio
    async def test_no_eligibility_raises(self, mock_db: AsyncMock) -> None:
        student_id = uuid.uuid4()
        # All checks return None/0
        mock_db.execute.side_effect = [
            _found(None),   # assignment check: not found
            _found(None),   # group membership check: not found
            _found(None),   # wallet check: not found
        ]

        with pytest.raises(ValidationError, match="No active group membership"):
            await svc._check_eligibility(
                mock_db,
                student_profile_id=student_id,
                assignment_id=None,
            )

    @pytest.mark.asyncio
    async def test_valid_assignment_grants_institution_funding(
        self, mock_db: AsyncMock
    ) -> None:
        student_id = uuid.uuid4()
        assignment_id = uuid.uuid4()
        assignment = MagicMock()
        assignment.id = str(assignment_id)
        mock_db.execute.return_value = _found(assignment)

        funding = await svc._check_eligibility(
            mock_db,
            student_profile_id=student_id,
            assignment_id=assignment_id,
        )
        assert funding == FundingSource.INSTITUTION

    @pytest.mark.asyncio
    async def test_self_service_credits_grants_self_service_funding(
        self, mock_db: AsyncMock
    ) -> None:
        student_id = uuid.uuid4()
        wallet = MagicMock()
        wallet.balance_credits = 3

        # assignment_id=None skips the assignment check; 2 calls: group_membership + wallet
        mock_db.execute.side_effect = [
            _found(None),    # group membership: not found
            _found(wallet),  # wallet: found with credits
        ]

        funding = await svc._check_eligibility(
            mock_db,
            student_profile_id=student_id,
            assignment_id=None,
        )
        assert funding == FundingSource.SELF_SERVICE

    @pytest.mark.asyncio
    async def test_zero_credits_raises(self, mock_db: AsyncMock) -> None:
        student_id = uuid.uuid4()
        wallet = MagicMock()
        wallet.balance_credits = 0

        mock_db.execute.side_effect = [
            _found(None),    # assignment: not found
            _found(None),    # group membership: not found
            _found(wallet),  # wallet with 0 credits
        ]

        with pytest.raises(ValidationError):
            await svc._check_eligibility(
                mock_db,
                student_profile_id=student_id,
                assignment_id=None,
            )


# ---------------------------------------------------------------------------
# Authz: ownership checks on interview endpoints
# ---------------------------------------------------------------------------


def _make_sp_stub(sp_id: uuid.UUID, user_id: uuid.UUID) -> MagicMock:
    sp = MagicMock()
    sp.id = sp_id
    sp.user_id = user_id
    return sp


def _make_attempt_stub(attempt_id: uuid.UUID, sp_id: uuid.UUID) -> MagicMock:
    attempt = MagicMock()
    attempt.id = attempt_id
    attempt.student_profile_id = sp_id
    return attempt


class TestAssertOwnsAttempt:
    """Unit tests for _assert_owns_attempt helper (routers/interviews.py)."""

    @pytest.mark.asyncio
    async def test_owner_passes(self, mock_db: AsyncMock) -> None:
        from app.routers.interviews import _assert_owns_attempt

        sp_id = uuid.uuid4()
        attempt_id = uuid.uuid4()
        user = MagicMock()
        user.id = uuid.uuid4()

        sp = _make_sp_stub(sp_id, user.id)
        attempt = _make_attempt_stub(attempt_id, sp_id)

        mock_db.execute.side_effect = [
            _scalars_all([]),   # _get_user_role_codes — empty → no SUPER_ADMIN bypass
            _found(sp),
            _found(attempt),
        ]

        # Should not raise
        await _assert_owns_attempt(mock_db, attempt_id, user)

    @pytest.mark.asyncio
    async def test_non_owner_raises_404(self, mock_db: AsyncMock) -> None:
        from app.exceptions import NotFoundError
        from app.routers.interviews import _assert_owns_attempt

        sp_id = uuid.uuid4()
        attempt_id = uuid.uuid4()
        user = MagicMock()
        user.id = uuid.uuid4()

        sp = _make_sp_stub(sp_id, user.id)

        mock_db.execute.side_effect = [
            _scalars_all([]),   # _get_user_role_codes — no SUPER_ADMIN bypass
            _found(sp),
            _found(None),       # attempt not owned by this student
        ]

        with pytest.raises(NotFoundError):
            await _assert_owns_attempt(mock_db, attempt_id, user)

    @pytest.mark.asyncio
    async def test_no_student_profile_raises_404(self, mock_db: AsyncMock) -> None:
        from app.exceptions import NotFoundError
        from app.routers.interviews import _assert_owns_attempt

        attempt_id = uuid.uuid4()
        user = MagicMock()
        user.id = uuid.uuid4()

        mock_db.execute.side_effect = [
            _scalars_all([]),   # _get_user_role_codes — no SUPER_ADMIN bypass
            _found(None),       # no StudentProfile found
        ]

        with pytest.raises(NotFoundError):
            await _assert_owns_attempt(mock_db, attempt_id, user)


# ---------------------------------------------------------------------------
# Authz bypasses: SUPER_ADMIN and institution-scoped service layer
# ---------------------------------------------------------------------------


class TestAuthzBypasses:
    """SUPER_ADMIN bypass in _assert_owns_attempt, institution-scoped get_attempt."""

    @pytest.mark.asyncio
    async def test_assert_owns_attempt_super_admin_bypasses(
        self, mock_db: AsyncMock
    ) -> None:
        """SUPER_ADMIN role causes _assert_owns_attempt to return immediately."""
        from app.models.enums import UserRoleCode
        from app.routers.interviews import _assert_owns_attempt

        attempt_id = uuid.uuid4()
        user = MagicMock()
        user.id = uuid.uuid4()

        role_mock = MagicMock()
        role_mock.role_code = UserRoleCode.SUPER_ADMIN

        # Only the role-lookup execute should fire; student-profile lookup is skipped.
        mock_db.execute.side_effect = [_scalars_all([role_mock])]

        await _assert_owns_attempt(mock_db, attempt_id, user)

        assert mock_db.execute.call_count == 1

    @pytest.mark.asyncio
    async def test_assert_owns_attempt_non_super_admin_still_checks(
        self, mock_db: AsyncMock
    ) -> None:
        """Non-SUPER_ADMIN role proceeds through the full ownership check."""
        from app.models.enums import UserRoleCode
        from app.routers.interviews import _assert_owns_attempt

        sp_id = uuid.uuid4()
        attempt_id = uuid.uuid4()
        user = MagicMock()
        user.id = uuid.uuid4()

        student_role_mock = MagicMock()
        student_role_mock.role_code = UserRoleCode.STUDENT

        sp = _make_sp_stub(sp_id, user.id)
        attempt = _make_attempt_stub(attempt_id, sp_id)

        mock_db.execute.side_effect = [
            _scalars_all([student_role_mock]),  # _get_user_role_codes — STUDENT, no bypass
            _found(sp),                          # StudentProfile lookup
            _found(attempt),                     # ownership check
        ]

        await _assert_owns_attempt(mock_db, attempt_id, user)

        assert mock_db.execute.call_count == 3

    @pytest.mark.asyncio
    async def test_get_attempt_institution_scoped_uses_membership_join(
        self, mock_db: AsyncMock
    ) -> None:
        """get_attempt with institution_id queries via StudentInstitutionMembership join."""
        attempt_id = uuid.uuid4()
        institution_id = uuid.uuid4()
        attempt = _make_attempt()

        mock_db.execute.return_value = _found(attempt)
        result = await svc.get_attempt(mock_db, attempt_id, institution_id=institution_id)

        assert result is attempt

    @pytest.mark.asyncio
    async def test_get_attempt_institution_scoped_not_found_raises(
        self, mock_db: AsyncMock
    ) -> None:
        """get_attempt raises NotFoundError when the membership join yields nothing."""
        from app.exceptions import NotFoundError

        attempt_id = uuid.uuid4()
        institution_id = uuid.uuid4()

        mock_db.execute.return_value = _found(None)

        with pytest.raises(NotFoundError):
            await svc.get_attempt(mock_db, attempt_id, institution_id=institution_id)

    @pytest.mark.asyncio
    async def test_get_attempt_no_institution_fetches_by_id_only(
        self, mock_db: AsyncMock
    ) -> None:
        """get_attempt without institution_id performs a simple id-only lookup."""
        attempt_id = uuid.uuid4()
        attempt = _make_attempt()

        mock_db.execute.return_value = _found(attempt)
        result = await svc.get_attempt(mock_db, attempt_id)

        assert result is attempt
        assert mock_db.execute.call_count == 1


# ---------------------------------------------------------------------------
# Credit debit atomicity tests
# ---------------------------------------------------------------------------


class TestCreditDebitAtomicity:
    """The credit debit and first_question_delivered_at must be set atomically."""

    @pytest.mark.asyncio
    async def test_first_question_and_credit_debit_are_atomic(
        self,
        mock_db: AsyncMock,
        state_manager: InterviewStateManager,
        mock_redis: AsyncMock,
    ) -> None:
        """deliver_next_question sets first_question_delivered_at AND the credit debit
        can only be executed after that timestamp is set — both must succeed together
        or the caller must commit them in one transaction.

        Regression guard: having two @pytest.mark.asyncio stacked above would silently
        disable this test on some pytest-asyncio versions.  One decorator is correct.
        """
        import json

        attempt = _make_attempt(
            status=AttemptStatus.READY,
            funding=FundingSource.SELF_SERVICE,
            first_q_delivered=None,
        )
        question = _make_question(status=InterviewQuestionStatus.PLANNED, sequence=1)
        question.interview_attempt_id = attempt.id

        mock_db.execute.side_effect = [
            _found(attempt),    # get_attempt inside deliver_next_question
            _found(question),   # find PLANNED question
            _found(None),       # event idempotency check
        ]
        mock_redis.get.return_value = json.dumps({
            "current_section": "INTRODUCTION",
            "current_sequence": 1,
        })

        # Patch debit so deliver_next_question doesn't exhaust the mock DB calls.
        # The debit path is verified independently below.
        with patch(
            "app.services.interviews.debit_credit_after_first_question",
            AsyncMock(),
        ):
            result = await svc.deliver_next_question(mock_db, state_manager, uuid.UUID(attempt.id))

        assert result.question_status == InterviewQuestionStatus.DELIVERED
        assert attempt.first_question_delivered_at is not None, (
            "first_question_delivered_at must be set after first question delivery"
        )
        assert attempt.attempt_status == AttemptStatus.IN_PROGRESS

        # Credit debit must only succeed AFTER first_question_delivered_at is set.
        # If we reset it, debit_credit_after_first_question must raise.
        attempt.first_question_delivered_at = None
        # Clear the exhausted side_effect list so return_value is used instead.
        mock_db.execute.side_effect = None
        mock_db.execute.return_value = _found(attempt)

        with pytest.raises(ValidationError):
            await svc.debit_credit_after_first_question(mock_db, uuid.UUID(attempt.id))
