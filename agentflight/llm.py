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
    stop_reason: str | None = None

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


def to_gemini_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate Tool.spec() declarations into Gemini functionDeclarations."""
    return [
        {
            "functionDeclarations": [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parametersJsonSchema": tool["input_schema"],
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
    tool_calls: list[ToolCall] = []
    for idx, part in enumerate(parts):
        if "text" in part and part["text"] is not None:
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
        stop_reason=first.get("finishReason"),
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
        model: str = "gemini-2.5-flash",
        max_tokens: int = 1024,
        api_key: str | None = None,
        post: Any | None = None,
        timeout: float = 30.0,
    ) -> None:
        resolved_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        if not resolved_key:
            raise ValueError("GeminiClient needs GEMINI_API_KEY")
        self._api_key = resolved_key
        self._model = model
        self._max_tokens = max_tokens
        self._timeout = timeout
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
        payload: dict[str, Any] = {
            "contents": to_gemini_contents(messages),
            "generationConfig": {"maxOutputTokens": self._max_tokens},
        }
        if instructions:
            payload["systemInstruction"] = {"parts": [{"text": instructions}]}
        if tools:
            payload["tools"] = to_gemini_tools(tools)

        url = self.ENDPOINT_TEMPLATE.format(model=self._model)
        headers = {"x-goog-api-key": self._api_key, "Content-Type": "application/json"}
        try:
            response = self._post(url, json=payload, headers=headers, timeout=self._timeout)
            response.raise_for_status()
            data = response.json()
        except Exception as exc:  # HTTP/API errors are transient by assumption
            raise TransportError(f"model call failed: {exc}") from exc
        return parse_gemini_response(data)
