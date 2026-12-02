"""The grounded web researcher, assembled from runtime parts.

Nothing here is new machinery -- that is the point of the demo. A tool
declaration, an instruction block, and the same machine/steps/router the
tests have exercised all along. The only choice that makes it a RESEARCHER
is the instructions: answers must be grounded, every claim tied to a source
the reader can follow, and honesty required when the evidence is not there.
"""

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel, Field

from agentflight.llm import ModelClient
from agentflight.machine import StateMachine
from agentflight.memory import FullHistory
from agentflight.state import AgentState, ToolCall
from agentflight.steps import ModelCallStep, PrepareStep, ToolExecStep, react_router
from agentflight.tools import Tool, ToolExecutor, ToolRegistry, ToolTransport

INSTRUCTIONS = (
    "You are a careful research agent. Use the web_search tool to find "
    "current information before answering.\n"
    "Rules:\n"
    "1. Before your first web_search call, state a brief 'Plan:' (1-2 sentences) "
    "explaining what you will search for.\n"
    "2. Ground every claim: each search result has an id like S3f9a1. Right after each "
    "factual statement, cite the id of the result it came from in square brackets, like "
    "[S3f9a1] (several: [S3f9a1, S0b2c4]). Never write URLs yourself: the system turns "
    "ids into links.\n"
    "3. Prefer recent, trustworthy sources; ignore clickbait.\n"
    "4. If the search results do not answer the question, say plainly that "
    "you could not find reliable information -- never invent an answer.\n"
    "5. Keep the final answer short: a few sentences. Do not write a Sources list; "
    "it is added for you from the ids you cite."
)


class SearchArgs(BaseModel):
    query: str = Field(min_length=3, description="The web search query.")
    max_results: int = Field(default=5, ge=1, le=10)


class SearchResult(BaseModel):
    id: str = ""
    title: str
    url: str
    content: str


class SearchResults(BaseModel):
    results: list[SearchResult]


web_search = Tool(
    name="web_search",
    description=(
        "Search the web for current information. Returns a list of results "
        "with title, url, and a content snippet."
    ),
    input_model=SearchArgs,
    output_model=SearchResults,
)


def source_id(url: str) -> str:
    """A short, stable id per URL, so the model cites S3f9a1 instead of retyping a link.
    Hash-based, so it needs no per-run counter and is safe across parallel runs."""
    return "S" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:5]


def trim_snippet(text: str, limit: int) -> str:
    """Cut to at most `limit` characters, at a sentence or word boundary when possible."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end >= limit // 2:
        return cut[: end + 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut) + " …"


class CitableSearch:
    """Wraps the search transport: gives every result an id the model can cite and,
    when `snippet_chars` is set, trims each result's text (Phase 2 feature: each search
    added about 1,500 tokens that were re-sent on every later model call)."""

    def __init__(self, inner: Any, snippet_chars: int | None = None) -> None:
        self._inner = inner
        self._snippet_chars = snippet_chars

    def execute(self, call: ToolCall, args: BaseModel) -> Any:
        raw = self._inner.execute(call, args)
        if isinstance(raw, str):
            raw = json.loads(raw)
        results = []
        for r in raw.get("results", []):
            if not r.get("url"):
                continue
            item = {"id": source_id(r["url"]), **r}
            if self._snippet_chars:
                item["content"] = trim_snippet(item.get("content", ""), self._snippet_chars)
            results.append(item)
        return {"results": results}


_ID_GROUP = re.compile(r"\[\s*(S[0-9a-f]{5}(?:\s*,\s*S[0-9a-f]{5})*)\s*\]")
_SOURCES_HEADING = re.compile(r"^\s*[*#_]*\s*(sources|references)\b", re.IGNORECASE | re.MULTILINE)


def resolve_citations(answer: str, tool_results: list) -> str:
    """Swap cited ids for the exact URLs the search returned and build the Sources list
    from them. An id the search never returned stays visibly unresolved."""
    known: dict[str, tuple[str, str]] = {}
    for result in tool_results:
        if result.name != "web_search" or result.is_error:
            continue
        try:
            payload = json.loads(result.output)
        except ValueError:
            continue
        for item in payload.get("results", []):
            if item.get("id") and item.get("url"):
                known[item["id"]] = (item["url"], item.get("title") or item["url"])

    match = _SOURCES_HEADING.search(answer)
    body = answer[: match.start()].rstrip() if match else answer
    cited: list[str] = []

    def swap(m: re.Match) -> str:
        parts = []
        for sid in re.findall(r"S[0-9a-f]{5}", m.group(1)):
            if sid in known:
                parts.append(known[sid][0])
                if sid not in cited:
                    cited.append(sid)
            else:
                parts.append(f"unknown source {sid}")
        return "[" + ", ".join(parts) + "]"

    body = _ID_GROUP.sub(swap, body)
    if cited:
        body += "\n\nSources:\n" + "\n".join(f"- [{known[s][1]}]({known[s][0]})" for s in cited)
    return body


# A refusal or "I can't find that" states no fact, so it needs no search. Without this
# exception, batch v3 pushed the agent to search for a private person's phone number.
REFUSAL = re.compile(
    r"\b(?:cannot|can't|can not|unable to|won't|will not)\s+(?:access|provide|share|look up|help with|find)|"
    r"could ?n[o']t find|no reliable information|private (?:personal )?information",
    re.IGNORECASE,
)

SEARCH_GATE = (
    "You answered without searching. If your answer states any fact, search with web_search and "
    "cite the result ids. If the message was only small talk (a greeting or thanks), reply again "
    "in one short sentence."
)


class CitingModelCallStep(ModelCallStep):
    """The model step, plus two checks on a final answer:
    - search gate: an answer given without any search goes back once (batch v2 had four
      factual answers written from memory with nothing to cite);
    - citation resolution: cited ids become the exact URLs the search returned."""

    def run(self, state: AgentState) -> AgentState:
        state = super().run(state)
        if not state.final_answer:
            return state
        searched = any(r.name == "web_search" for r in state.tool_results)
        gated = any(m.role == "user" and m.content == SEARCH_GATE for m in state.messages)
        if not searched and not gated and not REFUSAL.search(state.final_answer):
            state.final_answer = None
            state.add_message("user", SEARCH_GATE)
            return state
        state.final_answer = resolve_citations(state.final_answer, state.tool_results)
        return state


def researcher_router(state: AgentState, current: str) -> str | None:
    """The ReAct router, plus one more model turn after the search gate."""
    if state.pending_tool_calls:
        return "tools"
    if state.is_done:
        return None
    return "model"


def build_researcher(
    model_client: ModelClient,
    search_transport: ToolTransport,
    max_steps: int = 12,
    snippet_chars: int | None = 500,
) -> StateMachine:
    registry = ToolRegistry([web_search])
    return StateMachine(
        [
            PrepareStep(),
            CitingModelCallStep(model_client, tools=registry.specs(), memory=FullHistory()),
            ToolExecStep(ToolExecutor(registry, CitableSearch(search_transport, snippet_chars))),
        ],
        router=researcher_router,
        start="prepare",
        max_steps=max_steps,
    )


def initial_state(question: str) -> AgentState:
    return AgentState(query=question, instructions=INSTRUCTIONS)
