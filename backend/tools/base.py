"""Base Tool dataclass and typed execution helper."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult, ToolSpec

ToolHandler = Callable[[dict[str, Any]], Awaitable[ToolExecutionResult]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    permission_tier: PermissionTier
    handler: ToolHandler
    timeout_seconds: float = 30.0

    def to_spec(self) -> ToolSpec:
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
            permission_tier=self.permission_tier,
            timeout_seconds=self.timeout_seconds,
        )

    def validate_args(self, args: dict[str, Any]) -> list[str]:
        """Validate required parameters and basic JSON schema types."""
        errors: list[str] = []
        properties = self.parameters.get("properties", {})
        required = self.parameters.get("required", [])

        for key in required:
            val = args.get(key)
            if key not in args or val is None or (isinstance(val, str) and not val.strip()):
                errors.append(f"Missing required parameter '{key}' for tool '{self.name}'.")

        additional = self.parameters.get("additionalProperties", True)
        if additional is False:
            extra = sorted(set(args.keys()) - set(properties.keys()))
            if extra:
                errors.append(
                    f"Unexpected parameter(s) {extra} for tool '{self.name}'."
                )

        type_map: dict[str, tuple[type, ...]] = {
            "string": (str,),
            "integer": (int,),
            "number": (int, float),
            "boolean": (bool,),
            "object": (dict,),
            "array": (list,),
        }
        for key, value in args.items():
            prop = properties.get(key)
            if not isinstance(prop, dict):
                continue
            expected_type = prop.get("type")
            if expected_type in type_map:
                allowed = type_map[expected_type]
                if expected_type in ("integer", "number") and isinstance(value, bool):
                    errors.append(f"Parameter '{key}' must be {expected_type}, got boolean.")
                elif not isinstance(value, allowed):
                    errors.append(
                        f"Parameter '{key}' must be {expected_type}, got {type(value).__name__}."
                    )
        return errors

    async def execute(self, args: dict[str, Any]) -> ToolExecutionResult:
        errors = self.validate_args(args)
        if errors:
            return ToolExecutionResult(success=False, error=" ".join(errors))
        try:
            return await asyncio.wait_for(self.handler(args), timeout=self.timeout_seconds)
        except TimeoutError:
            return ToolExecutionResult(
                success=False,
                error=f"Tool '{self.name}' timed out after {self.timeout_seconds}s.",
            )
        except Exception as exc:  # noqa: BLE001 - tools must surface structured failure
            return ToolExecutionResult(
                success=False,
                error=f"Tool '{self.name}' failed: {exc}",
            )
