"""AgentFlight: an evaluation-first agent runtime with a trajectory flight recorder.

The curated public API. Deeper tools live in their subpackages:
agentflight.tools (registry, executor, transports), agentflight.trace
(recorder, replay, viewer), agentflight.evals (datasets, checks, judge,
harness, gate), agentflight.steps (prepare, model_call, tool_exec, routers).
"""

from agentflight.errors import (
    AgentFlightError,
    GateFailure,
    MaxStepsExceeded,
    ReplayError,
    ToolFailure,
    TransitionError,
    TransportError,
)
from agentflight.llm import GeminiClient, MockModelClient, ModelClient, ModelResponse
from agentflight.machine import Router, StateMachine, Step
from agentflight.memory import FullHistory, MemoryPolicy, SlidingWindow, SummarizingMemory
from agentflight.state import AgentState, Message, ToolCall, ToolResult

__version__ = "0.1.0"

__all__ = [
    "AgentFlightError",
    "AgentState",
    "FullHistory",
    "GateFailure",
    "GeminiClient",
    "MaxStepsExceeded",
    "MemoryPolicy",
    "Message",
    "MockModelClient",
    "ModelClient",
    "ModelResponse",
    "ReplayError",
    "Router",
    "SlidingWindow",
    "Step",
    "StateMachine",
    "SummarizingMemory",
    "ToolCall",
    "ToolFailure",
    "ToolResult",
    "TransitionError",
    "TransportError",
    "__version__",
]
