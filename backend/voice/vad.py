"""Pure-NumPy energy/RMS Voice Activity Detection (zero C++ build dependencies)."""

from __future__ import annotations

import io
import wave
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class VadResult:
    samples: np.ndarray
    sample_rate: int
    speech_detected: bool
    duration_seconds: float
    trimmed_duration_seconds: float


def decode_wav_pcm16(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    """Decode WAV bytes into mono float32 samples in [-1, 1] and sample_rate."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            sample_rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except wave.Error as exc:
        raise ValueError(f"Invalid WAV audio data: {exc}") from exc

    if sample_width != 2:
        raise ValueError(f"Only 16-bit PCM WAV is supported (got {sample_width * 8}-bit).")
    if channels < 1:
        raise ValueError("WAV file has no audio channels.")
    if sample_rate <= 0:
        raise ValueError("WAV file has invalid sample rate.")

    pcm = np.frombuffer(frames, dtype=np.int16)
    if channels > 1:
        usable = (len(pcm) // channels) * channels
        pcm = pcm[:usable].reshape(-1, channels).mean(axis=1).astype(np.int16)

    samples = pcm.astype(np.float32) / 32768.0
    return samples, sample_rate


def encode_wav_pcm16(samples: np.ndarray, sample_rate: int) -> bytes:
    """Encode mono float32 samples [-1, 1] into 16-bit PCM WAV bytes."""
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


class EnergyVAD:
    """Lightweight RMS energy VAD to detect speech and trim leading/trailing silence."""

    def __init__(
        self,
        rms_threshold: float = 0.015,
        frame_ms: int = 30,
        pad_ms: int = 180,
        min_speech_frames: int = 3,
    ) -> None:
        self.rms_threshold = rms_threshold
        self.frame_ms = frame_ms
        self.pad_ms = pad_ms
        self.min_speech_frames = min_speech_frames

    def analyze_and_trim(self, samples: np.ndarray, sample_rate: int) -> VadResult:
        if samples.size == 0 or sample_rate <= 0:
            return VadResult(
                samples=np.zeros(0, dtype=np.float32),
                sample_rate=sample_rate or 16000,
                speech_detected=False,
                duration_seconds=0.0,
                trimmed_duration_seconds=0.0,
            )

        duration = samples.size / float(sample_rate)
        frame_len = max(1, int(sample_rate * self.frame_ms / 1000))
        num_frames = samples.size // frame_len
        if num_frames == 0:
            rms = float(np.sqrt(np.mean(samples * samples)))
            has = rms >= self.rms_threshold
            return VadResult(
                samples=samples if has else np.zeros(0, dtype=np.float32),
                sample_rate=sample_rate,
                speech_detected=has,
                duration_seconds=duration,
                trimmed_duration_seconds=duration if has else 0.0,
            )

        trimmed_len = num_frames * frame_len
        frames = samples[:trimmed_len].reshape(num_frames, frame_len)
        rms_values = np.sqrt(np.mean(frames * frames, axis=1))
        active_indices = np.flatnonzero(rms_values >= self.rms_threshold)

        if active_indices.size < self.min_speech_frames:
            return VadResult(
                samples=np.zeros(0, dtype=np.float32),
                sample_rate=sample_rate,
                speech_detected=False,
                duration_seconds=duration,
                trimmed_duration_seconds=0.0,
            )

        pad_samples = int(sample_rate * self.pad_ms / 1000)
        start = max(0, int(active_indices[0]) * frame_len - pad_samples)
        end = min(samples.size, (int(active_indices[-1]) + 1) * frame_len + pad_samples)
        sliced = samples[start:end]
        return VadResult(
            samples=sliced,
            sample_rate=sample_rate,
            speech_detected=True,
            duration_seconds=duration,
            trimmed_duration_seconds=sliced.size / float(sample_rate),
        )
