"""REST routes for conversations, preferences, memory notes, and reusable workflows."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from agent.orchestrator import TaskOrchestrator
from agent.schemas import CommandResponse, PlanStep, TaskPlan
from memory.repository import MemoryRepository

router = APIRouter(tags=["memory"])


class PreferenceBody(BaseModel):
    value: str = Field(..., max_length=2000)


class MemoryNoteBody(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    kind: str = Field(default="fact", pattern="^(fact|preference|workflow_hint)$")


class WorkflowBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    steps: list[PlanStep] = Field(..., min_length=1)


@router.get("/conversations")
async def list_conversations(request: Request) -> list[dict[str, Any]]:
    repo: MemoryRepository = request.app.state.memory
    return repo.list_conversations()


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: str,
    request: Request,
    limit: int = Query(default=20, ge=1, le=200),
) -> list[dict[str, Any]]:
    repo: MemoryRepository = request.app.state.memory
    return repo.list_messages(conversation_id, limit=limit)


@router.get("/memory/preferences/{key}")
async def get_preference(key: str, request: Request) -> dict[str, str]:
    repo: MemoryRepository = request.app.state.memory
    item = repo.get_preference(key)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Preference '{key}' not found.")
    return item


@router.put("/memory/preferences/{key}")
async def set_preference(key: str, body: PreferenceBody, request: Request) -> dict[str, str]:
    repo: MemoryRepository = request.app.state.memory
    return repo.set_preference(key, body.value)


@router.delete("/memory/preferences/{key}")
async def delete_preference(key: str, request: Request) -> dict[str, bool]:
    repo: MemoryRepository = request.app.state.memory
    return {"deleted": repo.delete_preference(key)}


@router.get("/memory/notes")
async def list_notes(
    request: Request,
    query: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    repo: MemoryRepository = request.app.state.memory
    return repo.list_notes(query=query, limit=limit)


@router.post("/memory/notes", status_code=201)
async def create_note(body: MemoryNoteBody, request: Request) -> dict[str, Any]:
    repo: MemoryRepository = request.app.state.memory
    return repo.add_note(content=body.content, kind=body.kind)


@router.delete("/memory/notes/{note_id}")
async def delete_note(note_id: str, request: Request) -> dict[str, bool]:
    repo: MemoryRepository = request.app.state.memory
    deleted = repo.delete_note(note_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Memory note '{note_id}' not found.")
    return {"deleted": True}


@router.get("/workflows")
async def list_workflows(request: Request) -> list[dict[str, Any]]:
    repo: MemoryRepository = request.app.state.memory
    return repo.list_workflows()


@router.post("/workflows", status_code=201)
async def create_workflow(body: WorkflowBody, request: Request) -> dict[str, Any]:
    repo: MemoryRepository = request.app.state.memory
    try:
        return repo.create_workflow(
            name=body.name,
            description=body.description,
            steps=[step.model_dump() for step in body.steps],
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Workflow named '{body.name}' already exists.",
        ) from exc


@router.delete("/workflows/{workflow_id}")
async def delete_workflow(workflow_id: str, request: Request) -> dict[str, bool]:
    repo: MemoryRepository = request.app.state.memory
    deleted = repo.delete_workflow(workflow_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    return {"deleted": True}


@router.post("/workflows/{workflow_id}/run", response_model=CommandResponse, status_code=202)
async def run_workflow(workflow_id: str, request: Request) -> CommandResponse:
    repo: MemoryRepository = request.app.state.memory
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    wf = repo.get_workflow(workflow_id)
    if wf is None:
        raise HTTPException(status_code=404, detail=f"Workflow '{workflow_id}' not found.")
    plan = TaskPlan(
        goal=wf["description"] or wf["name"],
        steps=[PlanStep.model_validate(s) for s in wf["steps"]],
    )
    try:
        task = await orchestrator.submit_plan(f"Workflow: {wf['name']}", plan)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return CommandResponse(task_id=task.id, status=task.status)
