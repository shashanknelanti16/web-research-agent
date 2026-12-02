"""Turn a JSONL trace into a Markdown story a stranger can follow: the question, the plan,
each model call (reasoning summary, tokens, time), each tool call with its input and output,
and the final answer with totals."""

from __future__ import annotations

import json
from pathlib import Path


def _clip(text: str, limit: int = 1500) -> str:
    return (
        text
        if len(text) <= limit
        else text[:limit] + f"\n... [{len(text) - limit} more characters in the trace]"
    )


def _pretty(output: str) -> str:
    try:
        return json.dumps(json.loads(output), indent=2, ensure_ascii=False)
    except (TypeError, ValueError):
        return output


def render_markdown(trace_path: Path | str) -> str:
    events = [
        json.loads(line)
        for line in Path(trace_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not events:
        return "(empty trace)"
    start = events[0]
    lines = [f"# Run {start.get('run_id')}", "", f"**Question:** {start.get('query', '')}", ""]
    prev: dict = {"messages": [], "tool_results": [], "model_calls": []}
    for event in events[1:]:
        kind = event.get("kind")
        if kind == "step_completed":
            state, step = event["state"], event["step"]
            lines.append(f"### Step {event['seq']}: {step} ({event['duration_ms'] / 1000:.1f} s)")
            lines.append("")
            if step == "model":
                call = state.get("model_calls", [{}])[-1] if state.get("model_calls") else {}
                msg = state["messages"][-1]
                if call:
                    lines.append(
                        f"Model call {call.get('call')}: {call.get('input_tokens', 0):,} in, {call.get('output_tokens', 0):,} out, "
                        f"{call.get('thinking_tokens', 0):,} thinking tokens; {call.get('api_ms', 0) / 1000:.1f} s at the API, "
                        f"{call.get('waited_ms', 0) / 1000:.1f} s waiting; stop `{call.get('stop_reason')}`"
                    )
                    for retry in call.get("retries", []):
                        lines.append(
                            f"- Retry {retry['attempt']} after: {retry['error'][:200]} (waited {retry['wait_s']} s)"
                        )
                    for summary in call.get("reasoning", []):
                        lines += [
                            "",
                            "Reasoning summary:",
                            "",
                            *[f"> {s}" for s in summary.splitlines()],
                        ]
                if msg.get("content"):
                    lines += ["", "Text:", "", *[f"> {s}" for s in msg["content"].splitlines()]]
                for tc in msg.get("tool_calls", []):
                    lines += [
                        "",
                        f"Requests `{tc['name']}` with:",
                        "",
                        "```json",
                        json.dumps(tc["arguments"], indent=2, ensure_ascii=False),
                        "```",
                    ]
            elif step == "tools":
                for result in state["tool_results"][len(prev.get("tool_results", [])) :]:
                    status = "ERROR" if result.get("is_error") else "ok"
                    lines += [
                        f"Tool `{result['name']}` ({status}) returned:",
                        "",
                        "```json",
                        _clip(_pretty(result["output"])),
                        "```",
                        "",
                    ]
            else:
                lines.append("Conversation prepared from the instructions and the question.")
            lines.append("")
            prev = state
        elif kind == "run_finished":
            lines += [
                "## Final answer",
                "",
                event.get("final_answer") or "(none)",
                "",
                "## Totals",
                "",
                f"- Steps: {event.get('steps_executed')} · wall time {event.get('duration_ms', 0) / 1000:.1f} s",
                f"- Tokens: {prev.get('input_tokens', 0):,} input, {prev.get('output_tokens', 0):,} output, "
                f"{prev.get('thinking_tokens', 0):,} thinking",
            ]
        elif kind == "run_failed":
            lines += [
                "## Run failed",
                "",
                f"`{event.get('error_type')}`: {event.get('error_message')}",
            ]
    return "\n".join(lines) + "\n"
