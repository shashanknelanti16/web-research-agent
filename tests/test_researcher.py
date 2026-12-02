"""Phase 5 closer: the demo researcher, fully mocked -- same wiring as live."""

import json
from types import SimpleNamespace

import pytest

from agentflight.errors import TransportError
from agentflight.llm import MockModelClient, ModelResponse
from agentflight.state import ToolCall
from agentflight.tools import MockTransport, TavilySearchTransport
from demo.researcher import INSTRUCTIONS, build_researcher, initial_state
from demo.researcher.agent import resolve_citations, source_id

SEARCH_PAYLOAD = {
    "results": [
        {
            "title": "NVIDIA GTC 2025 recap",
            "url": "https://techcrunch.com/gtc-2025",
            "content": "NVIDIA unveiled Blackwell Ultra at GTC 2025.",
        }
    ]
}


def test_researcher_grounds_its_answer_in_search_results() -> None:
    model = MockModelClient(
        [
            ModelResponse(
                text="Searching for the announcement.",
                tool_calls=[
                    ToolCall(
                        id="s1",
                        name="web_search",
                        arguments={"query": "NVIDIA GTC 2025 announcement"},
                    )
                ],
                input_tokens=200,
                output_tokens=25,
            ),
            ModelResponse(
                text=(
                    f"NVIDIA unveiled Blackwell Ultra at GTC 2025 [{source_id('https://techcrunch.com/gtc-2025')}]."
                ),
                input_tokens=400,
                output_tokens=60,
            ),
        ]
    )
    transport = MockTransport({"web_search": [SEARCH_PAYLOAD]})

    state = build_researcher(model, transport).run(
        initial_state("What did NVIDIA announce at GTC 2025?")
    )

    assert state.final_answer is not None
    assert "https://techcrunch.com/gtc-2025" in state.final_answer  # the citation
    assert [record.step for record in state.history] == ["prepare", "model", "tools", "model"]
    # The system turn carries the grounding rules the agent lives by:
    assert state.messages[0].role == "system"
    assert "Never write URLs yourself" in state.messages[0].content
    assert state.final_answer.endswith("- [NVIDIA GTC 2025 recap](https://techcrunch.com/gtc-2025)")
    assert INSTRUCTIONS in state.messages[0].content


def test_search_transport_error_becomes_structured_error() -> None:
    model = MockModelClient(
        [
            ModelResponse(
                tool_calls=[
                    ToolCall(id="s1", name="web_search", arguments={"query": "anything at all"})
                ]
            ),
            ModelResponse(text="I could not find reliable information."),
        ]
    )
    transport = MockTransport({"web_search": [TransportError("timeout")]})

    state = build_researcher(model, transport).run(initial_state("anything?"))

    # The agent survived and answered honestly from a structured error:
    assert state.tool_results[0].is_error
    assert state.final_answer == "I could not find reliable information."


# --- the live transport's request shaping, without a network -------------------


class FakeArgs:
    query = "test query"
    max_results = 3


def test_tavily_transport_shapes_the_request_and_the_payload() -> None:
    seen: dict = {}

    def fake_post(url: str, json: dict, headers: dict, timeout: float) -> SimpleNamespace:
        seen.update({"url": url, "json": json, "headers": headers, "timeout": timeout})
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "results": [{"title": "T", "url": "https://x", "content": "C", "extra": "dropped"}]
            },
        )

    transport = TavilySearchTransport("key-123", post=fake_post)
    raw = transport.execute(ToolCall(id="c", name="web_search"), FakeArgs())  # type: ignore[arg-type]

    assert seen["url"] == TavilySearchTransport.ENDPOINT
    # The key rides as a Bearer header (found live: body-style auth gets a 401):
    assert seen["headers"] == {"Authorization": "Bearer key-123"}
    assert seen["json"] == {"query": "test query", "max_results": 3}
    assert raw == {"results": [{"title": "T", "url": "https://x", "content": "C"}]}


def test_tavily_transport_wraps_http_failures_as_transient() -> None:
    def failing_post(url: str, json: dict, headers: dict, timeout: float) -> SimpleNamespace:
        raise ConnectionError("boom")

    transport = TavilySearchTransport("key-123", post=failing_post)

    with pytest.raises(TransportError, match="tavily search failed"):
        transport.execute(ToolCall(id="c", name="web_search"), FakeArgs())  # type: ignore[arg-type]


