"""Task orchestrator: state machine, permissions, retries, memory persistence, WS events."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from agent.planner import Planner, PlannerUnavailableError, PlanningError
from agent.schemas import (
    AgentState,
    PermissionTier,
    StepStatus,
    TaskPlan,
    TaskRecord,
    TaskStatus,
    TaskStepRecord,
    WSEvent,
    utc_now_iso,
)
from agent.verifier import ActionVerifier
from memory.repository import MemoryRepository
from security.audit_log import AuditLog
from security.permissions import PermissionManager
from tools.registry import ToolRegistry
from voice.multilingual import resolve_reply_language

logger = logging.getLogger(__name__)

EventEmitter = Callable[[WSEvent], Awaitable[None]]


class TaskOrchestrator:
    """Executes one task at a time with permission gating, retry, verification, and STOP."""

    def __init__(
        self,
        planner: Planner,
        registry: ToolRegistry,
        emit_event: EventEmitter,
        permissions: PermissionManager | None = None,
        verifier: ActionVerifier | None = None,
        audit_log: AuditLog | None = None,
        memory: MemoryRepository | None = None,
        max_step_retries: int = 1,
    ) -> None:
        self.planner = planner
        self.registry = registry
        self._emit = emit_event
        self.permissions = permissions
        self.verifier = verifier or ActionVerifier()
        self.audit_log = audit_log
        self.memory = memory
        self.max_step_retries = max_step_retries

        self.state: AgentState = AgentState.IDLE
        self.active_task_id: str | None = None
        self._tasks: dict[str, TaskRecord] = {}
        self._runners: dict[str, asyncio.Task[None]] = {}
        self._lock = asyncio.Lock()

    def list_tasks(self) -> list[TaskRecord]:
        return list(reversed(list(self._tasks.values())))

    def get_task(self, task_id: str) -> TaskRecord | None:
        return self._tasks.get(task_id)

    async def _set_state(self, state: AgentState, message: str = "") -> None:
        self.state = state
        await self._emit(
            WSEvent(
                type="status",
                payload={
                    "state": state.value,
                    "message": message,
                    "task_id": self.active_task_id,
                },
            )
        )

    def _audit(
        self,
        *,
        actor: str,
        action: str,
        target: str | None = None,
        permission_tier: str | None = None,
        approved_by_user: bool | None = None,
        result: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        if self.audit_log is None:
            return
        try:
            self.audit_log.record(
                actor=actor,
                action=action,
                target=target,
                permission_tier=permission_tier,
                approved_by_user=approved_by_user,
                result=result,
                details=details,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Failed to write audit log row for action=%s", action)

    def _persist_task(self, record: TaskRecord, conversation_id: str | None = None) -> None:
        if self.memory is None:
            return
        try:
            self.memory.save_task(
                task_id=record.id,
                conversation_id=conversation_id,
                user_instruction=record.user_instruction,
                status=record.status.value,
                started_at=record.started_at,
                completed_at=record.completed_at,
                error=record.error,
            )
        except Exception:  # noqa: BLE001
            logger.exception("Failed to persist task %s", record.id)

    async def submit(
        self,
        instruction: str,
        *,
        conversation_id: str | None = None,
        mode: str = "default",
        user_language: str = "en",
        response_language_pref: str = "auto",
    ) -> TaskRecord:
        cleaned = instruction.strip()
        if not cleaned:
            raise ValueError("Instruction must not be empty.")

        async with self._lock:
            self._check_idle()
            task_id = str(uuid.uuid4())
            record = TaskRecord(id=task_id, user_instruction=cleaned, status=TaskStatus.PLANNED)
            self._tasks[task_id] = record
            self.active_task_id = task_id

            if self.memory is not None and conversation_id:
                self.memory.add_message(conversation_id, "user", cleaned)
            self._persist_task(record, conversation_id=conversation_id)

            self._audit(
                actor="user",
                action="task_submitted",
                target=task_id,
                result="accepted",
                details={"instruction": cleaned[:500], "mode": mode, "language": user_language},
            )

            reply_lang = resolve_reply_language(user_language, response_language_pref)
            runner = asyncio.create_task(
                self._run_task(
                    task_id,
                    conversation_id=conversation_id,
                    mode=mode,
                    reply_language=reply_lang,
                ),
                name=f"jarvis-task-{task_id[:8]}",
            )
            self._runners[task_id] = runner
            return record

    async def submit_plan(
        self,
        label: str,
        plan: TaskPlan,
        *,
        conversation_id: str | None = None,
    ) -> TaskRecord:
        """Execute a pre-validated reusable workflow plan through full permission gating."""
        async with self._lock:
            self._check_idle()
            task_id = str(uuid.uuid4())
            record = TaskRecord(
                id=task_id,
                user_instruction=label,
                goal=plan.goal,
                status=TaskStatus.PLANNED,
            )
            self._tasks[task_id] = record
            self.active_task_id = task_id
            self._persist_task(record, conversation_id=conversation_id)
            runner = asyncio.create_task(
                self._run_task(
                    task_id,
                    conversation_id=conversation_id,
                    preplanned=plan,
                ),
                name=f"jarvis-wf-{task_id[:8]}",
            )
            self._runners[task_id] = runner
            return record

    def _check_idle(self) -> None:
        if self.active_task_id is not None:
            active = self._tasks.get(self.active_task_id)
            if active and active.status in (TaskStatus.PLANNED, TaskStatus.RUNNING):
                raise RuntimeError(
                    "Another task is currently running. Wait for it or press STOP first."
                )

    async def cancel(self, task_id: str) -> tuple[bool, TaskRecord | None]:
        record = self._tasks.get(task_id)
        if record is None:
            return False, None

        if self.permissions is not None:
            self.permissions.clear_task(task_id)

        runner = self._runners.get(task_id)
        if runner and not runner.done():
            runner.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await runner
            return True, self._tasks[task_id]

        return False, record

    async def shutdown(self) -> None:
        for task_id in list(self._runners.keys()):
            if self.permissions is not None:
                self.permissions.clear_task(task_id)
            runner = self._runners[task_id]
            if not runner.done():
                runner.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await runner

    async def _run_task(
        self,
        task_id: str,
        *,
        conversation_id: str | None = None,
        mode: str = "default",
        reply_language: str = "en",
        preplanned: TaskPlan | None = None,
    ) -> None:
        record = self._tasks[task_id]
        record.status = TaskStatus.RUNNING
        record.started_at = utc_now_iso()
        self._persist_task(record, conversation_id=conversation_id)

        try:
            if preplanned is not None:
                plan = preplanned
                active_model = "workflow"
            else:
                await self._set_state(AgentState.PLANNING, f"Planning task ({mode} mode)...")
                notes = self.memory.list_notes(limit=10) if self.memory else []
                history = (
                    self.memory.list_messages(conversation_id, limit=8)
                    if (self.memory and conversation_id)
                    else []
                )
                plan, active_model = await self.planner.create_plan(
                    record.user_instruction,
                    mode=mode,
                    memory_notes=notes,
                    recent_messages=history,
                    response_language=reply_language,
                )

            record.goal = plan.goal
            if plan.clarifying_question and not plan.steps:
                record.clarifying_question = plan.clarifying_question
                record.summary = plan.clarifying_question
                record.status = TaskStatus.COMPLETED
                record.completed_at = utc_now_iso()
                self._persist_task(record, conversation_id=conversation_id)
                if self.memory is not None and conversation_id:
                    self.memory.add_message(conversation_id, "assistant", plan.clarifying_question)
                await self._emit(
                    WSEvent(
                        type="clarification_request",
                        payload={"task_id": task_id, "question": plan.clarifying_question},
                    )
                )
                await self._emit(
                    WSEvent(
                        type="assistant_message",
                        payload={
                            "task_id": task_id,
                            "content": plan.clarifying_question,
                            "partial": False,
                        },
                    )
                )
                await self._emit(
                    WSEvent(
                        type="task_complete",
                        payload={
                            "task_id": task_id,
                            "status": record.status.value,
                            "summary": record.summary,
                        },
                    )
                )
                await self._set_state(AgentState.IDLE, "Waiting for clarification")
                return

            record.steps = [
                TaskStepRecord(
                    id=step.id,
                    idx=idx,
                    tool_name=step.tool,
                    args=step.args,
                    expected_outcome=step.expected_outcome,
                )
                for idx, step in enumerate(plan.steps)
            ]

            await self._emit(
                WSEvent(
                    type="plan",
                    payload={
                        "task_id": task_id,
                        "goal": plan.goal,
                        "model": active_model,
                        "steps": [step.model_dump() for step in record.steps],
                    },
                )
            )

            summaries: list[str] = []

            for step in record.steps:
                tier = self._get_tool_tier(step.tool_name)
                approved_flag: bool | None = None

                # 1. Permission gate
                if self.permissions is not None and self.permissions.requires_approval(
                    task_id, tier
                ):
                    await self._set_state(
                        AgentState.WAITING_PERMISSION,
                        f"Awaiting permission for '{step.tool_name}' ({tier.value})",
                    )
                    approved, reason = await self.permissions.request_approval(
                        task_id=task_id,
                        step_id=step.id,
                        tool_name=step.tool_name,
                        args=step.args,
                        tier=tier,
                        reason=step.expected_outcome or f"Execute {step.tool_name}",
                    )
                    approved_flag = approved
                    self._audit(
                        actor="user",
                        action="permission_decision",
                        target=step.tool_name,
                        permission_tier=tier.value,
                        approved_by_user=approved,
                        result=reason,
                        details={"task_id": task_id, "step_id": step.id, "args": step.args},
                    )
                    if not approved:
                        step.status = StepStatus.SKIPPED
                        step.error = f"Permission denied: {reason}"
                        step.completed_at = utc_now_iso()
                        await self._emit(
                            WSEvent(
                                type="step_result",
                                payload={
                                    "task_id": task_id,
                                    "step_id": step.id,
                                    "tool": step.tool_name,
                                    "success": False,
                                    "result": {},
                                    "error": step.error,
                                    "evidence": None,
                                },
                            )
                        )
                        await self._fail_task(
                            record,
                            "PERMISSION_DENIED",
                            f"Stopped before '{step.tool_name}': {reason}",
                            conversation_id=conversation_id,
                        )
                        return

                # 2. Execute tool (bounded retry with backoff for safe READ tools only)
                await self._set_state(AgentState.EXECUTING, f"Executing: {step.tool_name}")
                step.status = StepStatus.RUNNING
                step.started_at = utc_now_iso()
                await self._emit(
                    WSEvent(
                        type="step_start",
                        payload={
                            "task_id": task_id,
                            "step_id": step.id,
                            "tool": step.tool_name,
                            "args": step.args,
                        },
                    )
                )

                attempts = self.max_step_retries + 1 if tier == PermissionTier.READ else 1
                result = await self.registry.execute(step.tool_name, step.args)
                for attempt in range(1, attempts):
                    if result.success:
                        break
                    await asyncio.sleep(0.25 * attempt)
                    result = await self.registry.execute(step.tool_name, step.args)

                # 3. Verify outcome
                verification = await self.verifier.verify(step.tool_name, step.args, result)
                step.completed_at = utc_now_iso()
                step_ok = result.success and verification.passed
                step.result = result
                step.status = StepStatus.SUCCESS if step_ok else StepStatus.FAILED
                step.error = (
                    result.error
                    if not result.success
                    else (None if verification.passed else verification.evidence)
                )
                evidence_text = verification.evidence or result.evidence

                self._audit(
                    actor="agent",
                    action=step.tool_name,
                    target=step.id,
                    permission_tier=tier.value,
                    approved_by_user=approved_flag,
                    result="success" if step_ok else "failed",
                    details={
                        "task_id": task_id,
                        "args": step.args,
                        "evidence": evidence_text,
                        "error": step.error,
                    },
                )

                await self._emit(
                    WSEvent(
                        type="step_result",
                        payload={
                            "task_id": task_id,
                            "step_id": step.id,
                            "tool": step.tool_name,
                            "success": step_ok,
                            "result": result.data,
                            "error": step.error,
                            "evidence": evidence_text,
                        },
                    )
                )

                if not step_ok:
                    err_msg = step.error or f"Step '{step.id}' failed verification."
                    await self._fail_task(
                        record, "STEP_FAILED", err_msg, conversation_id=conversation_id
                    )
                    return

                summaries.append(
                    self._summarize_step(step.tool_name, result.data, evidence_text)
                )

            record.status = TaskStatus.COMPLETED
            joined = " ".join(s for s in summaries if s).strip()
            record.summary = joined or f"Completed: {plan.goal}"
            spoken = (plan.spoken_summary or "").strip() or record.summary
            record.completed_at = utc_now_iso()
            self._persist_task(record, conversation_id=conversation_id)
            if self.memory is not None and conversation_id:
                self.memory.add_message(conversation_id, "assistant", record.summary)

            await self._emit(
                WSEvent(
                    type="assistant_message",
                    payload={
                        "task_id": task_id,
                        "content": record.summary,
                        "spoken_content": spoken,
                        "language": reply_language,
                        "partial": False,
                    },
                )
            )
            await self._emit(
                WSEvent(
                    type="task_complete",
                    payload={
                        "task_id": task_id,
                        "status": record.status.value,
                        "summary": record.summary,
                    },
                )
            )
            await self._set_state(AgentState.COMPLETED, record.summary)

        except asyncio.CancelledError:
            record.status = TaskStatus.CANCELLED
            record.error = "Task cancelled by user (Emergency STOP)."
            record.completed_at = utc_now_iso()
            self._persist_task(record, conversation_id=conversation_id)
            for step in record.steps:
                if step.status == StepStatus.RUNNING:
                    step.status = StepStatus.FAILED
                    step.error = "Cancelled by user."
                    step.completed_at = utc_now_iso()
                elif step.status == StepStatus.PENDING:
                    step.status = StepStatus.SKIPPED
            self._audit(actor="user", action="task_cancelled", target=task_id, result="cancelled")
            await self._emit(
                WSEvent(
                    type="task_complete",
                    payload={
                        "task_id": task_id,
                        "status": record.status.value,
                        "summary": record.error,
                    },
                )
            )
            await self._set_state(AgentState.CANCELLED, record.error)
            raise

        except PlannerUnavailableError as exc:
            await self._fail_task(
                record, "OLLAMA_UNAVAILABLE", str(exc), conversation_id=conversation_id
            )

        except PlanningError as exc:
            await self._fail_task(
                record, "PLANNING_FAILED", str(exc), conversation_id=conversation_id
            )

        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled task error for %s", task_id)
            await self._fail_task(
                record,
                "INTERNAL_ERROR",
                f"Unexpected error: {exc}",
                conversation_id=conversation_id,
            )

        finally:
            if self.permissions is not None:
                self.permissions.clear_task(task_id)
            if self.active_task_id == task_id:
                self.active_task_id = None
            self._runners.pop(task_id, None)

    def _get_tool_tier(self, tool_name: str) -> PermissionTier:
        if self.registry.has(tool_name):
            return self.registry.get(tool_name).permission_tier
        return PermissionTier.WRITE

    async def _fail_task(
        self,
        record: TaskRecord,
        code: str,
        message: str,
        *,
        conversation_id: str | None = None,
    ) -> None:
        record.status = TaskStatus.FAILED
        record.error = message
        record.summary = message
        record.completed_at = utc_now_iso()
        self._persist_task(record, conversation_id=conversation_id)
        await self._emit(
            WSEvent(
                type="error",
                payload={"task_id": record.id, "code": code, "message": message},
            )
        )
        await self._emit(
            WSEvent(
                type="task_complete",
                payload={
                    "task_id": record.id,
                    "status": record.status.value,
                    "summary": message,
                },
            )
        )
        await self._set_state(AgentState.FAILED, message)

    @staticmethod
    def _summarize_step(tool_name: str, data: dict[str, Any], evidence: str | None) -> str:
        if tool_name == "echo" and data.get("message"):
            return str(data["message"])
        if tool_name == "launch_app" and data.get("app_name"):
            return f"Opened {data['app_name']} (PID {data.get('pid')})."
        return evidence or ""
