"""Multilingual TTS priority chain: Piper ONNX -> optional edge-tts -> Windows SAPI5."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import logging
import re
import sys
import tempfile
import threading
import wave
from pathlib import Path

logger = logging.getLogger(__name__)

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


class TextToSpeechError(Exception):
    """Raised when no TTS engine is available or synthesis fails."""


class TextToSpeech:
    """
    Synthesis priority:
    1. Piper ONNX (free offline voice in resources/voices/, Hindi preferred when applicable)
    2. edge-tts (optional online neural Hindi/English voice ONLY when explicitly enabled)
    3. Windows SAPI5 (reliable 100% offline fallback)
    """

    def __init__(self, voices_dir: str | Path) -> None:
        self.voices_dir = Path(voices_dir)
        self._piper_voice = None
        self._piper_model_path: Path | None = None
        self._lock = threading.Lock()

    def _list_piper_models(self) -> list[Path]:
        if not self.voices_dir.exists():
            return []
        models: list[Path] = []
        for onnx_file in sorted(self.voices_dir.glob("*.onnx")):
            if Path(f"{onnx_file}.json").is_file():
                models.append(onnx_file)
        return models

    def _find_piper_model(self, language: str = "en") -> Path | None:
        models = self._list_piper_models()
        if not models:
            return None
        if language in ("hi", "hinglish"):
            for m in models:
                lower = m.name.lower()
                if lower.startswith("hi_") or lower.startswith("hi-") or "hindi" in lower:
                    return m
        for m in models:
            lower = m.name.lower()
            if lower.startswith("en_") or lower.startswith("en-"):
                return m
        return models[0]

    @staticmethod
    def _piper_package_available() -> bool:
        return (
            importlib.util.find_spec("piper_tts") is not None
            or importlib.util.find_spec("piper") is not None
        )

    @staticmethod
    def _edge_tts_available() -> bool:
        return importlib.util.find_spec("edge_tts") is not None

    @staticmethod
    def _sapi5_available() -> bool:
        return sys.platform == "win32" and importlib.util.find_spec("win32com.client") is not None

    def active_engine(self, *, online_tts_enabled: bool = False, language: str = "en") -> str:
        if self._piper_package_available() and self._find_piper_model(language) is not None:
            return "piper"
        if online_tts_enabled and self._edge_tts_available():
            return "edge-tts"
        if self._sapi5_available():
            return "sapi5"
        return "unavailable"

    def status(self, *, online_tts_enabled: bool = False) -> dict[str, object]:
        model = self._find_piper_model("hi")
        engine = self.active_engine(online_tts_enabled=online_tts_enabled, language="hi")
        return {
            "engine": engine,
            "available": engine != "unavailable",
            "voices_dir": str(self.voices_dir),
            "piper_installed": self._piper_package_available(),
            "piper_model": model.name if model else None,
            "piper_models": [m.name for m in self._list_piper_models()],
            "edge_tts_installed": self._edge_tts_available(),
            "online_tts_enabled": online_tts_enabled,
            "sapi5_available": self._sapi5_available(),
        }

    def _ensure_piper_voice(self, model_path: Path):
        with self._lock:
            if self._piper_voice is not None and self._piper_model_path == model_path:
                return self._piper_voice
            try:
                from piper_tts import PiperVoice
            except ImportError:
                from piper import PiperVoice

            logger.info("Loading Piper ONNX voice from %s", model_path)
            self._piper_voice = PiperVoice.load(str(model_path))
            self._piper_model_path = model_path
            return self._piper_voice

    def _synthesize_piper(self, text: str, model_path: Path) -> bytes:
        voice = self._ensure_piper_voice(model_path)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            voice.synthesize(text, wav_file)
        return buf.getvalue()

    @staticmethod
    async def _synthesize_edge_tts(text: str, language: str) -> bytes:
        import edge_tts

        if language == "hi" or _DEVANAGARI_RE.search(text):
            voice = "hi-IN-SwaraNeural"
        elif language == "hinglish":
            voice = "en-IN-NeerjaNeural"
        else:
            voice = "en-IN-NeerjaNeural"

        communicate = edge_tts.Communicate(text, voice=voice)
        audio_chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio":
                data = chunk.get("data")
                if isinstance(data, bytes):
                    audio_chunks.append(data)
        audio = b"".join(audio_chunks)
        if not audio:
            raise TextToSpeechError("edge-tts returned empty audio stream.")
        return audio

    @staticmethod
    def _synthesize_sapi5(text: str) -> bytes:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = Path(tmp.name)

            stream = win32com.client.Dispatch("SAPI.SpFileStream")
            stream.Open(str(tmp_path), 3)  # SSFMCreateForWrite
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            speaker.AudioOutputStream = stream
            speaker.Speak(text)
            stream.Close()

            data = tmp_path.read_bytes()
            if not data:
                raise TextToSpeechError("SAPI5 produced empty WAV output.")
            return data
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
            pythoncom.CoUninitialize()

    async def synthesize_audio(
        self,
        text: str,
        *,
        language: str = "en",
        online_tts_enabled: bool = False,
    ) -> tuple[bytes, str, str]:
        """Return (audio_bytes, media_type, engine_name)."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Text to synthesize must not be empty.")

        # 1. Preferred: Piper offline ONNX voice
        if self._piper_package_available():
            model_path = self._find_piper_model(language)
            if model_path is not None:
                try:
                    wav = await asyncio.to_thread(self._synthesize_piper, cleaned, model_path)
                    return wav, "audio/wav", "piper"
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Piper failed, trying next TTS engine: %s", exc)

        # 2. Optional opt-in: edge-tts neural voices (requires internet)
        if online_tts_enabled and self._edge_tts_available():
            try:
                mp3 = await asyncio.wait_for(
                    self._synthesize_edge_tts(cleaned, language), timeout=15.0
                )
                return mp3, "audio/mpeg", "edge-tts"
            except Exception as exc:  # noqa: BLE001
                logger.warning("edge-tts failed, falling back to offline SAPI5: %s", exc)

        # 3. Reliable offline fallback: Windows SAPI5
        if self._sapi5_available():
            # Avoid silently skipping pure Devanagari text on English-only SAPI5
            speak_text = cleaned
            if _DEVANAGARI_RE.search(cleaned) and not re.search(r"[a-zA-Z]", cleaned):
                speak_text = "Task updated."
            try:
                wav = await asyncio.to_thread(self._synthesize_sapi5, speak_text)
                return wav, "audio/wav", "sapi5"
            except Exception as exc:  # noqa: BLE001
                raise TextToSpeechError(f"Windows SAPI5 synthesis failed: {exc}") from exc

        raise TextToSpeechError(
            "No TTS engine available. Install a Piper .onnx voice in "
            f"{self.voices_dir}, enable optional edge-tts, or run on Windows."
        )

    async def synthesize_wav(self, text: str) -> tuple[bytes, str]:
        """Backwards-compatible WAV helper (offline priority)."""
        data, _mime, engine = await self.synthesize_audio(
            text, language="en", online_tts_enabled=False
        )
        return data, engine
