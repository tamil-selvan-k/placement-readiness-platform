"""AgentRunner — agentic LLM loop with tool execution and DB tracking (Phase 10)."""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import httpx
import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai import AgentToolCall, LLMRun
from app.models.enums import AsyncStatus
from app.services.llm import AgentTurn, BaseLLMAdapter, LLMError, _parse_output

logger = logging.getLogger(__name__)

_MAX_AGENT_TURNS = 12


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters_schema: dict[str, Any]
    fn: Callable[..., Awaitable[Any]]

    def to_openai_dict(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema,
            },
        }


class AgentRunner:
    """Multi-turn agentic LLM loop with tool execution and per-turn DB tracking."""

    def __init__(
        self,
        db: AsyncSession,
        adapter: BaseLLMAdapter,
        tools: list[ToolDefinition],
        llm_run_id: str,
        model: str,
        max_tokens: int,
        temperature: float,
        max_turns: int = _MAX_AGENT_TURNS,
    ) -> None:
        self._db = db
        self._adapter = adapter
        self._tools = {t.name: t for t in tools}
        self._tool_defs = [t.to_openai_dict() for t in tools]
        self._llm_run_id = llm_run_id
        self._model = model
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._max_turns = max_turns

    async def _complete_with_tools_retry(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> AgentTurn:
        """Wraps adapter.complete_with_tools with 429 / 5xx backoff (8 attempts)."""
        _MAX_TRIES = 8
        _BASE_DELAY = 5.0
        _MIN_DELAY = 2.0
        for attempt in range(1, _MAX_TRIES + 1):
            try:
                return await self._adapter.complete_with_tools(
                    messages, tools, model, max_tokens, temperature
                )
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in (429, 503, 529) and attempt < _MAX_TRIES:
                    retry_after = exc.response.headers.get("Retry-After")
                    delay = max(
                        float(retry_after) if retry_after else _BASE_DELAY * (2.0 ** (attempt - 1)),
                        _MIN_DELAY,
                    )
                    logger.warning(
                        "AgentRunner: HTTP %d on tool call attempt %d/%d, retrying in %.1fs",
                        status, attempt, _MAX_TRIES, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                logger.error(
                    "AgentRunner: HTTP %d error body: %s",
                    status, exc.response.text[:500],
                )
                raise
        raise LLMError("unreachable")

    async def run[T: BaseModel](self, messages: list[dict[str, Any]], output_model: type[T]) -> T:
        """Run the agent loop until a final answer or max turns exceeded."""
        messages = list(messages)
        all_messages = list(messages)

        for turn in range(self._max_turns):
            agent_turn: AgentTurn = await self._complete_with_tools_retry(
                messages, self._tool_defs, self._model, self._max_tokens, self._temperature
            )

            if agent_turn.tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": agent_turn.content,
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.name,
                                    "arguments": json.dumps(tc.arguments),
                                },
                            }
                            for tc in agent_turn.tool_calls
                        ],
                    }
                )
                all_messages.append(messages[-1])

                for tc in agent_turn.tool_calls:
                    tool_row = AgentToolCall(
                        id=str(uuid.uuid4()),
                        llm_run_id=self._llm_run_id,
                        turn_number=turn,
                        tool_name=tc.name,
                        input_json=tc.arguments,
                        status=AsyncStatus.RUNNING,
                    )
                    self._db.add(tool_row)
                    await self._db.flush()

                    start = time.monotonic()
                    tool_def = self._tools.get(tc.name)
                    output: Any
                    if tool_def is None:
                        output = {"error": f"Unknown tool '{tc.name}'"}
                        tool_row.status = AsyncStatus.FAILED
                        tool_row.error_message = output["error"]
                    else:
                        try:
                            # Filter empty-string keys that some LLMs send for no-arg tools
                            clean_args = {k: v for k, v in tc.arguments.items() if k}
                            output = await tool_def.fn(**clean_args)
                            tool_row.status = AsyncStatus.SUCCEEDED
                        except Exception as exc:
                            output = {"error": str(exc)}
                            tool_row.status = AsyncStatus.FAILED
                            tool_row.error_message = str(exc)
                            logger.warning("Tool %s failed: %s", tc.name, exc)

                    tool_row.latency_ms = int((time.monotonic() - start) * 1000)
                    tool_row.output_json = output
                    await self._db.flush()

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": json.dumps(output),
                        }
                    )
                    all_messages.append(messages[-1])

            else:
                await self._db.execute(
                    sa.update(LLMRun)
                    .where(LLMRun.id == self._llm_run_id)
                    .values(messages_history={"messages": all_messages, "turns": turn + 1})
                )
                await self._db.flush()
                return _parse_output(agent_turn.content or "", output_model)

        await self._db.execute(
            sa.update(LLMRun)
            .where(LLMRun.id == self._llm_run_id)
            .values(
                messages_history={
                    "messages": all_messages,
                    "turns": self._max_turns,
                    "aborted": True,
                }
            )
        )
        await self._db.flush()
        raise LLMError(f"Agent exceeded maximum turns ({self._max_turns})")
