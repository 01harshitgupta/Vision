"""Tests for /voice REST endpoints including multilingual metadata and /voice/interrupt."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from main import create_app
from security.audit_log import AuditLog
from voice.stt import TranscriptionResult
from voice.vad import encode_wav_pcm16


class FakeSTT:
    model_name = "base"

    def status(self) -> dict[str, object]:
        return {
            "engine": "faster-whisper",
            "available": True,
            "model": "base",
            "loaded": False,
            "multilingual": True,
        }

    def set_model(self, model_name: str) -> None:
        self.model_name = model_name

    def unload(self) -> None:
        return None

    async def transcribe_wav(
        self,
        wav_bytes: bytes,
        *,
        language_mode: str = "auto",
        wake_phrases: list[str] | None = None,
        exit_phrases: list[str] | None = None,
    ) -> TranscriptionResult:
        return TranscriptionResult(
            text="Chrome kholo",
            normalized_text="Chrome kholo",
            language="hi",
            language_tag="hinglish",
            script="latin",
            duration_seconds=1.2,
            speech_detected=True,
            is_interruption=False,
            is_wake_word=False,
            is_exit_phrase=False,
        )


class FakeTTS:
    def status(self, *, online_tts_enabled: bool = False) -> dict[str, object]:
        return {
            "engine": "piper",
            "available": True,
            "piper_model": "hi_IN-test.onnx",
            "online_tts_enabled": online_tts_enabled,
        }

    async def synthesize_audio(
        self,
        text: str,
        *,
        language: str = "en",
        online_tts_enabled: bool = False,
    ) -> tuple[bytes, str, str]:
        samples = np.zeros(1600, dtype=np.float32)
        return encode_wav_pcm16(samples, 16000), "audio/wav", "piper"


def test_voice_status_transcribe_speak_and_interrupt(tmp_path: Path) -> None:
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
        assert body["stt"]["multilingual"] is True
        assert body["tts"]["engine"] == "piper"
        assert body["tts"]["online_tts_enabled"] is False

        empty = client.post("/voice/transcribe", content=b"")
        assert empty.status_code == 400

        wav = encode_wav_pcm16(np.zeros(1600, dtype=np.float32), 16000)
        tr = client.post("/voice/transcribe", content=wav, headers={"Content-Type": "audio/wav"})
        assert tr.status_code == 200
        assert tr.json()["text"] == "Chrome kholo"
        assert tr.json()["language_tag"] == "hinglish"
        assert tr.json()["speech_detected"] is True

        sp = client.post("/voice/speak", json={"text": "Chrome open kar raha hoon."})
        assert sp.status_code == 200
        assert sp.headers["content-type"] == "audio/wav"
        assert sp.headers["x-jarvis-tts-engine"] == "piper"
        assert sp.content[:4] == b"RIFF"

        inter = client.post("/voice/interrupt?lang=hinglish")
        assert inter.status_code == 200
        assert "rok diya" in inter.json()["reply"].lower()

        blank = client.post("/voice/speak", json={"text": ""})
        assert blank.status_code == 422
