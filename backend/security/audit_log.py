"""SQLite-backed audit log with secret/token redaction."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

from agent.schemas import AuditLogEntry, utc_now_iso

_SECRET_KEY_RE = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|auth|credential|bearer)",
    re.IGNORECASE,
)
_INLINE_SECRET_RE = re.compile(
    r"(?i)(sk-[a-z0-9]{16,}|ghp_[a-z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,}|Bearer\s+\S+)"
)


def redact_value(key: str, value: Any) -> Any:
    if _SECRET_KEY_RE.search(key):
        return "[REDACTED]"
    if isinstance(value, str):
        return _INLINE_SECRET_RE.sub("[REDACTED]", value)
    if isinstance(value, dict):
        return {k: redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(key, item) for item in value]
    return value


def redact_dict(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    # Special case: respect explicit sensitive=True on input actions (e.g. type_text)
    if data.get("sensitive") is True and "text" in data:
        masked = {k: redact_value(str(k), v) for k, v in data.items()}
        masked["text"] = f"[REDACTED ({len(str(data['text']))} chars)]"
        return masked
    return {k: redact_value(str(k), v) for k, v in data.items()}


class AuditLog:
    """Thread-safe SQLite audit logger for privileged tool executions & decisions."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT,
                    permission_tier TEXT,
                    approved_by_user INTEGER,
                    result TEXT,
                    details_json TEXT
                )
                """
            )
            conn.commit()

    def record(
        self,
        *,
        actor: str,
        action: str,
        target: str | None = None,
        permission_tier: str | None = None,
        approved_by_user: bool | None = None,
        result: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> int:
        sanitized = redact_dict(details)
        # Keep audit rows lean (e.g., never dump base64 screenshot payloads into SQLite)
        if "image_data_url" in sanitized:
            sanitized["image_data_url"] = "[IMAGE OMITTED]"
        details_json = json.dumps(sanitized) if sanitized else None
        approved_int = None if approved_by_user is None else (1 if approved_by_user else 0)

        with self._lock, self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO audit_log
                    (timestamp, actor, action, target, permission_tier,
                     approved_by_user, result, details_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now_iso(),
                    actor,
                    action,
                    target,
                    permission_tier,
                    approved_int,
                    result,
                    details_json,
                ),
            )
            conn.commit()
            return int(cursor.lastrowid or 0)

    def list_recent(self, limit: int = 50) -> list[AuditLogEntry]:
        safe_limit = max(1, min(int(limit), 500))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, timestamp, actor, action, target, permission_tier,
                       approved_by_user, result, details_json
                FROM audit_log
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()

        entries: list[AuditLogEntry] = []
        for row in rows:
            details: dict[str, Any] = {}
            if row["details_json"]:
                try:
                    details = json.loads(row["details_json"])
                except json.JSONDecodeError:
                    details = {}
            approved = row["approved_by_user"]
            entries.append(
                AuditLogEntry(
                    id=int(row["id"]),
                    timestamp=str(row["timestamp"]),
                    actor=str(row["actor"]),
                    action=str(row["action"]),
                    target=row["target"],
                    permission_tier=row["permission_tier"],
                    approved_by_user=None if approved is None else bool(approved),
                    result=row["result"],
                    details=details,
                )
            )
        return entries
