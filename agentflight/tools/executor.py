"""The tool executor: validates arguments and runs the transport."""

import json

from pydantic import ValidationError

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
        except ToolFailure as exc:  # the call was wrong (e.g. bad SQL): feedback for the model
            return ToolResult(
                call_id=call.id, name=call.name, output=f"ERROR: {exc.reason}", is_error=True
            )
        except TransportError as exc:
            return ToolResult(
                call_id=call.id,
                name=call.name,
                output=f"ERROR: {exc}",
                is_error=True,
            )

        tool = self._registry.get(call.name)
        if tool.output_model is not None:
            try:
                if isinstance(raw, str):
                    tool.output_model.model_validate_json(raw)
                else:
                    tool.output_model.model_validate(raw)
            except ValidationError as exc:  # the world sent something malformed: never show it
                return ToolResult(
                    call_id=call.id,
                    name=call.name,
                    output=f"ERROR: tool returned malformed output: {exc.error_count()} validation errors",
                    is_error=True,
                )
        output = raw if isinstance(raw, str) else json.dumps(raw)
        return ToolResult(call_id=call.id, name=call.name, output=output)
