"""Tests for SQLite AuditLog persistence and secret redaction."""

from __future__ import annotations

from pathlib import Path

from security.audit_log import AuditLog


def test_audit_log_persists_and_redacts_secrets(tmp_path: Path) -> None:
    db_file = tmp_path / "audit.db"
    log = AuditLog(db_file)

    log.record(
        actor="agent",
        action="type_text",
        target="step_1",
        permission_tier="write",
        approved_by_user=True,
        result="success",
        details={
            "text": "super-secret-password",
            "sensitive": True,
            "api_key": "sk-1234567890abcdefghij",
            "note": "Authorization: Bearer abc123xyz",
            "image_data_url": "data:image/jpeg;base64,AAAA",
        },
    )

    entries = log.list_recent(limit=10)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.action == "type_text"
    assert entry.approved_by_user is True
    assert "super-secret-password" not in str(entry.details)
    assert "REDACTED" in entry.details["text"]
    assert entry.details["api_key"] == "[REDACTED]"
    assert "abc123xyz" not in entry.details["note"]
    assert entry.details["image_data_url"] == "[IMAGE OMITTED]"
