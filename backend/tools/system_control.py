"""Safe Windows system controls (Phase 7: adjust_volume, read tier, 0-100% bounded)."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from tools.base import Tool

_VK_VOLUME_MUTE = 0xAD
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_UP = 0xAF
_KEYEVENTF_KEYUP = 0x0002
_STEP_PERCENT = 2  # Windows media key step is ~2% per press


def _press_vk(vk_code: int, times: int = 1) -> None:
    if sys.platform != "win32":
        raise RuntimeError("System volume control is only supported on Windows.")
    import ctypes

    user32 = ctypes.windll.user32
    for _ in range(times):
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, _KEYEVENTF_KEYUP, 0)


def _adjust_volume_impl(
    action: str,
    amount: int,
    level: int | None = None,
) -> dict[str, Any]:
    if action == "mute":
        _press_vk(_VK_VOLUME_MUTE, 1)
        return {"action": "mute", "toggled": True}

    if action == "up":
        presses = max(1, min(25, round(amount / _STEP_PERCENT)))
        _press_vk(_VK_VOLUME_UP, presses)
        return {"action": "up", "amount_percent": presses * _STEP_PERCENT}

    if action == "down":
        presses = max(1, min(25, round(amount / _STEP_PERCENT)))
        _press_vk(_VK_VOLUME_DOWN, presses)
        return {"action": "down", "amount_percent": presses * _STEP_PERCENT}

    if action == "set":
        if level is None:
            raise ValueError("Parameter 'level' (0-100) is required when action='set'.")
        bounded = max(0, min(100, int(level)))
        # Reset safely to 0 via 50 down presses (~100%), then climb to exact target step
        _press_vk(_VK_VOLUME_DOWN, 50)
        up_presses = round(bounded / _STEP_PERCENT)
        if up_presses > 0:
            _press_vk(_VK_VOLUME_UP, up_presses)
        return {"action": "set", "level_percent": up_presses * _STEP_PERCENT}

    raise ValueError(f"Unsupported volume action '{action}'. Use up, down, mute, or set.")


def build_adjust_volume_tool(
    adjust_fn=_adjust_volume_impl,
    timeout_seconds: float = 10.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        action = str(args.get("action", "down")).strip().lower()
        if action not in {"up", "down", "mute", "set"}:
            return ToolExecutionResult(
                success=False,
                error="Parameter 'action' must be one of: 'up', 'down', 'mute', 'set'.",
            )
        amount = int(args.get("amount", 10))
        amount = max(2, min(50, amount))
        level_raw = args.get("level")
        level: int | None = None
        if level_raw is not None:
            level = int(level_raw)
            if not (0 <= level <= 100):
                return ToolExecutionResult(
                    success=False,
                    error="Parameter 'level' must be between 0 and 100.",
                )

        try:
            data = await asyncio.to_thread(adjust_fn, action, amount, level)
        except (ValueError, RuntimeError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))

        if action == "mute":
            evidence = "Toggled system volume mute."
        elif action == "set":
            evidence = f"Set system volume to ~{data.get('level_percent', level)}%."
        else:
            evidence = f"Adjusted system volume {action} by ~{data.get('amount_percent', amount)}%."
        return ToolExecutionResult(success=True, data=data, evidence=evidence)

    return Tool(
        name="adjust_volume",
        description=(
            "Safely adjust Windows system volume (up, down, mute, or set 0-100%). "
            "Auto-allowed (read tier) for smooth hands-free voice control."
        ),
        parameters={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Volume action: 'up', 'down', 'mute', or 'set'.",
                },
                "amount": {
                    "type": "integer",
                    "description": "Percent step for up/down (2-50, default 10).",
                },
                "level": {
                    "type": "integer",
                    "description": "Target volume percentage 0-100 when action='set'.",
                },
            },
            "required": ["action"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )
