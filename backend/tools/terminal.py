"""Allowlisted terminal tools (shell=False, PathGuard cwd, TERMINAL approval tier)."""

from __future__ import annotations

import asyncio
import subprocess
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from security.command_allowlist import CommandAllowlist, CommandRejectedError
from security.path_guard import PathAccessError, PathGuard
from tools.base import Tool

_MAX_OUTPUT_CHARS = 6000


def _exec_allowlisted(
    allowlist: CommandAllowlist,
    guard: PathGuard,
    command: str,
    args: list[str],
    cwd: str | None,
    timeout: float,
) -> dict[str, Any]:
    exe, clean_args = allowlist.validate(command, args)
    work_dir = str(guard.validate(cwd, must_exist=True)) if cwd else None

    proc = subprocess.run(
        [exe, *clean_args],
        cwd=work_dir,
        shell=False,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    stdout = (proc.stdout or "")[:_MAX_OUTPUT_CHARS]
    stderr = (proc.stderr or "")[:_MAX_OUTPUT_CHARS]
    return {
        "command": command,
        "args": clean_args,
        "returncode": proc.returncode,
        "stdout": stdout,
        "stderr": stderr,
        "cwd": work_dir,
    }


def build_terminal_tools(
    allowlist: CommandAllowlist,
    guard: PathGuard,
    timeout_seconds: float = 60.0,
) -> list[Tool]:
    async def _run_terminal(args: dict[str, Any]) -> ToolExecutionResult:
        cmd = str(args["command"])
        raw_args = args.get("args", [])
        if not isinstance(raw_args, list):
            return ToolExecutionResult(success=False, error="Parameter 'args' must be a list.")
        cwd = str(args["cwd"]) if args.get("cwd") else None
        try:
            data = await asyncio.to_thread(
                _exec_allowlisted,
                allowlist,
                guard,
                cmd,
                [str(a) for a in raw_args],
                cwd,
                timeout_seconds,
            )
        except (CommandRejectedError, PathAccessError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        except subprocess.TimeoutExpired:
            return ToolExecutionResult(
                success=False,
                error=f"Command '{cmd}' timed out after {timeout_seconds:.0f}s.",
            )
        ok = data["returncode"] == 0
        return ToolExecutionResult(
            success=ok,
            data=data,
            error=None if ok else f"Command exited with code {data['returncode']}.",
            evidence=f"Ran '{cmd}' (exit {data['returncode']}).",
        )

    async def _run_tests(args: dict[str, Any]) -> ToolExecutionResult:
        runner = str(args.get("runner", "pytest")).strip().lower()
        cwd = str(args["cwd"]) if args.get("cwd") else None
        if runner == "pytest":
            cmd, cmd_args = "pytest", ["-q"]
        elif runner == "npm":
            cmd, cmd_args = "npm", ["test"]
        else:
            return ToolExecutionResult(
                success=False,
                error="Supported test runners: 'pytest' or 'npm'.",
            )
        try:
            data = await asyncio.to_thread(
                _exec_allowlisted, allowlist, guard, cmd, cmd_args, cwd, timeout_seconds
            )
        except (CommandRejectedError, PathAccessError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        except subprocess.TimeoutExpired:
            return ToolExecutionResult(
                success=False,
                error=f"Test runner '{runner}' timed out after {timeout_seconds:.0f}s.",
            )
        ok = data["returncode"] == 0
        return ToolExecutionResult(
            success=ok,
            data=data,
            error=None if ok else f"Tests failed with exit code {data['returncode']}.",
            evidence=f"Ran {runner} tests (exit {data['returncode']}).",
        )

    return [
        Tool(
            name="run_terminal",
            description=(
                "Run an allowlisted developer command (git, python, pytest, npm, pip) "
                "with shell=False. Requires explicit user approval."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Allowlisted executable name."},
                    "args": {"type": "array", "description": "Argument strings (no shell ops)."},
                    "cwd": {"type": "string", "description": "Optional allowed working directory."},
                },
                "required": ["command"],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.TERMINAL,
            timeout_seconds=timeout_seconds,
            handler=_run_terminal,
        ),
        Tool(
            name="run_tests",
            description=(
                "Run project tests using allowlisted runner ('pytest' or 'npm'). "
                "Requires explicit user approval."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "runner": {
                        "type": "string",
                        "description": "Test runner: 'pytest' or 'npm' (default 'pytest').",
                    },
                    "cwd": {"type": "string", "description": "Optional project directory."},
                },
                "required": [],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.TERMINAL,
            timeout_seconds=timeout_seconds,
            handler=_run_tests,
        ),
    ]
