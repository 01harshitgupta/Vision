"""CRUD repositories for conversations, memory notes, preferences, tasks, and workflows."""

from __future__ import annotations

import json
import uuid
from typing import Any

from agent.schemas import utc_now_iso
from memory.db import Database


class MemoryRepository:
    def __init__(self, db: Database) -> None:
        self.db = db

    # --- Conversations & Messages ---
    def ensure_conversation(
        self, conversation_id: str | None = None, title: str = "Session"
    ) -> str:
        cid = conversation_id or str(uuid.uuid4())
        now = utc_now_iso()
        with self.db._lock, self.db.connect() as conn:
            row = conn.execute("SELECT id FROM conversations WHERE id = ?", (cid,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO conversations (id, title, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?)",
                    (cid, title[:120], now, now),
                )
                conn.commit()
        return cid

    def list_conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.db._lock, self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, title, summary, created_at, updated_at "
                "FROM conversations ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(limit, 200)),),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_name: str | None = None,
        tool_result: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        mid = str(uuid.uuid4())
        now = utc_now_iso()
        self.ensure_conversation(conversation_id, title=content[:60] if role == "user" else "Chat")
        with self.db._lock, self.db.connect() as conn:
            conn.execute(
                "INSERT INTO messages (id, conversation_id, role, content, tool_name, "
                "tool_result_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    mid,
                    conversation_id,
                    role,
                    content,
                    tool_name,
                    json.dumps(tool_result) if tool_result is not None else None,
                    now,
                ),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            conn.commit()
        return {
            "id": mid,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "tool_name": tool_name,
            "created_at": now,
        }

    def list_messages(self, conversation_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with self.db._lock, self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, conversation_id, role, content, tool_name, created_at "
                "FROM messages WHERE conversation_id = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (conversation_id, max(1, min(limit, 200))),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    # --- Preferences ---
    def get_preference(self, key: str) -> dict[str, str] | None:
        with self.db._lock, self.db.connect() as conn:
            row = conn.execute(
                "SELECT key, value, updated_at FROM preferences WHERE key = ?",
                (key,),
            ).fetchone()
        return dict(row) if row else None

    def set_preference(self, key: str, value: str) -> dict[str, str]:
        now = utc_now_iso()
        with self.db._lock, self.db.connect() as conn:
            conn.execute(
                "INSERT INTO preferences (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (key, value, now),
            )
            conn.commit()
        return {"key": key, "value": value, "updated_at": now}

    def delete_preference(self, key: str) -> bool:
        with self.db._lock, self.db.connect() as conn:
            cur = conn.execute("DELETE FROM preferences WHERE key = ?", (key,))
            conn.commit()
            return cur.rowcount > 0

    # --- Long-term Memory Notes ---
    def add_note(
        self,
        content: str,
        kind: str = "fact",
        source_task_id: str | None = None,
    ) -> dict[str, Any]:
        nid = str(uuid.uuid4())
        now = utc_now_iso()
        with self.db._lock, self.db.connect() as conn:
            conn.execute(
                "INSERT INTO memory_notes (id, kind, content, source_task_id, created_at, "
                "updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (nid, kind, content.strip(), source_task_id, now, now),
            )
            conn.commit()
        return {
            "id": nid,
            "kind": kind,
            "content": content.strip(),
            "source_task_id": source_task_id,
            "created_at": now,
            "updated_at": now,
        }

    def list_notes(self, query: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        with self.db._lock, self.db.connect() as conn:
            if query and query.strip():
                pattern = f"%{query.strip()}%"
                rows = conn.execute(
                    "SELECT id, kind, content, source_task_id, created_at, updated_at "
                    "FROM memory_notes WHERE content LIKE ? OR kind LIKE ? "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (pattern, pattern, safe_limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, kind, content, source_task_id, created_at, updated_at "
                    "FROM memory_notes ORDER BY updated_at DESC LIMIT ?",
                    (safe_limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def delete_note(self, note_id: str) -> bool:
        with self.db._lock, self.db.connect() as conn:
            cur = conn.execute("DELETE FROM memory_notes WHERE id = ?", (note_id,))
            conn.commit()
            return cur.rowcount > 0

    # --- Reusable Workflows ---
    def create_workflow(
        self,
        name: str,
        description: str,
        steps: list[dict[str, Any]],
    ) -> dict[str, Any]:
        wid = str(uuid.uuid4())
        now = utc_now_iso()
        with self.db._lock, self.db.connect() as conn:
            conn.execute(
                "INSERT INTO workflows (id, name, description, steps_json, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (wid, name.strip(), description.strip(), json.dumps(steps), now),
            )
            conn.commit()
        return {
            "id": wid,
            "name": name.strip(),
            "description": description.strip(),
            "steps": steps,
            "created_at": now,
        }

    def list_workflows(self) -> list[dict[str, Any]]:
        with self.db._lock, self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, name, description, steps_json, created_at "
                "FROM workflows ORDER BY created_at DESC"
            ).fetchall()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "description": row["description"],
                "steps": json.loads(row["steps_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def get_workflow(self, workflow_id: str) -> dict[str, Any] | None:
        with self.db._lock, self.db.connect() as conn:
            row = conn.execute(
                "SELECT id, name, description, steps_json, created_at "
                "FROM workflows WHERE id = ?",
                (workflow_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "steps": json.loads(row["steps_json"]),
            "created_at": row["created_at"],
        }

    def delete_workflow(self, workflow_id: str) -> bool:
        with self.db._lock, self.db.connect() as conn:
            cur = conn.execute("DELETE FROM workflows WHERE id = ?", (workflow_id,))
            conn.commit()
            return cur.rowcount > 0

    # --- Task History ---
    def save_task(
        self,
        *,
        task_id: str,
        user_instruction: str,
        status: str,
        conversation_id: str | None = None,
        plan_json: str | None = None,
        started_at: str | None = None,
        completed_at: str | None = None,
        error: str | None = None,
    ) -> None:
        now = utc_now_iso()
        with self.db._lock, self.db.connect() as conn:
            conn.execute(
                "INSERT INTO tasks (id, conversation_id, user_instruction, plan_json, status, "
                "created_at, started_at, completed_at, error) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET plan_json = excluded.plan_json, "
                "status = excluded.status, started_at = excluded.started_at, "
                "completed_at = excluded.completed_at, error = excluded.error",
                (
                    task_id,
                    conversation_id,
                    user_instruction,
                    plan_json,
                    status,
                    now,
                    started_at,
                    completed_at,
                    error,
                ),
            )
            conn.commit()
