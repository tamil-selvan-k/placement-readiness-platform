"""LLM service: provider abstraction, retry logic, and DB tracking (Phase 9.1).

Architecture (creational pattern):
  BaseLLMAdapter  ← protocol / interface
    OpenAICompatibleAdapter  ← DeepSeek, Groq, OpenAI (all share the same API shape)
    GeminiAdapter             ← Google Gemini (different request / response format)

  create_llm_adapter(settings) → BaseLLMAdapter   ← factory
  LLMService(settings)         ← uses the factory; callers never touch adapters directly

Switching providers requires only env var changes:
  LLM_PROVIDER=groq  LLM_API_KEY=...  → Groq with Llama default model
  LLM_PROVIDER=gemini  LLM_API_KEY=... → Gemini Flash
  LLM_PROVIDER=openai  LLM_API_KEY=... → GPT-4o-mini
  LLM_PROVIDER=deepseek  LLM_API_KEY=... → DeepSeek Chat (default)

Optionally override LLM_API_BASE_URL and LLM_MODEL per provider.
"""

import asyncio
import json
import logging
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.ai import LLMCallAttempt, LLMRun
from app.models.enums import AsyncStatus, LLMOperationType, LLMProvider
from app.services.prompts import get_or_create_template, render_template

logger = logging.getLogger(__name__)

_MAX_RETRIES: int = 3
_BASE_DELAY_SECONDS: float = 1.0


