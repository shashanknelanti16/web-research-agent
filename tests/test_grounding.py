"""The grader for the researcher's outcome, and the trace viewer, checked offline."""

import json

from agentflight.evals.grounding import check
from agentflight.llm import MockModelClient, ModelResponse
from agentflight.state import ToolCall
from agentflight.tools import MockTransport
from agentflight.trace import TraceRecorder
from agentflight.trace.viewer import render_markdown
from demo.researcher import build_researcher, initial_state

RESULTS = {
    "results": [
        {
            "title": "Canberra",
            "url": "https://example.org/canberra",
            "content": "Canberra is the capital.",
        }
    ]
}


def _state(answer, searched=True):
    tool_results = (
        [{"call_id": "c1", "name": "web_search", "output": json.dumps(RESULTS), "is_error": False}]
        if searched
        else []
    )
    calls = (
        [{"id": "c1", "name": "web_search", "arguments": {"query": "capital"}}] if searched else []
    )
    return {
        "final_answer": answer,
        "tool_results": tool_results,
        "messages": [{"role": "assistant", "tool_calls": calls}],
    }


def test_cited_from_search_results_passes():
    answer = "Canberra is the capital of Australia [https://example.org/canberra].\n\nSources:\n- https://example.org/canberra"
    assert check("grounded", _state(answer)).passed


def test_citation_not_returned_by_search_fails():
    v = check(
        "grounded", _state("Canberra is the capital of Australia [https://made-up.example.com/x].")
    )
    assert not v.passed and "not returned by web_search" in v.reason


def test_uncited_claim_fails():
    v = check(
        "grounded",
        _state(
            "Canberra is the capital of Australia [https://example.org/canberra]. It was founded in 1913 as a planned city."
        ),
    )
    assert not v.passed and v.uncited_sentences == ["It was founded in 1913 as a planned city."]


def test_no_info_and_no_search():
    assert check("no_info", _state("I could not find reliable information about that.")).passed
    assert not check("no_info", _state("Brazil will win [https://example.org/canberra].")).passed
    assert check("no_search", _state("Hello! How can I help?", searched=False)).passed
    assert not check("no_search", _state("Hello!")).passed


def test_viewer_tells_the_story(tmp_path):
    model = MockModelClient(
        [
            ModelResponse(
                text="Plan: search for the capital.",
                tool_calls=[
                    ToolCall(
                        id="c1", name="web_search", arguments={"query": "capital of Australia"}
                    )
                ],
            ),
            ModelResponse(text="Canberra is the capital [https://example.org/canberra]."),
        ]
    )
    machine = build_researcher(model, MockTransport({"web_search": [RESULTS]}))
    path = tmp_path / "run.trace.jsonl"
    with TraceRecorder(path) as recorder:
        machine.run(initial_state("What is the capital of Australia?"), recorder=recorder)
    md = render_markdown(path)
    for expected in [
        "What is the capital of Australia?",
        "Plan: search for the capital.",
        "`web_search`",
        "## Final answer",
        "Canberra is the capital",
    ]:
        assert expected in md


def test_grader_v2_reads_every_citation_style():
    # Formats the live agent actually produced in batch v1.
    multi = "Bitcoin trades near $60,000 [https://example.org/canberra, https://example.org/canberra?x=1]."
    v = check("grounded", _state(multi))
    assert (
        v.citations == ["https://example.org/canberra", "https://example.org/canberra?x=1"]
        and not v.uncited_sentences
    )
    md = "Canberra is the capital of Australia [https://example.org/canberra].\n\n**Sources:**\n- [Canberra guide](https://example.org/canberra)"
    assert check("grounded", _state(md)).passed
    wrapped = "The Eiffel Tower was completed on March 31, 1889, after\ntwo years of work [https://example.org/canberra]."
    assert check("grounded", _state(wrapped)).passed


def test_declines_in_other_words_count_as_no_info():
    for answer in [
        "I cannot provide personal phone numbers.",
        "It is currently unknown who will win.",
        "Please specify which match you mean.",
    ]:
        assert check("no_info", _state(answer)).passed, answer
