"""Task orchestrator: state machine, execution, cancellation, and WS event emission."""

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
    StepStatus,
    TaskRecord,
    TaskStatus,
    TaskStepRecord,
    WSEvent,
    utc_now_iso,
)
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

EventEmitter = Callable[[WSEvent], Awaitable[None]]


class TaskOrchestrator:
    """Executes one task at a time with full cancellation support."""

    def __init__(
        self,
        planner: Planner,
        registry: ToolRegistry,
        emit_event: EventEmitter,
    ) -> None:
        self.planner = planner
        self.registry = registry
        self._emit = emit_event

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

    async def submit(self, instruction: str) -> TaskRecord:
        cleaned = instruction.strip()
        if not cleaned:
            raise ValueError("Instruction must not be empty.")

        async with self._lock:
            if self.active_task_id is not None:
                active = self._tasks.get(self.active_task_id)
                if active and active.status in (TaskStatus.PLANNED, TaskStatus.RUNNING):
                    raise RuntimeError(
                        "Another task is currently running. Wait for it or press STOP first."
                    )

            task_id = str(uuid.uuid4())
            record = TaskRecord(id=task_id, user_instruction=cleaned, status=TaskStatus.PLANNED)
            self._tasks[task_id] = record
            self.active_task_id = task_id

            runner = asyncio.create_task(self._run_task(task_id), name=f"jarvis-task-{task_id[:8]}")
            self._runners[task_id] = runner
            return record

    async def cancel(self, task_id: str) -> tuple[bool, TaskRecord | None]:
        record = self._tasks.get(task_id)
        if record is None:
            return False, None

        runner = self._runners.get(task_id)
        if runner and not runner.done():
            runner.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await runner
            return True, self._tasks[task_id]

        return False, record

    async def shutdown(self) -> None:
        """Cancel any active task cleanly when shutting down."""
        for task_id in list(self._runners.keys()):
            runner = self._runners[task_id]
            if not runner.done():
                runner.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await runner

    async def _run_task(self, task_id: str) -> None:
        record = self._tasks[task_id]
        record.status = TaskStatus.RUNNING
        record.started_at = utc_now_iso()

        try:
            await self._set_state(AgentState.PLANNING, "Planning task with local model...")
            plan, active_model = await self.planner.create_plan(record.user_instruction)

            record.goal = plan.goal
            if plan.clarifying_question and not plan.steps:
                record.clarifying_question = plan.clarifying_question
                record.summary = plan.clarifying_question
                record.status = TaskStatus.COMPLETED
                record.completed_at = utc_now_iso()
                await self._emit(
                    WSEvent(
                        type="clarification_request",
                        payload={
                            "task_id": task_id,
                            "question": plan.clarifying_question,
                        },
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

            await self._set_state(AgentState.EXECUTING, f"Executing: {plan.goal}")
            summaries: list[str] = []

            for step in record.steps:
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

                result = await self.registry.execute(step.tool_name, step.args)
                step.completed_at = utc_now_iso()
                step.result = result
                step.status = StepStatus.SUCCESS if result.success else StepStatus.FAILED
                step.error = result.error

                await self._emit(
                    WSEvent(
                        type="step_result",
                        payload={
                            "task_id": task_id,
                            "step_id": step.id,
                            "tool": step.tool_name,
                            "success": result.success,
                            "result": result.data,
                            "error": result.error,
                            "evidence": result.evidence,
                        },
                    )
                )

                if not result.success:
                    record.status = TaskStatus.FAILED
                    record.error = result.error or f"Step '{step.id}' failed."
                    record.completed_at = utc_now_iso()
                    await self._emit(
                        WSEvent(
                            type="error",
                            payload={
                                "task_id": task_id,
                                "code": "STEP_FAILED",
                                "message": record.error,
                            },
                        )
                    )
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
                    await self._set_state(AgentState.FAILED, record.error)
                    return

                summaries.append(self._summarize_step(step.tool_name, result.data, result.evidence))

            record.status = TaskStatus.COMPLETED
            joined = " ".join(s for s in summaries if s).strip()
            record.summary = joined or f"Completed: {plan.goal}"
            record.completed_at = utc_now_iso()

            await self._emit(
                WSEvent(
                    type="assistant_message",
                    payload={
                        "task_id": task_id,
                        "content": record.summary,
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
            for step in record.steps:
                if step.status == StepStatus.RUNNING:
                    step.status = StepStatus.FAILED
                    step.error = "Cancelled by user."
                    step.completed_at = utc_now_iso()
                elif step.status == StepStatus.PENDING:
                    step.status = StepStatus.SKIPPED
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
            await self._fail_task(record, "OLLAMA_UNAVAILABLE", str(exc))

        except PlanningError as exc:
            await self._fail_task(record, "PLANNING_FAILED", str(exc))

        except Exception as exc:  # noqa: BLE001 - guarantee clean terminal state
            logger.exception("Unhandled task error for %s", task_id)
            await self._fail_task(record, "INTERNAL_ERROR", f"Unexpected error: {exc}")

        finally:
            if self.active_task_id == task_id:
                self.active_task_id = None
            self._runners.pop(task_id, None)

    async def _fail_task(self, record: TaskRecord, code: str, message: str) -> None:
        record.status = TaskStatus.FAILED
        record.error = message
        record.summary = message
        record.completed_at = utc_now_iso()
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
