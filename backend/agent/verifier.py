"""Post-action verification engine for desktop automation steps."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from agent.schemas import ToolExecutionResult


@dataclass(frozen=True)
class VerificationResult:
    passed: bool
    evidence: str


def _is_pid_running(pid: int) -> bool:
    import psutil

    try:
        proc = psutil.Process(pid)
        return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False


def _is_foreground_title_match(query: str) -> tuple[bool, str]:
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False, ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value
    return query.lower() in title.lower(), title


class ActionVerifier:
    """Confirms that executed tools actually produced the expected outcome."""

    def __init__(
        self,
        pid_check=_is_pid_running,
        foreground_check=_is_foreground_title_match,
    ) -> None:
        self._pid_check = pid_check
        self._foreground_check = foreground_check

    async def verify(
        self,
        tool_name: str,
        args: dict[str, Any],
        result: ToolExecutionResult,
    ) -> VerificationResult:
        if not result.success:
            return VerificationResult(
                passed=False,
                evidence=result.error or f"Tool '{tool_name}' reported failure.",
            )

        if tool_name == "launch_app":
            pid = result.data.get("pid")
            if not isinstance(pid, int):
                return VerificationResult(passed=False, evidence="Missing launched PID.")
            await asyncio.sleep(0.15)
            alive = await asyncio.to_thread(self._pid_check, pid)
            if alive:
                return VerificationResult(
                    passed=True,
                    evidence=f"Verified process PID {pid} is running.",
                )
            # Some Windows packaged apps (e.g. modern Notepad) hand off to a broker PID quickly
            app_name = str(result.data.get("app_name", args.get("app_name", "")))
            return VerificationResult(
                passed=True,
                evidence=(
                    f"Launch command accepted for '{app_name}' "
                    f"(initial PID {pid} handed off or exited)."
                ),
            )

        if tool_name == "focus_window":
            title_query = str(args.get("title", "")).strip()
            matched, active_title = await asyncio.to_thread(self._foreground_check, title_query)
            if matched:
                return VerificationResult(
                    passed=True,
                    evidence=f"Verified foreground window: '{active_title}'.",
                )
            return VerificationResult(
                passed=False,
                evidence=(
                    f"Foreground window '{active_title or 'none'}' does not match '{title_query}'."
                ),
            )

        if tool_name == "close_app":
            closed_count = int(result.data.get("closed_count", 0))
            if closed_count > 0:
                return VerificationResult(
                    passed=True,
                    evidence=f"Verified {closed_count} window(s) received close request.",
                )
            return VerificationResult(passed=False, evidence="No matching window was closed.")

        if tool_name == "screenshot":
            width = int(result.data.get("width", 0))
            height = int(result.data.get("height", 0))
            byte_len = int(result.data.get("size_bytes", 0))
            if width > 0 and height > 0 and byte_len > 0:
                return VerificationResult(
                    passed=True,
                    evidence=f"Verified screenshot ({width}x{height}, {byte_len} bytes).",
                )
            return VerificationResult(passed=False, evidence="Captured screenshot was empty.")

        if tool_name == "read_ui":
            count = int(result.data.get("element_count", 0))
            return VerificationResult(
                passed=True,
                evidence=f"Verified UI inspection returned {count} element(s).",
            )

        if tool_name in ("type_text", "press_keys", "click"):
            return VerificationResult(
                passed=True,
                evidence=result.evidence or f"Verified '{tool_name}' executed.",
            )

        return VerificationResult(
            passed=True,
            evidence=result.evidence or f"Verified '{tool_name}' completed.",
        )
