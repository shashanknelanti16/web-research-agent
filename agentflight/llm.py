"""The ModelClient port: the one door through which any LLM enters the system.

Same idea as ToolTransport, applied to the model itself: the runtime speaks
one small interface, and whether the words come from the Gemini API or a
scripted mock is dependency injection, not a code path. The mock ships in the
package because the fully-mocked test suite is a design requirement, not a
testing shortcut.

Every completion comes back as a typed ModelResponse: the text (if any), the
tool calls (if any), and the token usage -- which the trace records and the
system-metrics eval dimension will read.
"""

import json
import os
import random
import re
import threading
import time
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from agentflight.errors import TransportError
from agentflight.state import Message, ToolCall


class ModelResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    cached_tokens: int = 0
    stop_reason: str | None = None
    model: str | None = None
    reasoning: list[str] = Field(default_factory=list)  # thought summaries, for the trace
    raw_content: dict[str, Any] | None = None  # replayed unchanged next turn
    api_ms: float = 0.0  # the successful request only
    waited_ms: float = 0.0  # rate limiter, failed attempts and back-off before it
    retries: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def wants_tools(self) -> bool:
        return bool(self.tool_calls)


class ModelClient(Protocol):
    """Anything that can turn a conversation into a ModelResponse."""

    def complete(
        self,
        instructions: str,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelResponse: ...


class MockModelClient:
    """Scripted model: returns queued responses in order, records every call.

    Deterministic by design -- an eval or test that uses it will produce the
    same trajectory every time, which is what makes trajectory assertions
    possible at all.
    """

    def __init__(self, responses: list[ModelResponse]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def complete(
        self,
        instructions: str,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelResponse:
        self.calls.append(
            {"instructions": instructions, "messages": list(messages), "tools": tools or []}
        )
        if not self._responses:
            raise TransportError("mock model has no scripted response left")
        return self._responses.pop(0)


# --- Gemini -------------------------------------------------------------------


def _tool_response_payload(content: str) -> dict[str, Any]:
    """Gemini functionResponse.response must be a JSON object."""
    if content.startswith("ERROR:"):
        return {"error": content[len("ERROR:") :].strip()}
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return {"result": content}
    return parsed if isinstance(parsed, dict) else {"result": parsed}


def to_gemini_contents(messages: list[Message]) -> list[dict[str, Any]]:
    """Our provider-neutral conversation, in the shape the Gemini API wants.

    - assistant turns become role="model" with text and/or functionCall parts;
    - tool turns become functionResponse parts inside a user turn, and
      consecutive tool turns merge into ONE user turn;
    - the system prompt is NOT in this list -- Gemini takes systemInstruction.
    """
    out: list[dict[str, Any]] = []
    call_names: dict[str, str] = {}
    for message in messages:
        if message.role == "system":
            continue  # carried via systemInstruction
        if message.role == "assistant" and message.raw:
            for call in message.tool_calls:
                call_names[call.id] = call.name
            out.append(message.raw)
            continue
        if message.role == "tool":
            name = call_names.get(message.tool_call_id or "", "tool")
            part = {
                "functionResponse": {
                    "name": name,
                    "response": _tool_response_payload(message.content),
                }
            }
            if out and out[-1]["role"] == "user" and "functionResponse" in out[-1]["parts"][0]:
                out[-1]["parts"].append(part)
            else:
                out.append({"role": "user", "parts": [part]})
            continue
        if message.role == "assistant":
            parts: list[dict[str, Any]] = []
            if message.content:
                parts.append({"text": message.content})
            for call in message.tool_calls:
                call_names[call.id] = call.name
                parts.append({"functionCall": {"name": call.name, "args": call.arguments}})
            out.append({"role": "model", "parts": parts})
            continue
        out.append({"role": "user", "parts": [{"text": message.content}]})
    return out


def _plain_schema(schema: Any) -> Any:
    """Pydantic adds 'title' and 'additionalProperties'; the validation gate enforces those
    locally, so the model only needs types, descriptions and required fields."""
    if isinstance(schema, dict):
        return {
            k: _plain_schema(v)
            for k, v in schema.items()
            if k not in ("title", "additionalProperties")
        }
    if isinstance(schema, list):
        return [_plain_schema(v) for v in schema]
    return schema


def to_gemini_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate Tool.spec() declarations into Gemini functionDeclarations."""
    return [
        {
            "functionDeclarations": [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parametersJsonSchema": _plain_schema(tool["input_schema"]),
                }
                for tool in tools
            ]
        }
    ]


def parse_gemini_response(data: dict[str, Any]) -> ModelResponse:
    """The Gemini REST response payload, back into our typed ModelResponse."""
    candidates = data.get("candidates") or []
    first = candidates[0] if candidates else {}
    parts = (first.get("content") or {}).get("parts") or []

    text_parts: list[str] = []
    reasoning: list[str] = []
    tool_calls: list[ToolCall] = []
    for idx, part in enumerate(parts):
        if part.get("thought") and part.get("text"):
            reasoning.append(part["text"])
        elif "text" in part and part["text"] is not None:
            text_parts.append(part["text"])
        elif "functionCall" in part:
            fc = part["functionCall"]
            call_id = fc.get("id") or f"call_{idx}"
            tool_calls.append(
                ToolCall(
                    id=call_id,
                    name=fc["name"],
                    arguments=dict(fc.get("args") or {}),
                )
            )

    usage = data.get("usageMetadata") or {}
    return ModelResponse(
        text="\n".join(text_parts) or None,
        tool_calls=tool_calls,
        input_tokens=int(usage.get("promptTokenCount", 0)),
        output_tokens=int(usage.get("candidatesTokenCount", 0)),
        thinking_tokens=int(usage.get("thoughtsTokenCount", 0)),
        cached_tokens=int(usage.get("cachedContentTokenCount", 0)),
        stop_reason=first.get("finishReason"),
        model=data.get("modelVersion"),
        reasoning=reasoning,
        raw_content=first.get("content") if parts else None,
    )


class GeminiClient:
    """The live door: thin wrapper over the Gemini generateContent REST API.

    Deliberately does nothing clever -- translation in, translation out. All
    behavior (retries, gates, routing) lives in the runtime where it is
    testable without a network.
    """

    ENDPOINT_TEMPLATE = (
        "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    )

    def __init__(
        self,
        model: str = "gemini-3.5-flash-lite",
        max_tokens: int = 16000,
        api_key: str | None = None,
        post: Any | None = None,
        timeout: float = 180.0,
        thinking_level: str | None = "medium",
    ) -> None:
        resolved_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        if not resolved_key:
            raise ValueError("GeminiClient needs GEMINI_API_KEY")
        self._api_key = resolved_key
        self._model = model
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._thinking_level = thinking_level
        if post is None:
            import httpx  # lazy: only the live path needs it

            post = httpx.post
        self._post = post

    def complete(
        self,
        instructions: str,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelResponse:
        generation: dict[str, Any] = {"maxOutputTokens": self._max_tokens}
        if self._thinking_level:
            generation["thinkingConfig"] = {
                "thinkingLevel": self._thinking_level.upper(),
                "includeThoughts": True,
            }
        payload: dict[str, Any] = {
            "contents": to_gemini_contents(messages),
            "generationConfig": generation,
        }
        if instructions:
            payload["systemInstruction"] = {"parts": [{"text": instructions}]}
        if tools:
            payload["tools"] = to_gemini_tools(tools)

        url = self.ENDPOINT_TEMPLATE.format(model=self._model)
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}
        try:
            response = self._post(url, json=payload, headers=headers, timeout=self._timeout)
        except Exception as exc:  # network failure: no HTTP status to diagnose
            raise TransportError(f"model call failed: {exc}") from exc
        if response.status_code >= 400:
            try:
                body = response.json()
            except ValueError:
                body = {"error": {"message": response.text[:500]}}
            raise ModelHTTPError(response.status_code, body)
        return parse_gemini_response(response.json())


# --- errors and retries ---------------------------------------------------------


class ModelHTTPError(TransportError):
    """The API answered with an error status. Keeps the status and body, because the
    right reaction depends on them: 429 and 5xx are retryable, other 4xx are not."""

    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status = status
        self.body = body
        error = body.get("error", {}) if isinstance(body, dict) else {}
        message = error.get("message", "") if isinstance(error, dict) else str(error)
        super().__init__(f"HTTP {status}: {message[:300]}")

    def _details(self) -> list[dict[str, Any]]:
        error = self.body.get("error", {}) if isinstance(self.body, dict) else {}
        details = error.get("details", []) if isinstance(error, dict) else []
        return [d for d in details if isinstance(d, dict)]

    @property
    def retry_delay(self) -> float | None:
        for detail in self._details():
            if str(detail.get("@type", "")).endswith("RetryInfo"):
                match = re.match(r"([\d.]+)s", str(detail.get("retryDelay", "")))
                if match:
                    return float(match.group(1))
        return None

    @property
    def daily_quota(self) -> bool:
        for detail in self._details():
            if str(detail.get("@type", "")).endswith("QuotaFailure"):
                if any("PerDay" in str(v.get("quotaId", "")) for v in detail.get("violations", [])):
                    return True
        return False


class DailyQuotaExhausted(TransportError):
    """Retrying cannot help until the free tier's daily quota resets."""


class RateLimiter:
    """Hands out request slots at least 60/rpm seconds apart, across all threads."""

    def __init__(self, requests_per_minute: float) -> None:
        self.interval = 60.0 / requests_per_minute if requests_per_minute > 0 else 0.0
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> float:
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            self._next = start + self.interval
        if start > now:
            time.sleep(start - now)
        return (start - now) * 1000


class RetryingModelClient:
    """Wraps any ModelClient with a shared rate limiter and retries. Every wait and retry
    is reported on the ModelResponse, so the trace shows it."""

    def __init__(
        self, inner: ModelClient, requests_per_minute: float = 10.0, max_attempts: int = 6
    ) -> None:
        self._inner = inner
        self._limiter = RateLimiter(requests_per_minute)
        self._max_attempts = max_attempts

    def complete(
        self,
        instructions: str,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
    ) -> ModelResponse:
        waited_ms = 0.0
        retries: list[dict[str, Any]] = []
        for attempt in range(1, self._max_attempts + 1):
            waited_ms += self._limiter.wait()
            started = time.perf_counter()
            try:
                response = self._inner.complete(instructions, messages, tools)
            except ModelHTTPError as exc:
                if exc.status == 429 and exc.daily_quota:
                    raise DailyQuotaExhausted(
                        "free-tier daily quota used up; resets at midnight Pacific"
                    ) from exc
                if exc.status != 429 and exc.status < 500:
                    raise  # a bad request stays bad: no retry
                error, wait = (
                    exc,
                    (exc.retry_delay or min(2.0**attempt, 60.0)) + random.uniform(0, 1),
                )
            except TransportError as exc:
                error, wait = exc, min(2.0**attempt, 60.0) + random.uniform(0, 1)
            else:
                response.api_ms = round((time.perf_counter() - started) * 1000, 1)
                response.waited_ms = round(waited_ms, 1)
                response.retries = retries
                return response
            waited_ms += (time.perf_counter() - started) * 1000
            if attempt == self._max_attempts:
                raise error
            retries.append(
                {"attempt": attempt, "error": str(error)[:500], "wait_s": round(wait, 1)}
            )
            time.sleep(wait)
            waited_ms += wait * 1000
        raise AssertionError("unreachable")
