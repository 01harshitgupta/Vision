"""Task inspection, cancellation, and tool catalog endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from agent.orchestrator import TaskOrchestrator
from agent.schemas import CancelResponse, TaskRecord, ToolSpec
from tools.registry import ToolRegistry

router = APIRouter()


@router.get("/tasks", response_model=list[TaskRecord])
async def list_tasks(request: Request) -> list[TaskRecord]:
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    return orchestrator.list_tasks()


@router.get("/tasks/{task_id}", response_model=TaskRecord)
async def get_task(task_id: str, request: Request) -> TaskRecord:
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    task = orchestrator.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return task


@router.post("/tasks/{task_id}/cancel", response_model=CancelResponse)
async def cancel_task(task_id: str, request: Request) -> CancelResponse:
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    cancelled, task = await orchestrator.cancel(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return CancelResponse(task_id=task.id, cancelled=cancelled, status=task.status)


@router.get("/tools", response_model=list[ToolSpec])
async def list_tools(request: Request) -> list[ToolSpec]:
    registry: ToolRegistry = request.app.state.registry
    return registry.list_specs()
