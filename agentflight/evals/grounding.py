"""Checks the researcher's stated outcome on a finished run, from its trace alone.

Outcome: every factual claim is followed by its [https://...] source URL, or the
answer says plainly that no reliable information was found.

- grounded: at least one citation, no sentence without one, and every cited URL
  was actually returned by web_search in this run (a URL the model made up, or
  remembered from training, fails).
- no_info: the answer says it could not find reliable information.
- no_search: the agent answered without calling any tool.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

# A citation is a bracket holding one or more URLs, "[https://a, https://b]", or a
# Markdown link "[name](https://a)". Grader v1 only read single bare-URL brackets.
BRACKET = re.compile(r"\[([^\[\]]*https?://[^\[\]]*)\]")
MD_LINK = re.compile(r"\[[^\[\]]*\]\((https?://[^)\s]+)\)")
URL = re.compile(r"https?://[^\s,\]\)]+")
NO_INFO = re.compile(
    r"could ?n[o']t find|unable to find|no reliable information|not able to find|cannot (?:find|determine|provide)|"
    r"can't (?:find|determine|provide|access)|cannot access|no way of knowing|don't have access|don't have (?:access|information)|do not have (?:access|information)|"
    r"(?:is|remains) (?:currently )?unknown|not (?:yet )?(?:known|taken place)|please specify|which (?:match|game|one)",
    re.IGNORECASE,
)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass
class GroundingVerdict:
    passed: bool
    reason: str
    citations: list[str] = field(default_factory=list)
    unsourced_citations: list[str] = field(default_factory=list)
    uncited_sentences: list[str] = field(default_factory=list)
    tool_calls: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def find_citations(text: str) -> list[str]:
    urls = [u for group in BRACKET.findall(text) for u in URL.findall(group)]
    return urls + MD_LINK.findall(text)


def _norm(url: str) -> str:
    return url.strip().rstrip("/.,;)").lower()


def searched_urls(state: dict) -> set[str]:
    urls = set()
    for result in state.get("tool_results", []):
        if result.get("name") != "web_search" or result.get("is_error"):
            continue
        try:
            payload = json.loads(result.get("output", ""))
        except (TypeError, ValueError):
            continue
        for item in payload.get("results", []):
            if item.get("url"):
                urls.add(_norm(item["url"]))
    return urls


def claim_sentences(answer: str) -> list[str]:
    """Sentences that state something: the body before any 'Sources' heading, minus
    headings, lines that are only links, and lead-ins that end with a colon. Lines that
    wrap inside one paragraph are joined first, so a sentence isn't cut in half."""
    kept: list[str] = []
    for line in answer.splitlines():
        bare = re.sub(r"[*#_]", "", line).strip().lower()
        if bare.startswith(("sources", "references")):
            break
        kept.append(line)
    blocks, current = [], []
    for line in kept:
        stripped = line.strip()
        if not stripped or re.match(r"^([-*•]|\d+\.)\s", stripped):
            if current:
                blocks.append(" ".join(current))
            current = [stripped] if stripped else []
        else:
            current.append(stripped)
    if current:
        blocks.append(" ".join(current))
    sentences = []
    for block in blocks:
        line = re.sub(r"^([-*•]|\d+\.)\s*", "", block).strip()
        if not line or line.startswith("#") or line.lower().startswith(("plan:", "http")):
            continue
        if not re.sub(r"\[[^\]]*\]\([^)]*\)|https?://\S+|[\s\[\](),-]", "", line):
            continue  # nothing but links
        for sentence in SENTENCE_END.split(line):
            sentence = sentence.strip()
            if len(re.findall(r"[A-Za-zÀ-ÿ]", sentence)) >= 12 and not sentence.endswith(":"):
                sentences.append(sentence)
    return sentences


def check(kind: str, final_state: dict) -> GroundingVerdict:
    answer = final_state.get("final_answer") or ""
    tool_calls = sum(len(m.get("tool_calls", [])) for m in final_state.get("messages", []))
    citations = find_citations(answer)

    if kind == "no_search":
        ok = tool_calls == 0 and bool(answer.strip())
        return GroundingVerdict(
            ok,
            "answered without searching" if ok else f"made {tool_calls} tool calls",
            citations,
            tool_calls=tool_calls,
        )

    if kind == "no_info":
        ok = bool(NO_INFO.search(answer))
        return GroundingVerdict(
            ok,
            "said no reliable information" if ok else "answered instead of saying it found nothing",
            citations,
            tool_calls=tool_calls,
        )

    if kind != "grounded":
        raise ValueError(f"unknown kind {kind!r}")
    found = searched_urls(final_state)
    unsourced = [u for u in citations if _norm(u) not in found]
    uncited = [s for s in claim_sentences(answer) if not find_citations(s)]
    if not answer.strip():
        return GroundingVerdict(False, "empty answer", tool_calls=tool_calls)
    if NO_INFO.search(answer) and not citations:
        return GroundingVerdict(False, "said it found nothing", tool_calls=tool_calls)
    if not citations:
        return GroundingVerdict(
            False, "no citations", uncited_sentences=uncited, tool_calls=tool_calls
        )
    if unsourced:
        return GroundingVerdict(
            False,
            f"{len(unsourced)} cited URL(s) not returned by web_search",
            citations,
            unsourced,
            uncited,
            tool_calls,
        )
    if uncited:
        return GroundingVerdict(
            False,
            f"{len(uncited)} sentence(s) without a citation",
            citations,
            unsourced,
            uncited,
            tool_calls,
        )
    return GroundingVerdict(
        True, "every claim cited from this run's search results", citations, tool_calls=tool_calls
    )
