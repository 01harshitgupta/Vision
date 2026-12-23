"""Central declarative tool registry."""

from __future__ import annotations

from typing import Any

from agent.schemas import ToolExecutionResult, ToolSpec
from tools.base import Tool


class UnknownToolError(KeyError):
    """Raised when a plan references a tool that is not registered."""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool:
        if name not in self._tools:
            raise UnknownToolError(f"Tool '{name}' is not registered.")
        return self._tools[name]

    def has(self, name: str) -> bool:
        return name in self._tools

    def list_specs(self) -> list[ToolSpec]:
        return [tool.to_spec() for tool in self._tools.values()]

    def catalog_for_prompt(self) -> list[dict[str, Any]]:
        """Expose only declarative metadata (never handlers) to the planner LLM."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "permission_tier": tool.permission_tier.value,
                "parameters": tool.parameters,
            }
            for tool in self._tools.values()
        ]

    def validate_call(self, name: str, args: dict[str, Any]) -> list[str]:
        if name not in self._tools:
            return [f"Unknown tool '{name}'. Available tools: {sorted(self._tools.keys())}"]
        return self._tools[name].validate_args(args)

    async def execute(self, name: str, args: dict[str, Any]) -> ToolExecutionResult:
        if name not in self._tools:
            return ToolExecutionResult(
                success=False,
                error=f"Tool '{name}' is not registered and cannot be executed.",
            )
        return await self._tools[name].execute(args)