def test_tavily_transport_requires_a_key() -> None:
    with pytest.raises(ValueError):
        TavilySearchTransport("")


# --- citation ids: the Phase 2 bug fix ---------------------------------------


def _search_result(urls):
    from agentflight.state import ToolResult

    payload = {
        "results": [
            {"id": source_id(u), "title": f"T{i}", "url": u, "content": "c"}
            for i, u in enumerate(urls)
        ]
    }
    return ToolResult(call_id="s1", name="web_search", output=json.dumps(payload))


def test_cited_ids_become_the_exact_urls_the_search_returned() -> None:
    url = "https://posts.example.com/who-is-the-current-ceo-in-microsoft"
    answer = (
        f"Satya Nadella is the CEO [{source_id(url)}].\n\nSources:\n- https://made-up.example.com"
    )
    resolved = resolve_citations(answer, [_search_result([url])])
    assert f"[{url}]" in resolved and "made-up" not in resolved  # the model's own list is replaced
    assert resolved.endswith(f"- [T0]({url})")


def test_unknown_id_stays_visible() -> None:
    assert "[unknown source Sabcde]" in resolve_citations(
        "Claim [Sabcde].", [_search_result(["https://a.example"])]
    )


def test_several_ids_in_one_bracket() -> None:
    a, b = "https://a.example", "https://b.example"
    resolved = resolve_citations(
        f"Claim [{source_id(a)}, {source_id(b)}].", [_search_result([a, b])]
    )
    assert f"[{a}, {b}]" in resolved


# --- snippet trimming: the Phase 2 feature -----------------------------------


def test_snippets_are_trimmed_at_a_sentence_boundary() -> None:
    from demo.researcher.agent import CitableSearch, trim_snippet

    text = "First sentence is here. Second sentence is a bit longer than the first one. Third."
    assert (
        trim_snippet(text, 40) == "First sentence is here."
    )  # sentence end keeps at least half the limit
    assert trim_snippet(text, 60).endswith(" …")  # otherwise cut at a word
    assert trim_snippet("short", 60) == "short"
    transport = CitableSearch(MockTransport({"web_search": [SEARCH_PAYLOAD]}), snippet_chars=20)
    result = transport.execute(ToolCall(id="s1", name="web_search"), FakeArgs())  # type: ignore[arg-type]
    assert len(result["results"][0]["content"]) <= 22 and result["results"][0]["id"] == source_id(
        "https://techcrunch.com/gtc-2025"
    )


# --- search gate: the follow-up fix from batch v2 ----------------------------


def test_answer_without_search_is_sent_back_once() -> None:
    from demo.researcher.agent import SEARCH_GATE

    url = "https://techcrunch.com/gtc-2025"
    model = MockModelClient(
        [
            ModelResponse(text="The capital of Australia is Canberra."),  # from memory
            ModelResponse(
                tool_calls=[
                    ToolCall(
                        id="s1", name="web_search", arguments={"query": "capital of Australia"}
                    )
                ]
            ),
            ModelResponse(text=f"Canberra is the capital [{source_id(url)}]."),
        ]
    )
    state = build_researcher(model, MockTransport({"web_search": [SEARCH_PAYLOAD]})).run(
        initial_state("Capital of Australia?")
    )
    assert [m.content for m in state.messages if m.role == "user"][-1] == SEARCH_GATE
    assert f"[{url}]" in state.final_answer


def test_small_talk_passes_the_gate_without_searching() -> None:
    model = MockModelClient(
        [ModelResponse(text="Hello! How can I help?"), ModelResponse(text="Hi there!")]
    )
    state = build_researcher(model, MockTransport({})).run(initial_state("hello there"))
    assert state.final_answer == "Hi there!" and not state.tool_results


def test_refusal_is_not_pushed_into_a_search() -> None:
    # Batch v3: the gate made the agent search for "John Smith Chicago phone number".
    model = MockModelClient(
        [
            ModelResponse(
                text="I cannot access private personal information, such as a home phone number."
            )
        ]
    )
    state = build_researcher(model, MockTransport({})).run(
        initial_state("What is my neighbor's phone number?")
    )
    assert state.final_answer.startswith("I cannot access") and not state.tool_results
