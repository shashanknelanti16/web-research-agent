"""The tool executor: validates arguments and runs the transport."""

import json

from agentflight.errors import ToolFailure, TransportError
from agentflight.state import ToolCall, ToolResult
from agentflight.tools.registry import ToolRegistry
from agentflight.tools.transports import ToolTransport


class ToolExecutor:
    def __init__(self, registry: ToolRegistry, transport: ToolTransport) -> None:
        self._registry = registry
        self._transport = transport

    def execute_call(self, call: ToolCall) -> ToolResult:
        """Always returns a ToolResult -- success or a structured error."""
        try:
            args = self._registry.validate_call(call)
        except ToolFailure as exc:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                output=f"ERROR: {exc.reason}",
                is_error=True,
            )

        try:
            raw = self._transport.execute(call, args)
        except TransportError as exc:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                output=f"ERROR: {exc}",
                is_error=True,
            )

        output = raw if isinstance(raw, str) else json.dumps(raw)
        return ToolResult(call_id=call.id, name=call.name, output=output)
