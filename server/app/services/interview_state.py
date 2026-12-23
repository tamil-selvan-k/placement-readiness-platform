"""Redis-backed interview state manager (P7.6)."""

import contextlib
import json
import logging
import uuid
from typing import Any

logger = logging.getLogger(__name__)

_STATE_TTL_SECONDS = 7200  # 2 hours

# Atomic read-merge-write via Lua so concurrent updates never clobber each other.
_UPDATE_STATE_LUA = """
local raw = redis.call("GET", KEYS[1])
local state = {}
if raw ~= false then
    state = cjson.decode(raw)
end
local mutation = cjson.decode(ARGV[1])
for k, v in pairs(mutation) do
    state[k] = v
end
redis.call("SETEX", KEYS[1], tonumber(ARGV[2]), cjson.encode(state))
return 1
"""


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
        try:
            await self._redis.setex(
                _key(attempt_id),
                _STATE_TTL_SECONDS,
                json.dumps(state),
            )
        except Exception:  # noqa: BLE001
            logger.warning("Redis unavailable; interview state init skipped for attempt_id=%s", attempt_id)

    async def get_state(self, attempt_id: uuid.UUID | str) -> dict[str, Any] | None:
        try:
            raw = await self._redis.get(_key(attempt_id))
        except Exception:  # noqa: BLE001
            logger.warning("Redis unavailable; returning None for get_state attempt_id=%s", attempt_id)
            return None
        if raw is None:
            return None
        return json.loads(raw)  # type: ignore[no-any-return]

    async def update_state(self, attempt_id: uuid.UUID | str, mutation: dict[str, Any]) -> None:
        """Merge *mutation* into the existing state dict (atomic Lua script)."""
        try:
            await self._redis.eval(
                _UPDATE_STATE_LUA,
                1,
                _key(attempt_id),
                json.dumps(mutation),
                str(_STATE_TTL_SECONDS),
            )
        except Exception:  # noqa: BLE001
            logger.warning("Redis unavailable; update_state skipped for attempt_id=%s", attempt_id)

    async def clear(self, attempt_id: uuid.UUID | str) -> None:
        with contextlib.suppress(Exception):  # noqa: BLE001
            await self._redis.delete(_key(attempt_id))

    # ------------------------------------------------------------------
    # Rolling summary helpers (memory architecture)
    # ------------------------------------------------------------------

    @staticmethod
    def _summary_key(attempt_id: uuid.UUID | str) -> str:
        return f"interview:summary:{attempt_id}"

    async def get_rolling_summary(self, attempt_id: uuid.UUID | str) -> str:
        """Return the rolling interview summary stored in Redis.

        Returns an empty string when Redis is unavailable or no summary exists.
        """
        try:
            raw = await self._redis.get(self._summary_key(attempt_id))
        except Exception:  # noqa: BLE001
            logger.warning(
                "Redis unavailable; returning empty rolling summary for attempt_id=%s",
                attempt_id,
            )
            return ""
        return str(raw) if raw else ""

    async def set_rolling_summary(self, attempt_id: uuid.UUID | str, summary: str) -> None:
        """Persist *summary* under the rolling-summary Redis key with a 24-hour TTL.

        Fails silently when Redis is unavailable so callers never crash.
        """
        _SUMMARY_TTL = 86_400  # 24 hours
        try:
            await self._redis.setex(
                self._summary_key(attempt_id),
                _SUMMARY_TTL,
                summary,
            )
        except Exception:  # noqa: BLE001
            logger.warning(
                "Redis unavailable; rolling summary not persisted for attempt_id=%s",
                attempt_id,
            )
