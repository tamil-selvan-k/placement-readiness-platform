"""LLM service: provider abstraction, retry logic, and tracking (Phase 9.1).

Provider: DeepSeek (OpenAI-compatible API) is the primary provider.
Retries: exponential backoff, up to 3 attempts on 5xx / network errors.
Tracking: every call creates LLMRun + LLMCallAttempt rows.
"""

import asyncio
import json
import logging
import time
import uuid
from decimal import Decimal
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.ai import LLMCallAttempt, LLMRun
from app.models.enums import AsyncStatus, LLMOperationType, LLMProvider
from app.services.prompts import get_or_create_template, render_template

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_MAX_RETRIES: int = 3
_BASE_DELAY_SECONDS: float = 1.0

# Approximate DeepSeek pricing (USD per 1M tokens)
_INPUT_PRICE_PER_MILLION: Decimal = Decimal("0.14")
_OUTPUT_PRICE_PER_MILLION: Decimal = Decimal("0.28")


class LLMError(Exception):
    """Raised when an LLM call fails after all retries."""


class LLMService:
    """Provider-agnostic LLM service with retry logic and DB tracking."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def call(
        self,
        db: AsyncSession,
        operation_type: LLMOperationType,
        variables: dict[str, str],
        output_model: type[T],
        *,
        interview_attempt_id: uuid.UUID | None = None,
        student_profile_id: uuid.UUID | None = None,
        job_description_id: uuid.UUID | None = None,
        candidate_response_id: uuid.UUID | None = None,
    ) -> T:
        """Call the LLM, track the run in DB, and return a validated Pydantic model.

        Raises:
            LLMError: if all retry attempts fail.
        """
        template = await get_or_create_template(db, operation_type)
        system_prompt, user_prompt = render_template(template, variables)

        llm_run = LLMRun(
            id=str(uuid.uuid4()),
            prompt_template_id=template.id,
            operation_type=operation_type,
            interview_attempt_id=interview_attempt_id,
            candidate_response_id=candidate_response_id,
            student_profile_id=student_profile_id,
            job_description_id=job_description_id,
            run_status=AsyncStatus.RUNNING,
        )
        db.add(llm_run)
        await db.flush()

        last_error: Exception | None = None

        for attempt_num in range(1, _MAX_RETRIES + 1):
            call_attempt = LLMCallAttempt(
                id=str(uuid.uuid4()),
                llm_run_id=llm_run.id,
                attempt_number=attempt_num,
                provider=LLMProvider.DEEPSEEK,
                model_name=self._settings.LLM_MODEL,
                attempt_status=AsyncStatus.RUNNING,
            )
            db.add(call_attempt)
            await db.flush()

            start_time = time.monotonic()

            try:
                result_text, usage = await self._http_call(system_prompt, user_prompt)
                latency_ms = int((time.monotonic() - start_time) * 1000)

                parsed = self._parse_output(result_text, output_model)

                # Record success
                input_tokens: int = usage.get("prompt_tokens", 0)
                output_tokens: int = usage.get("completion_tokens", 0)
                total_cost = (
                    Decimal(str(input_tokens)) * _INPUT_PRICE_PER_MILLION / Decimal("1000000")
                    + Decimal(str(output_tokens)) * _OUTPUT_PRICE_PER_MILLION / Decimal("1000000")
                )
                call_attempt.attempt_status = AsyncStatus.SUCCEEDED
                call_attempt.input_tokens = input_tokens
                call_attempt.output_tokens = output_tokens
                call_attempt.input_price_per_million = _INPUT_PRICE_PER_MILLION
                call_attempt.output_price_per_million = _OUTPUT_PRICE_PER_MILLION
                call_attempt.total_cost = total_cost
                call_attempt.latency_ms = latency_ms

                llm_run.run_status = AsyncStatus.SUCCEEDED
                await db.commit()

                return parsed

            except httpx.HTTPStatusError as exc:
                latency_ms = int((time.monotonic() - start_time) * 1000)
                last_error = exc
                call_attempt.attempt_status = AsyncStatus.FAILED
                call_attempt.error_code = type(exc).__name__
                call_attempt.error_message = str(exc)
                call_attempt.latency_ms = latency_ms
                await db.flush()

                if exc.response.status_code >= 500 and attempt_num < _MAX_RETRIES:
                    delay = _BASE_DELAY_SECONDS * (2.0 ** (attempt_num - 1))
                    logger.warning(
                        "LLM HTTP %d on attempt %d/%d, retrying in %.1fs",
                        exc.response.status_code,
                        attempt_num,
                        _MAX_RETRIES,
                        delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                break

            except httpx.RequestError as exc:
                latency_ms = int((time.monotonic() - start_time) * 1000)
                last_error = exc
                call_attempt.attempt_status = AsyncStatus.FAILED
                call_attempt.error_code = type(exc).__name__
                call_attempt.error_message = str(exc)
                call_attempt.latency_ms = latency_ms
                await db.flush()

                if attempt_num < _MAX_RETRIES:
                    delay = _BASE_DELAY_SECONDS * (2.0 ** (attempt_num - 1))
                    logger.warning(
                        "LLM network error on attempt %d/%d, retrying in %.1fs: %s",
                        attempt_num,
                        _MAX_RETRIES,
                        delay,
                        exc,
                    )
                    await asyncio.sleep(delay)
                    continue
                break

            except LLMError as exc:
                # Parse/validation failure — do not retry
                latency_ms = int((time.monotonic() - start_time) * 1000)
                last_error = exc
                call_attempt.attempt_status = AsyncStatus.FAILED
                call_attempt.error_code = type(exc).__name__
                call_attempt.error_message = str(exc)
                call_attempt.latency_ms = latency_ms
                await db.flush()
                break

        # All attempts exhausted
        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_code = type(last_error).__name__ if last_error else "UNKNOWN"
        llm_run.error_message = str(last_error) if last_error else "Unknown error"
        await db.commit()

        raise LLMError(
            f"LLM call failed after {_MAX_RETRIES} attempts: {last_error}"
        ) from last_error

    async def _http_call(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> tuple[str, dict[str, Any]]:
        """POST to the LLM API and return (content_text, usage_dict)."""
        payload: dict[str, Any] = {
            "model": self._settings.LLM_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": self._settings.LLM_MAX_TOKENS,
            "temperature": self._settings.LLM_TEMPERATURE,
        }
        headers: dict[str, str] = {
            "Authorization": f"Bearer {self._settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self._settings.LLM_API_BASE_URL}/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            data: dict[str, Any] = response.json()

        content: str = data["choices"][0]["message"]["content"]
        usage: dict[str, Any] = data.get("usage", {})
        return content, usage

    def _parse_output(self, text: str, output_model: type[T]) -> T:
        """Parse JSON from LLM response text and validate against *output_model*."""
        text = text.strip()

        # Strip markdown code fences if present
        if text.startswith("```"):
            lines = text.split("\n")
            inner: list[str] = []
            in_block = False
            for line in lines:
                if line.startswith("```") and not in_block:
                    in_block = True
                    continue
                if line.startswith("```") and in_block:
                    break
                if in_block:
                    inner.append(line)
            text = "\n".join(inner)

        try:
            data: Any = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"Failed to parse LLM response as JSON: {exc}") from exc

        try:
            return output_model.model_validate(data)
        except Exception as exc:
            raise LLMError(f"Failed to validate LLM response schema: {exc}") from exc
