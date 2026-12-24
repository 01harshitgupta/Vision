"""Tests for /voice REST endpoints."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from main import create_app
from security.audit_log import AuditLog
from voice.stt import TranscriptionResult
from voice.vad import encode_wav_pcm16


class FakeSTT:
    def status(self) -> dict[str, object]:
        return {"engine": "faster-whisper", "available": True, "model": "base", "loaded": False}

    def unload(self) -> None:
        return None

    async def transcribe_wav(self, wav_bytes: bytes) -> TranscriptionResult:
        return TranscriptionResult(
            text="open notepad",
            language="en",
            duration_seconds=1.2,
            speech_detected=True,
        )


class FakeTTS:
    def status(self) -> dict[str, object]:
        return {"engine": "piper", "available": True, "piper_model": "en_US-test.onnx"}

    async def synthesize_wav(self, text: str) -> tuple[bytes, str]:
        samples = np.zeros(1600, dtype=np.float32)
        return encode_wav_pcm16(samples, 16000), "piper"


def test_voice_status_transcribe_and_speak(tmp_path: Path) -> None:
    app = create_app(
        audit_log=AuditLog(tmp_path / "audit.db"),
        stt=FakeSTT(),  # type: ignore[arg-type]
        tts=FakeTTS(),  # type: ignore[arg-type]
    )
    with TestClient(app) as client:
        status = client.get("/voice/status")
        assert status.status_code == 200
        body = status.json()
        assert body["stt"]["engine"] == "faster-whisper"
        assert body["tts"]["engine"] == "piper"
        assert body["wakeword"]["enabled"] is False

        empty = client.post("/voice/transcribe", content=b"")
        assert empty.status_code == 400

        wav = encode_wav_pcm16(np.zeros(1600, dtype=np.float32), 16000)
        tr = client.post("/voice/transcribe", content=wav, headers={"Content-Type": "audio/wav"})
        assert tr.status_code == 200
        assert tr.json()["text"] == "open notepad"
        assert tr.json()["speech_detected"] is True

        sp = client.post("/voice/speak", json={"text": "Notepad is open."})
        assert sp.status_code == 200
        assert sp.headers["content-type"] == "audio/wav"
        assert sp.headers["x-jarvis-tts-engine"] == "piper"
        assert sp.content[:4] == b"RIFF"

        blank = client.post("/voice/speak", json={"text": ""})
        assert blank.status_code == 422
