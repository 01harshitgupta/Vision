"""Command submission endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from agent.orchestrator import TaskOrchestrator
from agent.schemas import CommandRequest, CommandResponse

router = APIRouter()


@router.post("/commands", response_model=CommandResponse, status_code=202)
async def submit_command(body: CommandRequest, request: Request) -> CommandResponse:
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    try:
        task = await orchestrator.submit(
            body.instruction,
            conversation_id=body.conversation_id,
            mode=body.mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return CommandResponse(task_id=task.id, status=task.status)
