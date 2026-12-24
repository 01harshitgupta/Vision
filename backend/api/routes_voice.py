"""Voice endpoints: status, WAV transcription (STT + VAD), and offline TTS."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from agent.schemas import SpeakRequest, TranscriptionResponse, VoiceStatusResponse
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
    return VoiceStatusResponse(
        stt=stt.status(),
        tts=tts.status(),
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
    try:
        result = await stt.transcribe_wav(wav_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SpeechToTextError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return TranscriptionResponse(
        text=result.text,
        language=result.language,
        duration_seconds=round(result.duration_seconds, 3),
        speech_detected=result.speech_detected,
    )


@router.post("/speak")
async def speak_text(body: SpeakRequest, request: Request) -> Response:
    tts: TextToSpeech = request.app.state.tts
    try:
        wav_bytes, engine = await tts.synthesize_wav(body.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TextToSpeechError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers={"X-JARVIS-TTS-Engine": engine},
    )
