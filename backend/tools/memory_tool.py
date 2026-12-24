"""Memory tools: remember (write) and recall (read) backed by SQLite memory_notes."""

from __future__ import annotations

from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from memory.repository import MemoryRepository
from tools.base import Tool


def build_memory_tools(repo: MemoryRepository, timeout_seconds: float = 10.0) -> list[Tool]:
    async def _remember(args: dict[str, Any]) -> ToolExecutionResult:
        content = str(args["content"]).strip()
        kind = str(args.get("kind", "fact")).strip().lower()
        if kind not in {"fact", "preference", "workflow_hint"}:
            return ToolExecutionResult(
                success=False,
                error="kind must be 'fact', 'preference', or 'workflow_hint'.",
            )
        note = repo.add_note(content=content, kind=kind)
        return ToolExecutionResult(
            success=True,
            data=note,
            evidence=f"Saved {kind} note ({note['id'][:8]}).",
        )

    async def _recall(args: dict[str, Any]) -> ToolExecutionResult:
        query = str(args["query"]).strip() if args.get("query") else None
        limit = max(1, min(int(args.get("limit", 10)), 50))
        notes = repo.list_notes(query=query, limit=limit)
        return ToolExecutionResult(
            success=True,
            data={"count": len(notes), "notes": notes},
            evidence=f"Retrieved {len(notes)} memory note(s).",
        )

    return [
        Tool(
            name="remember",
            description="Store a persistent fact, user preference, or workflow hint in memory.",
            parameters={
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Note content to save."},
                    "kind": {
                        "type": "string",
                        "description": "Category: 'fact', 'preference', or 'workflow_hint'.",
                    },
                },
                "required": ["content"],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.WRITE,
            timeout_seconds=timeout_seconds,
            handler=_remember,
        ),
        Tool(
            name="recall",
            description="Search and retrieve saved long-term memory notes.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Optional search keyword."},
                    "limit": {"type": "integer", "description": "Max notes (1-50, default 10)."},
                },
                "required": [],
                "additionalProperties": False,
            },
            permission_tier=PermissionTier.READ,
            timeout_seconds=timeout_seconds,
            handler=_recall,
        ),
    ]
