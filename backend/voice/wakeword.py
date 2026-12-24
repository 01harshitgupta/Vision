"""Optional wake-word detector behind WAKEWORD_ENABLED feature flag."""

from __future__ import annotations

import importlib.util


class WakeWordDetector:
    """Stubbed interface for optional openwakeword integration (disabled by default)."""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled

    @staticmethod
    def package_available() -> bool:
        return importlib.util.find_spec("openwakeword") is not None

    def status(self) -> dict[str, object]:
        available = self.package_available()
        return {
            "enabled": self.enabled,
            "engine": "openwakeword" if available else "unavailable",
            "available": available,
            "note": (
                None
                if available
                else "Optional feature. Install openwakeword and set WAKEWORD_ENABLED=true."
            ),
        }
