"""Tests for SQLite migrations, MemoryRepository CRUD, and remember/recall tools."""

from __future__ import annotations

from pathlib import Path

from memory.db import Database
from memory.repository import MemoryRepository
from tools.memory_tool import build_memory_tools


async def test_migrations_idempotent_and_memory_crud(tmp_path: Path) -> None:
    db_file = tmp_path / "jarvis.db"
    db = Database(db_file)
    # Second run applies nothing new
    assert db.run_migrations() == []

    repo = MemoryRepository(db)

    # Preferences
    repo.set_preference("theme", "amber")
    assert repo.get_preference("theme")["value"] == "amber"
    assert repo.delete_preference("theme") is True
    assert repo.get_preference("theme") is None

    # Conversations + messages
    cid = repo.ensure_conversation("c1", title="Test")
    repo.add_message(cid, "user", "hello")
    repo.add_message(cid, "assistant", "hi there")
    msgs = repo.list_messages(cid)
    assert [m["role"] for m in msgs] == ["user", "assistant"]

    # Workflows
    wf = repo.create_workflow(
        name="Morning Check",
        description="Echo ready",
        steps=[
            {
                "id": "s1",
                "tool": "echo",
                "args": {"message": "Ready"},
                "expected_outcome": "Echo ready",
                "requires_permission": False,
            }
        ],
    )
    assert len(repo.list_workflows()) == 1
    assert repo.get_workflow(wf["id"])["name"] == "Morning Check"
    assert repo.delete_workflow(wf["id"]) is True

    # remember / recall tools
    tools = {t.name: t for t in build_memory_tools(repo)}
    assert tools["remember"].permission_tier.value == "write"
    assert tools["recall"].permission_tier.value == "read"

    saved = await tools["remember"].execute(
        {"content": "SearchX lives in D:/SearchX", "kind": "fact"}
    )
    assert saved.success

    recalled = await tools["recall"].execute({"query": "SearchX"})
    assert recalled.success
    assert recalled.data["count"] == 1
