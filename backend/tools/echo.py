"""Phase 1 smoke-test tool: echo."""

from __future__ import annotations

from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from tools.base import Tool


def build_echo_tool(timeout_seconds: float = 10.0) -> Tool:
    async def _handle_echo(args: dict[str, Any]) -> ToolExecutionResult:
        message = str(args["message"]).strip()
        return ToolExecutionResult(
            success=True,
            data={"message": message},
            evidence=f"Echoed {len(message)} character(s).",
        )

    return Tool(
        name="echo",
        description=(
            "Respond with a plain text message back to the user. Use this for greetings, "
            "questions, explanations, or confirming things without modifying the computer."
        ),
        parameters={
            "type": "object",
            "properties": {
                "message": {
                    "type": "string",
                    "description": "The message text to return to the user.",
                }
            },
            "required": ["message"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle_echo,
    )
