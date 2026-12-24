"""Local offline Text-to-Speech: Piper ONNX primary, Windows SAPI5 offline fallback."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import logging
import sys
import tempfile
import threading
import wave
from pathlib import Path

logger = logging.getLogger(__name__)


class TextToSpeechError(Exception):
    """Raised when no offline TTS engine is available or synthesis fails."""


class TextToSpeech:
    """Synthesizes speech offline to WAV bytes using Piper ONNX or Windows SAPI5."""

    def __init__(self, voices_dir: str | Path) -> None:
        self.voices_dir = Path(voices_dir)
        self._piper_voice = None
        self._piper_model_path: Path | None = None
        self._lock = threading.Lock()

    def _find_piper_model(self) -> Path | None:
        if not self.voices_dir.exists():
            return None
        for onnx_file in sorted(self.voices_dir.glob("*.onnx")):
            config_file = Path(f"{onnx_file}.json")
            if config_file.is_file():
                return onnx_file
        return None

    @staticmethod
    def _piper_package_available() -> bool:
        return (
            importlib.util.find_spec("piper_tts") is not None
            or importlib.util.find_spec("piper") is not None
        )

    @staticmethod
    def _sapi5_available() -> bool:
        return sys.platform == "win32" and importlib.util.find_spec("win32com.client") is not None

    def active_engine(self) -> str:
        if self._piper_package_available() and self._find_piper_model() is not None:
            return "piper"
        if self._sapi5_available():
            return "sapi5"
        return "unavailable"

    def status(self) -> dict[str, object]:
        model = self._find_piper_model()
        engine = self.active_engine()
        return {
            "engine": engine,
            "available": engine != "unavailable",
            "voices_dir": str(self.voices_dir),
            "piper_installed": self._piper_package_available(),
            "piper_model": model.name if model else None,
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
    def _synthesize_sapi5(text: str) -> bytes:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = Path(tmp.name)

            stream = win32com.client.Dispatch("SAPI.SpFileStream")
            # SSFMCreateForWrite = 3
            stream.Open(str(tmp_path), 3)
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

    def _synthesize_sync(self, text: str) -> tuple[bytes, str]:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Text to synthesize must not be empty.")

        engine = self.active_engine()
        if engine == "piper":
            model_path = self._find_piper_model()
            if model_path is None:
                raise TextToSpeechError("Piper voice model disappeared.")
            try:
                return self._synthesize_piper(cleaned, model_path), "piper"
            except Exception as exc:  # noqa: BLE001
                logger.warning("Piper synthesis failed, checking SAPI5 fallback: %s", exc)
                if self._sapi5_available():
                    return self._synthesize_sapi5(cleaned), "sapi5"
                raise TextToSpeechError(f"Piper synthesis failed: {exc}") from exc

        if engine == "sapi5":
            try:
                return self._synthesize_sapi5(cleaned), "sapi5"
            except Exception as exc:  # noqa: BLE001
                raise TextToSpeechError(f"Windows SAPI5 synthesis failed: {exc}") from exc

        raise TextToSpeechError(
            "No offline TTS engine available. Place a Piper .onnx + .onnx.json voice model "
            f"in {self.voices_dir} or run on Windows with pywin32."
        )

    async def synthesize_wav(self, text: str) -> tuple[bytes, str]:
        return await asyncio.to_thread(self._synthesize_sync, text)
