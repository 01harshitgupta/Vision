"""Multilingual CPU int8 Speech-to-Text via faster-whisper (lazy-loaded + Hinglish biasing)."""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import threading
import time
from dataclasses import dataclass

import numpy as np

from voice.multilingual import (
    MULTILINGUAL_INITIAL_PROMPT,
    analyze_transcript,
)
from voice.vad import EnergyVAD, decode_wav_pcm16

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    normalized_text: str
    language: str | None
    language_tag: str
    script: str
    duration_seconds: float
    speech_detected: bool
    is_interruption: bool = False
    is_wake_word: bool = False
    is_exit_phrase: bool = False
    command_after_wake: str | None = None


class SpeechToTextError(Exception):
    """Raised when STT engine is unavailable or fails to transcribe."""


class SpeechToText:
    """Lazy-loading multilingual wrapper around faster-whisper (CPU, int8)."""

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

    def set_model(self, model_name: str) -> None:
        cleaned = model_name.strip()
        if not cleaned or cleaned == self.model_name:
            return
        with self._lock:
            self.model_name = cleaned
            self._model = None
        logger.info("Switched Whisper model config to '%s' (lazy load on next use).", cleaned)

    def status(self) -> dict[str, object]:
        return {
            "engine": "faster-whisper" if self.package_available() else "unavailable",
            "available": self.package_available(),
            "model": self.model_name,
            "loaded": self.is_loaded,
            "compute_type": "int8",
            "device": "cpu",
            "multilingual": not self.model_name.endswith(".en"),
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

    def _transcribe_sync(
        self,
        wav_bytes: bytes,
        *,
        language_mode: str = "auto",
        wake_phrases: list[str] | None = None,
        exit_phrases: list[str] | None = None,
    ) -> TranscriptionResult:
        samples, sample_rate = decode_wav_pcm16(wav_bytes)
        vad_result = self.vad.analyze_and_trim(samples, sample_rate)
        if not vad_result.speech_detected:
            return TranscriptionResult(
                text="",
                normalized_text="",
                language=None,
                language_tag="en",
                script="latin",
                duration_seconds=vad_result.duration_seconds,
                speech_detected=False,
            )

        audio_16k = self._resample_to_16k(vad_result.samples, vad_result.sample_rate)
        model = self._ensure_model()

        # Respect explicit language override; auto/hinglish keep auto-detect + Hinglish vocab bias
        forced_lang: str | None = None
        if language_mode == "en":
            forced_lang = "en"
        elif language_mode == "hi":
            forced_lang = "hi"

        initial_prompt = (
            MULTILINGUAL_INITIAL_PROMPT if language_mode in ("auto", "hinglish", "hi") else None
        )

        try:
            segments, info = model.transcribe(
                audio_16k,
                language=forced_lang,
                initial_prompt=initial_prompt,
                beam_size=1,
                vad_filter=False,
            )
            raw_text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            whisper_lang = getattr(info, "language", None)
        except Exception as exc:  # noqa: BLE001
            raise SpeechToTextError(f"Transcription failed: {exc}") from exc

        self._last_used = time.monotonic()
        if not raw_text:
            return TranscriptionResult(
                text="",
                normalized_text="",
                language=whisper_lang,
                language_tag="en",
                script="latin",
                duration_seconds=vad_result.duration_seconds,
                speech_detected=False,
            )

        analysis = analyze_transcript(
            raw_text,
            whisper_language=whisper_lang,
            wake_phrases=wake_phrases,
            exit_phrases=exit_phrases,
        )
        return TranscriptionResult(
            text=analysis.normalized_text or raw_text,
            normalized_text=analysis.normalized_text,
            language=whisper_lang,
            language_tag=analysis.language_tag,
            script=analysis.script,
            duration_seconds=vad_result.duration_seconds,
            speech_detected=True,
            is_interruption=analysis.is_interruption,
            is_wake_word=analysis.is_wake_word,
            is_exit_phrase=analysis.is_exit_phrase,
            command_after_wake=analysis.command_after_wake,
        )

    async def transcribe_wav(
        self,
        wav_bytes: bytes,
        *,
        language_mode: str = "auto",
        wake_phrases: list[str] | None = None,
        exit_phrases: list[str] | None = None,
    ) -> TranscriptionResult:
        return await asyncio.to_thread(
            self._transcribe_sync,
            wav_bytes,
            language_mode=language_mode,
            wake_phrases=wake_phrases,
            exit_phrases=exit_phrases,
        )
