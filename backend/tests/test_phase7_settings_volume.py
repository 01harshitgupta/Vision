"""Tests for adjust_volume (read tier, 0-100% bounded) and SQLite /settings routes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from main import create_app
from security.audit_log import AuditLog
from tools.system_control import build_adjust_volume_tool


async def test_adjust_volume_read_tier_and_bounds() -> None:
    calls: list[tuple[str, int, int | None]] = []

    def fake_adjust(action: str, amount: int, level: int | None):
        calls.append((action, amount, level))
        return {"action": action, "amount_percent": amount, "level_percent": level}

    tool = build_adjust_volume_tool(adjust_fn=fake_adjust)
    assert tool.permission_tier.value == "read"

    ok_down = await tool.execute({"action": "down", "amount": 10})
    assert ok_down.success

    ok_set = await tool.execute({"action": "set", "level": 40})
    assert ok_set.success

    ok_mute = await tool.execute({"action": "mute"})
    assert ok_mute.success

    bad_level = await tool.execute({"action": "set", "level": 150})
    assert not bad_level.success

    bad_action = await tool.execute({"action": "explode"})
    assert not bad_action.success
    assert len(calls) == 3


def test_settings_persistence_and_tts_privacy_default(tmp_path: Path) -> None:
    app = create_app(audit_log=AuditLog(tmp_path / "jarvis.db"))
    with TestClient(app) as client:
        s = client.get("/settings")
        assert s.status_code == 200
        defaults = s.json()
        assert defaults["stt_language_mode"] == "auto"
        assert defaults["response_language"] == "auto"
        assert defaults["online_tts_enabled"] is False  # explicit opt-in privacy default

        upd = client.put(
            "/settings",
            json={
                "stt_language_mode": "hinglish",
                "response_language": "hi",
                "online_tts_enabled": True,
                "conversation_timeout_seconds": 60,
                "wake_phrases": ["hey jarvis", "jarvis suno"],
            },
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body["stt_language_mode"] == "hinglish"
        assert body["response_language"] == "hi"
        assert body["online_tts_enabled"] is True
        assert body["conversation_timeout_seconds"] == 60

        bad = client.put("/settings", json={"stt_language_mode": "klingon"})
        assert bad.status_code == 400
