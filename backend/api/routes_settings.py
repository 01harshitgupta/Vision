"""REST endpoints for persistent JARVIS language & conversation settings."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from services.settings_service import SettingsService
from voice.stt import SpeechToText

router = APIRouter(tags=["settings"])


@router.get("/settings")
async def get_settings_route(request: Request) -> dict[str, Any]:
    service: SettingsService = request.app.state.settings_service
    return service.get()


@router.put("/settings")
async def update_settings_route(body: dict[str, Any], request: Request) -> dict[str, Any]:
    service: SettingsService = request.app.state.settings_service
    stt: SpeechToText = request.app.state.stt
    try:
        updated = service.update(body)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    # Switch configured Whisper model lazily if changed
    if stt.model_name != updated["whisper_model"]:
        stt.set_model(updated["whisper_model"])
    return updated
