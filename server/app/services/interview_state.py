"""Redis-backed interview state manager (P7.6)."""

import json
import logging
import uuid
from typing import Any

logger = logging.getLogger(__name__)

_STATE_TTL_SECONDS = 7200  # 2 hours


def _key(attempt_id: uuid.UUID | str) -> str:
    return f"interview:state:{attempt_id}"


class InterviewStateManager:
    """Manages live interview state in Redis.

    PostgreSQL is the durable source of truth; Redis is the speed layer for
    active-session access. All mutations should also be persisted to the DB
    via context checkpointing (P7.7).
    """

    def __init__(self, redis: Any) -> None:
        self._redis = redis

    async def initialize(self, attempt_id: uuid.UUID | str, plan: dict[str, Any]) -> None:
        """Seed state from the generated interview plan."""
        sections = [s["section_code"] for s in plan.get("sections", [])]
        first_section = sections[0] if sections else "INTRODUCTION"
        total_seconds = plan.get("total_time_seconds", 3600)

        section_time = {
            s["section_code"]: s.get("time_allocation_seconds", 0)
            for s in plan.get("sections", [])
        }

        state: dict[str, Any] = {
            "current_section": first_section,
            "current_sequence": 1,
            "follow_ups_used_per_question": {},
            "follow_ups_used_per_section": {},
            "section_time_remaining": section_time,
            "total_time_remaining": total_seconds,
        }
        await self._redis.setex(
            _key(attempt_id),
            _STATE_TTL_SECONDS,
            json.dumps(state),
        )

    async def get_state(self, attempt_id: uuid.UUID | str) -> dict[str, Any] | None:
        raw = await self._redis.get(_key(attempt_id))
        if raw is None:
            return None
        return json.loads(raw)  # type: ignore[no-any-return]

    async def update_state(self, attempt_id: uuid.UUID | str, mutation: dict[str, Any]) -> None:
        """Merge *mutation* into the existing state dict."""
        state = await self.get_state(attempt_id)
        if state is None:
            state = {}
        state.update(mutation)
        await self._redis.setex(
            _key(attempt_id),
            _STATE_TTL_SECONDS,
            json.dumps(state),
        )

    async def clear(self, attempt_id: uuid.UUID | str) -> None:
        await self._redis.delete(_key(attempt_id))
