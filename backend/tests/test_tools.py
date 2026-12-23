"""Tests for declarative ToolRegistry, echo, and launch_app safety."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.schemas import PermissionTier, ToolExecutionResult
from services.app_launcher import AppInfo, AppLauncher
from tools.app_control import build_launch_app_tool
from tools.base import Tool
from tools.echo import build_echo_tool
from tools.registry import ToolRegistry


async def test_registry_rejects_unknown_and_duplicate() -> None:
    registry = ToolRegistry()
    echo = build_echo_tool()
    registry.register(echo)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(echo)

    result = await registry.execute("rm_rf", {"path": "/"})
    assert not result.success
    assert "not registered" in (result.error or "")


async def test_echo_tool_validates_and_runs() -> None:
    registry = ToolRegistry()
    registry.register(build_echo_tool())

    bad = await registry.execute("echo", {"message": ""})
    assert not bad.success

    extra = await registry.execute("echo", {"message": "hi", "extra": 1})
    assert not extra.success

    good = await registry.execute("echo", {"message": "hello jarvis"})
    assert good.success
    assert good.data == {"message": "hello jarvis"}


async def test_tool_timeout_returns_structured_failure() -> None:
    async def slow(_args: dict) -> ToolExecutionResult:
        await asyncio.sleep(0.5)
        return ToolExecutionResult(success=True)

    tool = Tool(
        name="slow_tool",
        description="Sleeps too long",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        permission_tier=PermissionTier.READ,
        timeout_seconds=0.05,
        handler=slow,
    )
    result = await tool.execute({})
    assert not result.success
    assert "timed out" in (result.error or "")


async def test_app_launcher_blocks_injection_and_uses_shell_false(
    monkeypatch, tmp_path: Path
) -> None:
    fake_exe = tmp_path / "notepad.exe"
    fake_exe.write_bytes(b"MZ")

    calls: list[tuple[list[str], dict]] = []

    def fake_popen(args: list[str], **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(pid=4242)

    launcher = AppLauncher(popen_fn=fake_popen)
    launcher._cache = {"notepad": AppInfo(name="notepad", executable=str(fake_exe), source="test")}

    # Malicious app names must be rejected
    for bad_name in ("notepad; calc.exe", "notepad && whoami", "cmd | dir", "$(calc)"):
        assert launcher.resolve_app(bad_name) is None
        with pytest.raises(ValueError):
            launcher.launch(bad_name)

    tool = build_launch_app_tool(launcher)
    result = await tool.execute({"app_name": "Notepad"})
    assert result.success
    assert result.data["pid"] == 4242
    assert calls == [([str(fake_exe)], calls[0][1])]
    assert calls[0][1]["shell"] is False
