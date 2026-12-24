"""Command submission endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from agent.orchestrator import TaskOrchestrator
from agent.schemas import CommandRequest, CommandResponse
from services.settings_service import SettingsService
from voice.multilingual import detect_language_tag

router = APIRouter()


@router.post("/commands", response_model=CommandResponse, status_code=202)
async def submit_command(body: CommandRequest, request: Request) -> CommandResponse:
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    settings_svc: SettingsService | None = getattr(request.app.state, "settings_service", None)
    pref_lang = str(settings_svc.get().get("response_language", "auto")) if settings_svc else "auto"
    user_lang = (
        detect_language_tag(body.instruction)
        if body.language == "auto"
        else body.language
    )
    try:
        task = await orchestrator.submit(
            body.instruction,
            conversation_id=body.conversation_id,
            mode=body.mode,
            user_language=user_lang,
            response_language_pref=pref_lang,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return CommandResponse(task_id=task.id, status=task.status)
