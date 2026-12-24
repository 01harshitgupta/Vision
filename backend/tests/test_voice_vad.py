"""Tests for pure-NumPy PCM16 WAV codec and EnergyVAD."""

from __future__ import annotations

import numpy as np
import pytest

from voice.vad import EnergyVAD, decode_wav_pcm16, encode_wav_pcm16


def test_wav_pcm16_roundtrip() -> None:
    sr = 16000
    t = np.linspace(0.0, 0.25, int(sr * 0.25), endpoint=False)
    sine = (0.3 * np.sin(2 * np.pi * 440.0 * t)).astype(np.float32)

    raw = encode_wav_pcm16(sine, sr)
    decoded, out_sr = decode_wav_pcm16(raw)

    assert out_sr == sr
    assert decoded.shape == sine.shape
    assert np.allclose(decoded, sine, atol=1e-3)


def test_decode_rejects_invalid_wav() -> None:
    with pytest.raises(ValueError, match="Invalid WAV"):
        decode_wav_pcm16(b"not a real wav")


def test_vad_detects_silence_and_trims_speech() -> None:
    sr = 16000
    vad = EnergyVAD(rms_threshold=0.02, frame_ms=30, pad_ms=60, min_speech_frames=3)

    silence = np.zeros(int(sr * 1.0), dtype=np.float32)
    res_silent = vad.analyze_and_trim(silence, sr)
    assert res_silent.speech_detected is False
    assert res_silent.trimmed_duration_seconds == 0.0

    # 0.5s silence + 0.3s tone + 0.5s silence
    t = np.linspace(0.0, 0.3, int(sr * 0.3), endpoint=False)
    tone = (0.2 * np.sin(2 * np.pi * 300.0 * t)).astype(np.float32)
    pad = np.zeros(int(sr * 0.5), dtype=np.float32)
    clip = np.concatenate([pad, tone, pad])

    res_speech = vad.analyze_and_trim(clip, sr)
    assert res_speech.speech_detected is True
    assert 0.3 <= res_speech.trimmed_duration_seconds < 0.6
    assert res_speech.duration_seconds == pytest.approx(1.3, abs=0.01)
