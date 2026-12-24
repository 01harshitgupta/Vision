"""Voice endpoints: multilingual status, STT + wake/interrupt detection, TTS, interrupt."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from agent.orchestrator import TaskOrchestrator
from agent.schemas import SpeakRequest, TranscriptionResponse, VoiceStatusResponse
from services.settings_service import SettingsService
from voice.multilingual import quick_reply
from voice.stt import SpeechToText, SpeechToTextError
from voice.tts import TextToSpeech, TextToSpeechError
from voice.wakeword import WakeWordDetector

router = APIRouter(prefix="/voice", tags=["voice"])

_MAX_WAV_BYTES = 10 * 1024 * 1024  # 10 MB (~5 min of 16 kHz mono PCM16)


@router.get("/status", response_model=VoiceStatusResponse)
async def voice_status(request: Request) -> VoiceStatusResponse:
    stt: SpeechToText = request.app.state.stt
    tts: TextToSpeech = request.app.state.tts
    wakeword: WakeWordDetector = request.app.state.wakeword
    settings_svc: SettingsService | None = getattr(request.app.state, "settings_service", None)
    online_enabled = bool(settings_svc.get()["online_tts_enabled"]) if settings_svc else False
    return VoiceStatusResponse(
        stt=stt.status(),
        tts=tts.status(online_tts_enabled=online_enabled),
        wakeword=wakeword.status(),
    )


@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(request: Request) -> TranscriptionResponse:
    wav_bytes = await request.body()
    if not wav_bytes:
        raise HTTPException(status_code=400, detail="Empty audio payload.")
    if len(wav_bytes) > _MAX_WAV_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Audio payload exceeds maximum size of {_MAX_WAV_BYTES // (1024 * 1024)} MB.",
        )

    stt: SpeechToText = request.app.state.stt
    settings_svc: SettingsService | None = getattr(request.app.state, "settings_service", None)
    cfg = settings_svc.get() if settings_svc else {}
    lang_mode = str(cfg.get("stt_language_mode", "auto"))
    wake_phrases = cfg.get("wake_phrases")
    exit_phrases = cfg.get("exit_phrases")

    try:
        result = await stt.transcribe_wav(
            wav_bytes,
            language_mode=lang_mode,
            wake_phrases=wake_phrases,
            exit_phrases=exit_phrases,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SpeechToTextError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return TranscriptionResponse(
        text=result.text,
        normalized_text=getattr(result, "normalized_text", result.text),
        language=result.language,
        language_tag=getattr(result, "language_tag", "en"),
        script=getattr(result, "script", "latin"),
        duration_seconds=round(result.duration_seconds, 3),
        speech_detected=result.speech_detected,
        is_interruption=getattr(result, "is_interruption", False),
        is_wake_word=getattr(result, "is_wake_word", False),
        is_exit_phrase=getattr(result, "is_exit_phrase", False),
        command_after_wake=getattr(result, "command_after_wake", None),
    )


@router.post("/speak")
async def speak_text(body: SpeakRequest, request: Request) -> Response:
    tts: TextToSpeech = request.app.state.tts
    settings_svc: SettingsService | None = getattr(request.app.state, "settings_service", None)
    cfg = settings_svc.get() if settings_svc else {}
    online_enabled = bool(cfg.get("online_tts_enabled", False))
    pref_lang = str(cfg.get("response_language", "auto"))
    target_lang = body.language or (pref_lang if pref_lang in ("hi", "en") else "en")

    try:
        if hasattr(tts, "synthesize_audio"):
            audio_bytes, media_type, engine = await tts.synthesize_audio(
                body.text,
                language=target_lang,
                online_tts_enabled=online_enabled,
            )
        else:
            audio_bytes, engine = await tts.synthesize_wav(body.text)
            media_type = "audio/wav"
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TextToSpeechError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return Response(
        content=audio_bytes,
        media_type=media_type,
        headers={"X-JARVIS-TTS-Engine": engine},
    )


@router.post("/interrupt")
async def interrupt_active_task(request: Request) -> dict[str, object]:
    """Cancel any active task immediately (independent of LLM) and return a short reply."""
    orchestrator: TaskOrchestrator = request.app.state.orchestrator
    settings_svc: SettingsService | None = getattr(request.app.state, "settings_service", None)
    pref_lang = str(settings_svc.get().get("response_language", "auto")) if settings_svc else "auto"

    lang = request.query_params.get("lang", "en")
    cancelled = False
    if orchestrator.active_task_id:
        cancelled, _ = await orchestrator.cancel(orchestrator.active_task_id)

    return {
        "cancelled": cancelled,
        "reply": quick_reply("interrupt", lang, pref_lang),
    }
