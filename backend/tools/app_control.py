"""Application lifecycle tools (Phase 1: launch_app)."""

from __future__ import annotations

import asyncio
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from services.app_launcher import AppLauncher
from tools.base import Tool


def build_launch_app_tool(launcher: AppLauncher, timeout_seconds: float = 15.0) -> Tool:
    async def _handle_launch_app(args: dict[str, Any]) -> ToolExecutionResult:
        app_name = str(args["app_name"]).strip()
        try:
            info, pid = await asyncio.to_thread(launcher.launch, app_name)
        except ValueError as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        except OSError as exc:
            return ToolExecutionResult(
                success=False,
                error=f"Failed to launch '{app_name}': {exc}",
            )

        return ToolExecutionResult(
            success=True,
            data={
                "app_name": info.name,
                "executable": info.executable,
                "pid": pid,
                "source": info.source,
            },
            evidence=f"Launched '{info.name}' (PID {pid}) from {info.executable}.",
        )

    return Tool(
        name="launch_app",
        description=(
            "Launch an installed or built-in Windows application by friendly name "
            "(for example: 'notepad', 'calculator', 'paint', 'explorer', 'vs code', 'chrome'). "
            "Do not pass raw shell commands."
        ),
        parameters={
            "type": "object",
            "properties": {
                "app_name": {
                    "type": "string",
                    "description": "Friendly name of the Windows application to open.",
                }
            },
            "required": ["app_name"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle_launch_app,
    )
