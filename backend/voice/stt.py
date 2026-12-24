"""Local CPU int8 Speech-to-Text via faster-whisper (lazy-loaded with idle unload)."""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import threading
import time
from dataclasses import dataclass

import numpy as np

from voice.vad import EnergyVAD, decode_wav_pcm16

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    language: str | None
    duration_seconds: float
    speech_detected: bool


class SpeechToTextError(Exception):
    """Raised when STT engine is unavailable or fails to transcribe."""


class SpeechToText:
    """Lazy-loading wrapper around faster-whisper (CPU, int8)."""

    def __init__(
        self,
        model_name: str = "base",
        idle_unload_seconds: float = 300.0,
        vad: EnergyVAD | None = None,
    ) -> None:
        self.model_name = model_name
        self.idle_unload_seconds = idle_unload_seconds
        self.vad = vad or EnergyVAD()
        self._model = None
        self._last_used: float = 0.0
        self._lock = threading.Lock()

    @staticmethod
    def package_available() -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def status(self) -> dict[str, object]:
        return {
            "engine": "faster-whisper" if self.package_available() else "unavailable",
            "available": self.package_available(),
            "model": self.model_name,
            "loaded": self.is_loaded,
            "compute_type": "int8",
            "device": "cpu",
        }

    def unload(self) -> None:
        with self._lock:
            if self._model is not None:
                logger.info("Unloading faster-whisper model '%s' to free RAM.", self.model_name)
                self._model = None

    def unload_if_idle(self) -> bool:
        if (
            self._model is not None
            and self.idle_unload_seconds > 0
            and (time.monotonic() - self._last_used) >= self.idle_unload_seconds
        ):
            self.unload()
            return True
        return False

    def _ensure_model(self):
        with self._lock:
            if self._model is not None:
                self._last_used = time.monotonic()
                return self._model
            if not self.package_available():
                raise SpeechToTextError(
                    "faster-whisper is not installed. Run: pip install faster-whisper"
                )
            try:
                from faster_whisper import WhisperModel

                logger.info(
                    "Loading faster-whisper model '%s' (cpu, int8)...",
                    self.model_name,
                )
                self._model = WhisperModel(
                    self.model_name,
                    device="cpu",
                    compute_type="int8",
                )
                self._last_used = time.monotonic()
                return self._model
            except Exception as exc:  # noqa: BLE001
                raise SpeechToTextError(
                    f"Failed to load Whisper model '{self.model_name}': {exc}"
                ) from exc

    @staticmethod
    def _resample_to_16k(samples: np.ndarray, sample_rate: int) -> np.ndarray:
        if sample_rate == 16000 or samples.size == 0:
            return samples
        ratio = 16000.0 / float(sample_rate)
        target_len = max(1, int(round(samples.size * ratio)))
        x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        return np.interp(x_new, x_old, samples).astype(np.float32)

    def _transcribe_sync(self, wav_bytes: bytes) -> TranscriptionResult:
        samples, sample_rate = decode_wav_pcm16(wav_bytes)
        vad_result = self.vad.analyze_and_trim(samples, sample_rate)
        if not vad_result.speech_detected:
            return TranscriptionResult(
                text="",
                language=None,
                duration_seconds=vad_result.duration_seconds,
                speech_detected=False,
            )

        audio_16k = self._resample_to_16k(vad_result.samples, vad_result.sample_rate)
        model = self._ensure_model()

        try:
            segments, info = model.transcribe(audio_16k, beam_size=1, vad_filter=False)
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            language = getattr(info, "language", None)
        except Exception as exc:  # noqa: BLE001
            raise SpeechToTextError(f"Transcription failed: {exc}") from exc

        self._last_used = time.monotonic()
        return TranscriptionResult(
            text=text,
            language=language,
            duration_seconds=vad_result.duration_seconds,
            speech_detected=True,
        )

    async def transcribe_wav(self, wav_bytes: bytes) -> TranscriptionResult:
        return await asyncio.to_thread(self._transcribe_sync, wav_bytes)
