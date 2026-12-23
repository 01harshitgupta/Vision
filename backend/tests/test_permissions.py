"""Tests for PermissionManager tiers, approvals, timeouts, and cancellation."""

from __future__ import annotations

import asyncio

from agent.schemas import PermissionDecision, PermissionTier, WSEvent
from security.permissions import PermissionManager


async def test_read_tier_auto_allowed() -> None:
    events: list[WSEvent] = []

    async def emit(ev: WSEvent) -> None:
        events.append(ev)

    pm = PermissionManager(emit_event=emit, timeout_seconds=5.0)
    approved, reason = await pm.request_approval(
        task_id="t1",
        step_id="s1",
        tool_name="screenshot",
        args={},
        tier=PermissionTier.READ,
        reason="Capture screen",
    )
    assert approved is True
    assert reason == "auto-allowed"
    assert events == []


async def test_write_tier_approve_once_and_allow_for_task() -> None:
    events: list[WSEvent] = []

    async def emit(ev: WSEvent) -> None:
        events.append(ev)

    pm = PermissionManager(emit_event=emit, timeout_seconds=5.0)

    # First WRITE request -> approve for task
    waiter = asyncio.create_task(
        pm.request_approval(
            task_id="t1",
            step_id="s1",
            tool_name="type_text",
            args={"text": "hello"},
            tier=PermissionTier.WRITE,
            reason="Type greeting",
        )
    )
    await asyncio.sleep(0.02)
    assert len(events) == 1
    req_id = events[0].payload["request_id"]
    resolved = pm.resolve_decision(req_id, PermissionDecision(approved=True, allow_for_task=True))
    assert resolved is not None

    approved, reason = await waiter
    assert approved is True
    assert reason == "approved for task"

    # Subsequent WRITE in same task is auto-allowed
    assert pm.requires_approval("t1", PermissionTier.WRITE) is False
    # DESTRUCTIVE is NEVER auto-allowed by a WRITE grant
    assert pm.requires_approval("t1", PermissionTier.DESTRUCTIVE) is True
    # Another task still requires approval
    assert pm.requires_approval("t2", PermissionTier.WRITE) is True


async def test_permission_timeout_denies_by_default() -> None:
    async def emit(_ev: WSEvent) -> None:
        return None

    pm = PermissionManager(emit_event=emit, timeout_seconds=0.05)
    approved, reason = await pm.request_approval(
        task_id="t1",
        step_id="s1",
        tool_name="click",
        args={"x": 10, "y": 10},
        tier=PermissionTier.WRITE,
        reason="Click button",
    )
    assert approved is False
    assert "timed out" in reason


async def test_clear_task_resolves_pending_as_denied() -> None:
    async def emit(_ev: WSEvent) -> None:
        return None

    pm = PermissionManager(emit_event=emit, timeout_seconds=5.0)
    waiter = asyncio.create_task(
        pm.request_approval(
            task_id="t1",
            step_id="s1",
            tool_name="press_keys",
            args={"keys": ["ctrl", "s"]},
            tier=PermissionTier.WRITE,
            reason="Save file",
        )
    )
    await asyncio.sleep(0.02)
    pm.clear_task("t1")
    approved, reason = await waiter
    assert approved is False
    assert reason == "denied by user"
