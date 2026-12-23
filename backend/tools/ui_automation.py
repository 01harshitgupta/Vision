"""Windows UI Automation tools via pywinauto (UIA backend)."""

from __future__ import annotations

import asyncio
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from tools.base import Tool


def _find_windows(title_query: str):
    from pywinauto import Desktop

    needle = title_query.strip().lower()
    desktop = Desktop(backend="uia")
    matches = []
    for win in desktop.windows():
        try:
            text = (win.window_text() or "").strip()
            if text and needle in text.lower():
                matches.append(win)
        except Exception:  # noqa: BLE001 - skip transient/protected windows
            continue
    return matches


def _focus_window_impl(title_query: str) -> dict[str, Any]:
    matches = _find_windows(title_query)
    if not matches:
        raise LookupError(f"No visible window matching '{title_query}'.")
    target = matches[0]
    try:
        if target.is_minimized():
            target.restore()
    except Exception:  # noqa: BLE001
        pass
    target.set_focus()
    return {"title": target.window_text(), "handle": int(target.handle)}


def _close_app_impl(title_query: str) -> dict[str, Any]:
    matches = _find_windows(title_query)
    if not matches:
        raise LookupError(f"No visible window matching '{title_query}'.")
    closed_titles: list[str] = []
    for win in matches[:3]:  # cap blast radius per call
        title = win.window_text()
        win.close()  # graceful WM_CLOSE, never force-kill
        closed_titles.append(title)
    return {"closed_count": len(closed_titles), "titles": closed_titles}


def _read_ui_impl(title_query: str | None, max_elements: int) -> dict[str, Any]:
    import ctypes

    from pywinauto import Desktop

    desktop = Desktop(backend="uia")
    if title_query:
        matches = _find_windows(title_query)
        if not matches:
            raise LookupError(f"No visible window matching '{title_query}'.")
        target = matches[0]
    else:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            raise LookupError("No active foreground window found.")
        target = desktop.window(handle=hwnd).wrapper_object()

    window_title = target.window_text() or "(untitled)"
    elements: list[dict[str, str]] = []
    for ctrl in target.descendants():
        if len(elements) >= max_elements:
            break
        try:
            name = (ctrl.window_text() or "").strip()
            ctype = str(ctrl.friendly_class_name() or "")
            if not name and not ctype:
                continue
            elements.append({"name": name[:120], "control_type": ctype})
        except Exception:  # noqa: BLE001 - skip stale UIA nodes
            continue

    return {
        "window_title": window_title,
        "element_count": len(elements),
        "elements": elements,
    }


def build_focus_window_tool(
    focus_fn=_focus_window_impl,
    timeout_seconds: float = 15.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        title = str(args["title"]).strip()
        try:
            data = await asyncio.to_thread(focus_fn, title)
        except LookupError as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Focused window '{data['title']}'.",
        )

    return Tool(
        name="focus_window",
        description=(
            "Bring a visible Windows application window matching a title substring "
            "to the foreground."
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Substring of the window title to focus (e.g. 'Notepad').",
                }
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_read_ui_tool(
    read_fn=_read_ui_impl,
    timeout_seconds: float = 20.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        title = str(args["title"]).strip() if args.get("title") else None
        max_elements = int(args.get("max_elements", 40))
        max_elements = max(1, min(max_elements, 150))
        try:
            data = await asyncio.to_thread(read_fn, title, max_elements)
        except LookupError as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=(
                f"Read {data['element_count']} UI element(s) from '{data['window_title']}'."
            ),
        )

    return Tool(
        name="read_ui",
        description=(
            "Inspect visible UI Automation elements (buttons, inputs, labels) of the "
            "active window or a window matching the given title."
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Optional window title substring; defaults to active window.",
                },
                "max_elements": {
                    "type": "integer",
                    "description": "Maximum number of UI elements to return (1-150, default 40).",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_close_app_tool(
    close_fn=_close_app_impl,
    timeout_seconds: float = 15.0,
) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        title = str(args["title"]).strip()
        try:
            data = await asyncio.to_thread(close_fn, title)
        except LookupError as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Requested graceful close for {data['closed_count']} window(s).",
        )

    return Tool(
        name="close_app",
        description=(
            "Gracefully close a Windows application window matching a title substring "
            "(sends WM_CLOSE, never force-kills). Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Substring of the window title to close (e.g. 'Notepad').",
                }
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.WRITE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )
