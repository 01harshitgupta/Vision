"""Configuration loaded from environment variables / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    version: str = "0.1.0"
    host: str = field(default_factory=lambda: os.getenv("JARVIS_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("JARVIS_PORT", "8765")))
    log_level: str = field(default_factory=lambda: os.getenv("JARVIS_LOG_LEVEL", "INFO"))

    ollama_base_url: str = field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    )
    ollama_model: str = field(
        default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5:3b-instruct")
    )
    ollama_fallback_model: str = field(
        default_factory=lambda: os.getenv("OLLAMA_FALLBACK_MODEL", "phi3:mini")
    )
    ollama_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "60"))
    )

    tool_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("TOOL_TIMEOUT_SECONDS", "30"))
    )
    planner_max_retries: int = field(
        default_factory=lambda: int(os.getenv("PLANNER_MAX_RETRIES", "2"))
    )
    permission_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("PERMISSION_TIMEOUT_SECONDS", "120"))
    )
    db_path: Path = field(
        default_factory=lambda: Path(
            os.getenv("JARVIS_DB_PATH", str(PROJECT_ROOT / "backend" / "jarvis.db"))
        )
    )

    # Voice settings (Phase 3)
    whisper_model: str = field(default_factory=lambda: os.getenv("WHISPER_MODEL", "base"))
    whisper_idle_unload_seconds: float = field(
        default_factory=lambda: float(os.getenv("WHISPER_IDLE_UNLOAD_SECONDS", "300"))
    )
    piper_voices_dir: Path = field(
        default_factory=lambda: Path(
            os.getenv("PIPER_VOICES_DIR", str(PROJECT_ROOT / "resources" / "voices"))
        )
    )
    wakeword_enabled: bool = field(
        default_factory=lambda: (
            os.getenv("WAKEWORD_ENABLED", "false").lower() in ("1", "true", "yes")
        )
    )

    # File intelligence allowed roots (Phase 4, optional CSV override)
    allowed_roots: list[str] = field(
        default_factory=lambda: _parse_csv(os.getenv("JARVIS_ALLOWED_ROOTS", ""))
    )

    cors_origins: list[str] = field(
        default_factory=lambda: _parse_csv(
            os.getenv(
                "JARVIS_CORS_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173,app://-",
            )
        )
    )


def get_settings() -> Settings:
    """Return a fresh Settings instance from the current environment."""
    return Settings()
