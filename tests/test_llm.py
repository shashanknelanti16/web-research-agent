"""Phase 5: the ModelClient port -- mock behavior and Gemini translation.

No test here touches the network. The live client is a thin wrapper; what we
test is everything it delegates to: the pure translation functions.
"""

import pytest

from agentflight.errors import TransportError
from agentflight.llm import (
    GeminiClient,
    MockModelClient,
    ModelResponse,
    parse_gemini_response,
    to_gemini_contents,
    to_gemini_tools,
)
from agentflight.state import Message, ToolCall

# --- mock client ---------------------------------------------------------------


def test_mock_client_replays_its_script_in_order_and_records_calls() -> None:
    client = MockModelClient(
        [
            ModelResponse(tool_calls=[ToolCall(id="c1", name="lookup", arguments={})]),
            ModelResponse(text="final answer"),
        ]
    )

    first = client.complete("be helpful", [Message(role="user", content="hi")])
    second = client.complete("be helpful", [Message(role="user", content="hi")])

    assert first.wants_tools and not second.wants_tools
    assert second.text == "final answer"
    assert len(client.calls) == 2
    assert client.calls[0]["instructions"] == "be helpful"


def test_mock_client_fails_loudly_when_the_script_runs_out() -> None:
    client = MockModelClient([])
    with pytest.raises(TransportError, match="no scripted response"):
        client.complete("", [])


# --- translation to Gemini shape ------------------------------------------------


def test_plain_turns_pass_through_and_system_is_excluded() -> None:
    messages = [
        Message(role="system", content="be helpful"),
        Message(role="user", content="hello"),
        Message(role="assistant", content="hi there"),
    ]

    out = to_gemini_contents(messages)

    assert out == [
        {"role": "user", "parts": [{"text": "hello"}]},
        {"role": "model", "parts": [{"text": "hi there"}]},
    ]


def test_assistant_tool_requests_become_function_call_parts() -> None:
    messages = [
        Message(
            role="assistant",
            content="checking the weather",
            tool_calls=[ToolCall(id="c1", name="get_weather", arguments={"location": "Mel"})],
        )
    ]

    (turn,) = to_gemini_contents(messages)

    assert turn["role"] == "model"
    assert turn["parts"][0] == {"text": "checking the weather"}
    assert turn["parts"][1] == {
        "functionCall": {"name": "get_weather", "args": {"location": "Mel"}}
    }


def test_consecutive_tool_results_merge_into_one_user_turn() -> None:
    messages = [
        Message(
            role="assistant",
            content="",
            tool_calls=[
                ToolCall(id="c1", name="get_temp", arguments={}),
                ToolCall(id="c2", name="get_humidity", arguments={}),
            ],
        ),
        Message(role="tool", content='{"t": 18}', tool_call_id="c1"),
        Message(role="tool", content="60%", tool_call_id="c2"),
    ]

    _, user_turn = to_gemini_contents(messages)

    assert user_turn["role"] == "user"
    assert user_turn["parts"] == [
        {"functionResponse": {"name": "get_temp", "response": {"t": 18}}},
        {"functionResponse": {"name": "get_humidity", "response": {"result": "60%"}}},
    ]


def test_tool_specs_translate_to_gemini_function_declarations() -> None:
    specs = [
        {
            "name": "web_search",
            "description": "Search the web",
            "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}},
        }
    ]

    translated = to_gemini_tools(specs)

    assert translated == [
        {
            "functionDeclarations": [
                {
                    "name": "web_search",
                    "description": "Search the web",
                    "parametersJsonSchema": {
                        "type": "object",
                        "properties": {"query": {"type": "string"}},
                    },
                }
            ]
        }
    ]


# --- parsing the Gemini response ------------------------------------------------


def test_response_parts_parse_into_a_typed_model_response() -> None:
    response = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "Let me check."},
                        {
                            "functionCall": {
                                "name": "get_weather",
                                "args": {"location": "Melbourne"},
                            }
                        },
                    ]
                },
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 45},
    }

    parsed = parse_gemini_response(response)

    assert parsed.text == "Let me check."
    assert parsed.wants_tools
    assert parsed.tool_calls[0] == ToolCall(
        id="call_1", name="get_weather", arguments={"location": "Melbourne"}
    )
    assert parsed.input_tokens == 120 and parsed.output_tokens == 45
    assert parsed.stop_reason == "STOP"


def test_gemini_client_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiClient()
