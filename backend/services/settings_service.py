"""SQLite-persisted runtime settings for multilingual voice & conversation modes."""

from __future__ import annotations

import json
from typing import Any

from memory.repository import MemoryRepository
from voice.multilingual import DEFAULT_EXIT_PHRASES, DEFAULT_WAKE_PHRASES

VALID_STT_MODES = {"auto", "en", "hi", "hinglish"}
VALID_RESPONSE_LANGS = {"auto", "hi", "en"}


def _default_settings(default_whisper_model: str = "base") -> dict[str, Any]:
    return {
        "stt_language_mode": "auto",
        "response_language": "auto",
        "whisper_model": default_whisper_model,
        "online_tts_enabled": False,  # Explicit opt-in privacy toggle for edge-tts
        "wake_phrases": list(DEFAULT_WAKE_PHRASES),
        "exit_phrases": list(DEFAULT_EXIT_PHRASES),
        "conversation_timeout_seconds": 45,
        "continuous_mode_enabled": True,
        "auto_speak": True,
    }


class SettingsService:
    _PREF_KEY = "jarvis_settings_v1"

    def __init__(self, repo: MemoryRepository, default_whisper_model: str = "base") -> None:
        self.repo = repo
        self.default_whisper_model = default_whisper_model

    def get(self) -> dict[str, Any]:
        defaults = _default_settings(self.default_whisper_model)
        row = self.repo.get_preference(self._PREF_KEY)
        if not row:
            return defaults
        try:
            stored = json.loads(row["value"])
        except json.JSONDecodeError:
            return defaults
        if not isinstance(stored, dict):
            return defaults
        merged = {**defaults, **stored}
        return merged

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        current = self.get()
        if "stt_language_mode" in patch:
            mode = str(patch["stt_language_mode"]).strip().lower()
            if mode not in VALID_STT_MODES:
                raise ValueError(f"Invalid stt_language_mode '{mode}'.")
            current["stt_language_mode"] = mode

        if "response_language" in patch:
            lang = str(patch["response_language"]).strip().lower()
            if lang not in VALID_RESPONSE_LANGS:
                raise ValueError(f"Invalid response_language '{lang}'.")
            current["response_language"] = lang

        if "whisper_model" in patch:
            model = str(patch["whisper_model"]).strip()
            if not model:
                raise ValueError("whisper_model must not be empty.")
            current["whisper_model"] = model

        if "online_tts_enabled" in patch:
            current["online_tts_enabled"] = bool(patch["online_tts_enabled"])

        if "continuous_mode_enabled" in patch:
            current["continuous_mode_enabled"] = bool(patch["continuous_mode_enabled"])

        if "auto_speak" in patch:
            current["auto_speak"] = bool(patch["auto_speak"])

        if "conversation_timeout_seconds" in patch:
            timeout = int(patch["conversation_timeout_seconds"])
            current["conversation_timeout_seconds"] = max(10, min(300, timeout))

        for key in ("wake_phrases", "exit_phrases"):
            if key in patch:
                raw = patch[key]
                if not isinstance(raw, list):
                    raise ValueError(f"{key} must be a list of strings.")
                cleaned = [str(p).strip() for p in raw if str(p).strip()]
                if not cleaned:
                    raise ValueError(f"{key} must contain at least one phrase.")
                current[key] = cleaned[:20]

        self.repo.set_preference(self._PREF_KEY, json.dumps(current))
        return current
