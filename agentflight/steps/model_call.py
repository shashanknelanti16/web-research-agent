"""The model call step: the Thought phase of ReAct, as a machine step.

Sends the conversation through the injected ModelClient and writes whatever
comes back into the state: the assistant turn (with any tool calls it
carries), the pending tool wishes for the router to act on, the token bill,
and -- when the model is done wanting tools -- the final answer.

Note what this step does NOT know: which provider it is talking to, and how
tools get executed. It reads state, calls the port, writes state.
"""

from typing import Any

from agentflight.llm import ModelClient
from agentflight.memory import FullHistory, MemoryPolicy
from agentflight.state import AgentState, Message


class ModelCallStep:
    name = "model"

    def __init__(
        self,
        client: ModelClient,
        tools: list[dict[str, Any]] | None = None,
        memory: MemoryPolicy | None = None,
    ) -> None:
        self._client = client
        self._tools = tools or []
        self._memory = memory if memory is not None else FullHistory()

    def run(self, state: AgentState) -> AgentState:
        # The state keeps the full conversation (the trace needs the truth);
        # the memory policy decides how much of it the model gets to see.
        visible = self._memory.view(state.messages)
        response = self._client.complete(state.instructions, visible, self._tools)

        state.model_calls.append(
            {
                "call": len(state.model_calls) + 1,
                "api_ms": response.api_ms,
                "waited_ms": response.waited_ms,
                "retries": response.retries,
                "stop_reason": response.stop_reason,
                "model": response.model,
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "thinking_tokens": response.thinking_tokens,
                "reasoning": response.reasoning,
            }
        )
        state.input_tokens += response.input_tokens
        state.output_tokens += response.output_tokens
        state.thinking_tokens += response.thinking_tokens

        state.messages.append(
            Message(
                role="assistant",
                content=response.text or "",
                tool_calls=response.tool_calls,
                raw=response.raw_content,  # replayed unchanged: keeps Gemini's thought signatures
            )
        )

        if response.wants_tools:
            state.pending_tool_calls.extend(response.tool_calls)
        else:
            state.final_answer = response.text or ""
        return state