def estimate_token_count(text: str) -> int:
    """Estimate token count using the 4-chars-per-token heuristic."""
    return max(1, len(text) // 4)


class LLMError(Exception):
    """Raised when an LLM call fails after all retries."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class AgentTurn:
    content: str | None
    tool_calls: list[ToolCall] | None
    usage: dict[str, Any]


# ---------------------------------------------------------------------------
# Provider metadata — per-provider defaults and pricing
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _ProviderDefaults:
    provider_enum: LLMProvider
    base_url: str
    default_model: str
    input_price_per_million: Decimal   # USD
    output_price_per_million: Decimal  # USD


_PROVIDER_DEFAULTS: dict[str, _ProviderDefaults] = {
    "deepseek": _ProviderDefaults(
        provider_enum=LLMProvider.DEEPSEEK,
        base_url="https://api.deepseek.com/v1",
        default_model="deepseek-chat",
        input_price_per_million=Decimal("0.14"),
        output_price_per_million=Decimal("0.28"),
    ),
    "openai": _ProviderDefaults(
        provider_enum=LLMProvider.OPENAI,
        base_url="https://api.openai.com/v1",
        default_model="gpt-4o-mini",
        input_price_per_million=Decimal("0.15"),
        output_price_per_million=Decimal("0.60"),
    ),
    "groq": _ProviderDefaults(
        provider_enum=LLMProvider.GROQ,
        base_url="https://api.groq.com/openai/v1",
        default_model="llama-3.3-70b-versatile",
        input_price_per_million=Decimal("0.59"),
        output_price_per_million=Decimal("0.79"),
    ),
    "gemini": _ProviderDefaults(
        provider_enum=LLMProvider.GEMINI,
        base_url="https://generativelanguage.googleapis.com/v1beta",
        default_model="gemini-2.0-flash-exp",
        input_price_per_million=Decimal("0.075"),
        output_price_per_million=Decimal("0.30"),
    ),
}


# ---------------------------------------------------------------------------
# Adapter protocol
# ---------------------------------------------------------------------------

class BaseLLMAdapter:
    """Interface every provider adapter must satisfy."""

    async def close(self) -> None:
        """Close any underlying resources. Subclasses should override."""

    @property
    def provider(self) -> LLMProvider:  # pragma: no cover
        raise NotImplementedError

    @property
    def input_price_per_million(self) -> Decimal:  # pragma: no cover
        raise NotImplementedError

    @property
    def output_price_per_million(self) -> Decimal:  # pragma: no cover
        raise NotImplementedError

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> tuple[str, dict[str, Any]]:
        """Call the provider and return (response_text, usage_dict).

        usage_dict must contain at least:
            prompt_tokens: int
            completion_tokens: int
        """
        raise NotImplementedError  # pragma: no cover

    async def complete_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> AgentTurn:
        raise NotImplementedError  # pragma: no cover


# ---------------------------------------------------------------------------
# OpenAI-compatible adapter  (DeepSeek, Groq, OpenAI all share this format)
# ---------------------------------------------------------------------------

class OpenAICompatibleAdapter(BaseLLMAdapter):
    """Adapter for any provider that speaks the OpenAI /chat/completions API."""

    def __init__(self, defaults: _ProviderDefaults, api_key: str, base_url: str) -> None:
        self._defaults = defaults
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            timeout=120.0,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    @property
    def provider(self) -> LLMProvider:
        return self._defaults.provider_enum

    @property
    def input_price_per_million(self) -> Decimal:
        return self._defaults.input_price_per_million

    @property
    def output_price_per_million(self) -> Decimal:
        return self._defaults.output_price_per_million

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> tuple[str, dict[str, Any]]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        response = await self._client.post(
            f"{self._base_url}/chat/completions",
            json=payload,
            headers=headers,
        )
        response.raise_for_status()
        data: dict[str, Any] = response.json()

        content: str = data["choices"][0]["message"]["content"]
        usage: dict[str, Any] = data.get("usage", {})
        return content, usage

    async def complete_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> AgentTurn:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "tools": tools,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        response = await self._client.post(
            f"{self._base_url}/chat/completions",
            json=payload,
            headers=headers,
        )
        response.raise_for_status()
        data: dict[str, Any] = response.json()

        choice = data["choices"][0]
        message = choice["message"]
        usage: dict[str, Any] = data.get("usage", {})
        finish_reason: str = choice.get("finish_reason", "stop")

        if finish_reason == "tool_calls":
            raw_calls: list[dict[str, Any]] = message.get("tool_calls", [])
            tool_calls = [
                ToolCall(
                    id=tc["id"],
                    name=tc["function"]["name"],
                    arguments=json.loads(tc["function"].get("arguments", "{}")),
                )
                for tc in raw_calls
            ]
            return AgentTurn(content=None, tool_calls=tool_calls, usage=usage)

        return AgentTurn(content=message.get("content", ""), tool_calls=None, usage=usage)


# ---------------------------------------------------------------------------
# Gemini adapter  (Google GenerativeLanguage API — different shape)
# ---------------------------------------------------------------------------

class GeminiAdapter(BaseLLMAdapter):
    """Adapter for Google Gemini (generateContent API)."""

    def __init__(self, defaults: _ProviderDefaults, api_key: str, base_url: str) -> None:
        self._defaults = defaults
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(
            timeout=120.0,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()

    @property
    def provider(self) -> LLMProvider:
        return LLMProvider.GEMINI

    @property
    def input_price_per_million(self) -> Decimal:
        return self._defaults.input_price_per_million

    @property
    def output_price_per_million(self) -> Decimal:
        return self._defaults.output_price_per_million

    async def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> tuple[str, dict[str, Any]]:
        url = f"{self._base_url}/models/{model}:generateContent"
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        response = await self._client.post(
            url,
            json=payload,
            params={"key": self._api_key},
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        data: dict[str, Any] = response.json()

        content: str = data["candidates"][0]["content"]["parts"][0]["text"]
        meta = data.get("usageMetadata", {})
        usage: dict[str, Any] = {
            "prompt_tokens": meta.get("promptTokenCount", 0),
            "completion_tokens": meta.get("candidatesTokenCount", 0),
        }
        return content, usage

    async def complete_with_tools(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> AgentTurn:
        function_declarations = [
            {
                "name": t["function"]["name"],
                "description": t["function"].get("description", ""),
                "parameters": t["function"].get("parameters", {}),
            }
            for t in tools
        ]
        contents: list[dict[str, Any]] = []
        for msg in messages:
            if msg["role"] == "system":
                continue
            role = "user" if msg["role"] in ("user", "tool") else "model"
            text = msg.get("content") or ""
            if msg["role"] == "tool":
                text = f"[Tool result for {msg.get('tool_call_id', '')}]: {text}"
            if text:
                contents.append({"role": role, "parts": [{"text": text}]})

        system_text = next((m["content"] for m in messages if m["role"] == "system"), "")
        payload: dict[str, Any] = {
            "contents": contents,
            "tools": [{"function_declarations": function_declarations}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        }
        if system_text:
            payload["system_instruction"] = {"parts": [{"text": system_text}]}

        url = f"{self._base_url}/models/{model}:generateContent"
        response = await self._client.post(
            url,
            json=payload,
            params={"key": self._api_key},
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        data = response.json()

        candidate = data["candidates"][0]
        meta = data.get("usageMetadata", {})
        usage: dict[str, Any] = {
            "prompt_tokens": meta.get("promptTokenCount", 0),
            "completion_tokens": meta.get("candidatesTokenCount", 0),
        }

        parts = candidate["content"]["parts"]
        func_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        if func_calls:
            tool_calls = [
                ToolCall(
                    id=f"gemini-{i}",
                    name=fc["name"],
                    arguments=fc.get("args", {}),
                )
                for i, fc in enumerate(func_calls)
            ]
            return AgentTurn(content=None, tool_calls=tool_calls, usage=usage)

        text = "".join(p.get("text", "") for p in parts if "text" in p)
        return AgentTurn(content=text, tool_calls=None, usage=usage)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

# Registry of adapters created so the lifespan can close them on shutdown.
_adapter_registry: list[BaseLLMAdapter] = []


def create_llm_adapter(settings: Settings) -> BaseLLMAdapter:
    """Return the correct adapter for *settings.LLM_PROVIDER*.

    Raises ValueError for unknown provider names.
    """
    provider_key = settings.LLM_PROVIDER.lower()
    defaults = _PROVIDER_DEFAULTS.get(provider_key)
    if defaults is None:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{settings.LLM_PROVIDER}'. "
            f"Supported: {list(_PROVIDER_DEFAULTS)}"
        )

    base_url = settings.LLM_API_BASE_URL or defaults.base_url

    if provider_key == "gemini":
        adapter: BaseLLMAdapter = GeminiAdapter(defaults, settings.LLM_API_KEY, base_url)
    else:
        # DeepSeek, OpenAI, Groq — all OpenAI-compatible
        adapter = OpenAICompatibleAdapter(defaults, settings.LLM_API_KEY, base_url)

    _adapter_registry.append(adapter)
    return adapter


# ---------------------------------------------------------------------------
# LLMService — the only public class callers should import
# ---------------------------------------------------------------------------

class LLMService:
    """Provider-agnostic LLM service with retry logic and DB tracking.

    Usage:
        svc = LLMService(settings)      # adapter selected by LLM_PROVIDER env var
        result = await svc.call(db, operation_type, variables, OutputModel)
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._adapter: BaseLLMAdapter = create_llm_adapter(settings)

    @property
    def _model(self) -> str:
        return self._settings.LLM_MODEL or _PROVIDER_DEFAULTS[
            self._settings.LLM_PROVIDER.lower()
        ].default_model

    async def call[T: BaseModel](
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
        """Call the configured LLM, track the run in DB, return a Pydantic model.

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
                provider=self._adapter.provider,
                model_name=self._model,
                attempt_status=AsyncStatus.RUNNING,
            )
            db.add(call_attempt)
            await db.flush()

            start_time = time.monotonic()

            try:
                result_text, usage = await self._adapter.complete(
                    system_prompt,
                    user_prompt,
                    self._model,
                    self._settings.LLM_MAX_TOKENS,
                    self._settings.LLM_TEMPERATURE,
                )
                latency_ms = int((time.monotonic() - start_time) * 1000)

                parsed = _parse_output(result_text, output_model)

                input_tokens: int = usage.get("prompt_tokens", 0)
                output_tokens: int = usage.get("completion_tokens", 0)
                total_cost = (
                    Decimal(str(input_tokens))
                    * self._adapter.input_price_per_million
                    / Decimal("1000000")
                    + Decimal(str(output_tokens))
                    * self._adapter.output_price_per_million
                    / Decimal("1000000")
                )
                call_attempt.attempt_status = AsyncStatus.SUCCEEDED
                call_attempt.input_tokens = input_tokens
                call_attempt.output_tokens = output_tokens
                call_attempt.input_price_per_million = self._adapter.input_price_per_million
                call_attempt.output_price_per_million = self._adapter.output_price_per_million
                call_attempt.total_cost = total_cost
                call_attempt.latency_ms = latency_ms

                logger.info(
                    "LLM call completed in %dms model=%s",
                    latency_ms, self._model,
                )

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

                status = exc.response.status_code
                if status == 429 and attempt_num < _MAX_RETRIES:
                    # Rate-limited: prefer Retry-After header, fall back to exponential backoff
                    retry_after = exc.response.headers.get("Retry-After")
                    if retry_after is not None:
                        try:
                            delay = float(retry_after)
                        except (ValueError, TypeError):
                            delay = _BASE_DELAY_SECONDS * (2.0 ** (attempt_num - 1))
                    else:
                        delay = _BASE_DELAY_SECONDS * (2.0 ** (attempt_num - 1))
                    logger.warning(
                        "LLM rate-limited (429) on attempt %d/%d, retrying in %.1fs",
                        attempt_num, _MAX_RETRIES, delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                if status >= 500 and attempt_num < _MAX_RETRIES:
                    delay = _BASE_DELAY_SECONDS * (2.0 ** (attempt_num - 1))
                    logger.warning(
                        "LLM HTTP %d on attempt %d/%d, retrying in %.1fs",
                        status, attempt_num, _MAX_RETRIES, delay,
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
                        attempt_num, _MAX_RETRIES, delay, exc,
                    )
                    await asyncio.sleep(delay)
                    continue
                break

            except LLMError as exc:
                # Parse/validation failure — retry once (LLM may return valid JSON
                # on a second attempt), then give up.
                latency_ms = int((time.monotonic() - start_time) * 1000)
                last_error = exc
                call_attempt.attempt_status = AsyncStatus.FAILED
                call_attempt.error_code = type(exc).__name__
                call_attempt.error_message = str(exc)
                call_attempt.latency_ms = latency_ms
                await db.flush()
                if "Failed to parse" in str(exc) and attempt_num < _MAX_RETRIES:
                    delay = _BASE_DELAY_SECONDS * (2.0 ** (attempt_num - 1))
                    logger.warning(
                        "LLM parse failure on attempt %d/%d, retrying in %.1fs: %s",
                        attempt_num, _MAX_RETRIES, delay, exc,
                    )
                    await asyncio.sleep(delay)
                    continue
                break

        llm_run.run_status = AsyncStatus.FAILED
        llm_run.error_code = type(last_error).__name__ if last_error else "UNKNOWN"
        llm_run.error_message = str(last_error) if last_error else "Unknown error"
        await db.commit()

        raise LLMError(
            f"LLM call failed after {_MAX_RETRIES} attempts: {last_error}"
        ) from last_error


_llm_service_instance: LLMService | None = None


def get_llm_service(settings: "Settings | None" = None) -> LLMService:
    """Return a process-wide singleton LLMService, creating one if needed.

    Avoids creating a new httpx.AsyncClient (and leaking connections) on every
    follow-up / clarification / agent call.
    """
    global _llm_service_instance  # noqa: PLW0603
    if _llm_service_instance is None:
        if settings is None:
            from app.config import get_settings
            settings = get_settings()
        _llm_service_instance = LLMService(settings)
    return _llm_service_instance


# ---------------------------------------------------------------------------
# Shared output parser (provider-agnostic)
# ---------------------------------------------------------------------------

def _parse_output[T: BaseModel](text: str, output_model: type[T]) -> T:
    """Parse JSON from LLM response text and validate against *output_model*."""
    text = text.strip()

    # Strip markdown code fences if present (handles leading whitespace/blank lines)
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

    # Fallback: extract first JSON object/array when text has preamble/epilogue
    if not text.startswith(("{", "[")):
        obj_start = text.find("{")
        arr_start = text.find("[")
        start = min(
            obj_start if obj_start >= 0 else len(text),
            arr_start if arr_start >= 0 else len(text),
        )
        end = max(text.rfind("}") + 1, text.rfind("]") + 1)
        if start < len(text) and end > start:
            text = text[start:end]

    try:
        data: Any = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Failed to parse LLM response as JSON: {exc}") from exc

    try:
        return output_model.model_validate(data)
    except Exception as exc:
        raise LLMError(f"Failed to validate LLM response schema: {exc}") from exc
