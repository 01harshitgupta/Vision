"""Keyboard and mouse automation tools with failsafe and bounds validation."""

from __future__ import annotations

import asyncio
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from tools.base import Tool

_MAX_TYPE_LENGTH = 2000
_ALLOWED_BUTTONS = {"left", "right", "middle"}


def _get_pyautogui():
    import pyautogui

    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.1
    return pyautogui


def _type_text_impl(text: str, interval: float, press_enter: bool) -> dict[str, Any]:
    pg = _get_pyautogui()
    pg.write(text, interval=interval)
    if press_enter:
        pg.press("enter")
    return {"length": len(text), "pressed_enter": press_enter}


def _press_keys_impl(keys: list[str]) -> dict[str, Any]:
    pg = _get_pyautogui()
    if len(keys) == 1:
        pg.press(keys[0])
    else:
        pg.hotkey(*keys)
    return {"keys": keys}


def _click_impl(x: int, y: int, button: str, clicks: int) -> dict[str, Any]:
    pg = _get_pyautogui()
    screen_w, screen_h = pg.size()
    if not (0 <= x < screen_w and 0 <= y < screen_h):
        raise ValueError(
            f"Coordinates ({x}, {y}) are outside screen bounds ({screen_w}x{screen_h})."
        )
    pg.click(x=x, y=y, button=button, clicks=clicks)
    return {"x": x, "y": y, "button": button, "clicks": clicks}


def build_type_text_tool(
    type_fn=_type_text_impl,
    timeout_seconds: float = 20.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        text = str(args["text"])
        if len(text) > _MAX_TYPE_LENGTH:
            return ToolExecutionResult(
                success=False,
                error=f"Text exceeds maximum length of {_MAX_TYPE_LENGTH} characters.",
            )
        interval = float(args.get("interval", 0.01))
        interval = max(0.0, min(interval, 0.2))
        press_enter = bool(args.get("press_enter", False))
        sensitive = bool(args.get("sensitive", False))

        data = await asyncio.to_thread(type_fn, text, interval, press_enter)
        desc = f"{data['length']} character(s)" + (" [sensitive]" if sensitive else "")
        return ToolExecutionResult(
            success=True,
            data={**data, "sensitive": sensitive},
            evidence=f"Typed {desc}" + (" and pressed Enter." if press_enter else "."),
        )

    return Tool(
        name="type_text",
        description=(
            "Type text into the currently focused field on Windows. Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to type (max 2000 chars)."},
                "press_enter": {
                    "type": "boolean",
                    "description": "Press Enter after typing (default false).",
                },
                "interval": {
                    "type": "number",
                    "description": "Delay between keystrokes in seconds (0-0.2, default 0.01).",
                },
                "sensitive": {
                    "type": "boolean",
                    "description": "If true, masks text inside audit logs.",
                },
            },
            "required": ["text"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.WRITE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_press_keys_tool(
    press_fn=_press_keys_impl,
    timeout_seconds: float = 10.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        raw_keys = args.get("keys")
        if not isinstance(raw_keys, list) or not (1 <= len(raw_keys) <= 4):
            return ToolExecutionResult(
                success=False,
                error="Parameter 'keys' must be a list of 1 to 4 key names (e.g. ['ctrl', 's']).",
            )
        keys = [str(k).strip().lower() for k in raw_keys if str(k).strip()]
        if len(keys) != len(raw_keys):
            return ToolExecutionResult(success=False, error="Key names must be non-empty strings.")

        data = await asyncio.to_thread(press_fn, keys)
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Pressed key combination: {'+'.join(keys)}.",
        )

    return Tool(
        name="press_keys",
        description=(
            "Press a single key or keyboard shortcut (e.g. ['ctrl', 's'] or ['enter']). "
            "Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "keys": {
                    "type": "array",
                    "description": "1 to 4 key names to press together.",
                }
            },
            "required": ["keys"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.WRITE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_click_tool(
    click_fn=_click_impl,
    timeout_seconds: float = 10.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        x = int(args["x"])
        y = int(args["y"])
        button = str(args.get("button", "left")).strip().lower()
        clicks = int(args.get("clicks", 1))
        if button not in _ALLOWED_BUTTONS:
            return ToolExecutionResult(
                success=False,
                error=f"Invalid mouse button '{button}'. Use left, right, or middle.",
            )
        if not (1 <= clicks <= 3):
            return ToolExecutionResult(success=False, error="Parameter 'clicks' must be 1 to 3.")

        try:
            data = await asyncio.to_thread(click_fn, x, y, button, clicks)
        except ValueError as exc:
            return ToolExecutionResult(success=False, error=str(exc))

        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Clicked {button} button {clicks}x at ({x}, {y}).",
        )

    return Tool(
        name="click",
        description=(
            "Click the mouse at screen coordinates (x, y) within display bounds. "
            "Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "x": {"type": "integer", "description": "Horizontal screen coordinate (px)."},
                "y": {"type": "integer", "description": "Vertical screen coordinate (px)."},
                "button": {
                    "type": "string",
                    "description": "Mouse button: 'left', 'right', or 'middle' (default 'left').",
                },
                "clicks": {"type": "integer", "description": "Click count (1-3, default 1)."},
            },
            "required": ["x", "y"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.WRITE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )
