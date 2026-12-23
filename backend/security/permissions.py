"""Tiered permission manager with deny-by-default approval flow over WebSocket."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from agent.schemas import PermissionDecision, PermissionTier, WSEvent
from security.audit_log import redact_dict

logger = logging.getLogger(__name__)

EventEmitter = Callable[[WSEvent], Awaitable[None]]


@dataclass
class PendingApproval:
    request_id: str
    task_id: str
    tool_name: str
    tier: PermissionTier
    future: asyncio.Future[tuple[bool, bool]]  # (approved, allow_for_task)


class PermissionManager:
    """Gates tool execution by permission tier and awaits explicit user decisions."""

    def __init__(
        self,
        emit_event: EventEmitter,
        timeout_seconds: float = 120.0,
    ) -> None:
        self._emit = emit_event
        self.timeout_seconds = timeout_seconds
        self._pending: dict[str, PendingApproval] = {}
        # task_id -> set of tiers approved for the remainder of that task (write only)
        self._task_grants: dict[str, set[PermissionTier]] = {}

    def requires_approval(self, task_id: str, tier: PermissionTier) -> bool:
        if tier == PermissionTier.READ:
            return False
        return not (tier == PermissionTier.WRITE and tier in self._task_grants.get(task_id, set()))

    def clear_task(self, task_id: str) -> None:
        self._task_grants.pop(task_id, None)
        for req_id, pending in list(self._pending.items()):
            if pending.task_id == task_id and not pending.future.done():
                pending.future.set_result((False, False))
                self._pending.pop(req_id, None)

    def resolve_decision(
        self,
        request_id: str,
        decision: PermissionDecision,
    ) -> PendingApproval | None:
        pending = self._pending.pop(request_id, None)
        if pending is None:
            return None

        # Only WRITE tier may be auto-approved for the rest of a task
        allow_for_task = (
            decision.approved
            and decision.allow_for_task
            and pending.tier == PermissionTier.WRITE
        )
        if allow_for_task:
            self._task_grants.setdefault(pending.task_id, set()).add(pending.tier)

        if not pending.future.done():
            pending.future.set_result((decision.approved, allow_for_task))
        return pending

    async def request_approval(
        self,
        *,
        task_id: str,
        step_id: str,
        tool_name: str,
        args: dict[str, Any],
        tier: PermissionTier,
        reason: str,
    ) -> tuple[bool, str]:
        """Return (approved, outcome_reason). Deny-by-default on timeout or cancel."""
        if not self.requires_approval(task_id, tier):
            return True, "auto-allowed"

        request_id = str(uuid.uuid4())
        loop = asyncio.get_running_loop()
        future: asyncio.Future[tuple[bool, bool]] = loop.create_future()
        self._pending[request_id] = PendingApproval(
            request_id=request_id,
            task_id=task_id,
            tool_name=tool_name,
            tier=tier,
            future=future,
        )

        safe_args = redact_dict(args)
        await self._emit(
            WSEvent(
                type="permission_request",
                payload={
                    "request_id": request_id,
                    "task_id": task_id,
                    "step_id": step_id,
                    "tool": tool_name,
                    "args": safe_args,
                    "tier": tier.value,
                    "reason": reason,
                    "allow_for_task_supported": tier == PermissionTier.WRITE,
                    "timeout_seconds": self.timeout_seconds,
                },
            )
        )

        try:
            approved, allow_for_task = await asyncio.wait_for(
                future, timeout=self.timeout_seconds
            )
        except TimeoutError:
            self._pending.pop(request_id, None)
            logger.warning("Permission request %s timed out (denied)", request_id)
            return False, f"Permission request timed out after {self.timeout_seconds:.0f}s."
        except asyncio.CancelledError:
            self._pending.pop(request_id, None)
            raise

        if approved:
            note = "approved for task" if allow_for_task else "approved by user"
            return True, note
        return False, "denied by user"
