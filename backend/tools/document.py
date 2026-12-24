"""Document reading (text + PDF via pypdf) and report creation tools."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from security.path_guard import PathAccessError, PathGuard
from tools.base import Tool

_MAX_READ_CHARS = 12000


def _read_pdf_text(path: Path, max_pages: int) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    total_pages = len(reader.pages)
    chunks: list[str] = []
    for page in reader.pages[:max_pages]:
        chunks.append(page.extract_text() or "")
    return "\n\n".join(chunks).strip(), total_pages


def _read_file_impl(
    guard: PathGuard, raw_path: str, max_chars: int, max_pages: int
) -> dict[str, Any]:
    path = guard.validate(raw_path, must_exist=True)
    if not path.is_file():
        raise ValueError(f"'{path}' is not a file.")

    suffix = path.suffix.lower()
    total_pages: int | None = None
    if suffix == ".pdf":
        text, total_pages = _read_pdf_text(path, max_pages=max_pages)
    else:
        text = path.read_text(encoding="utf-8", errors="ignore")

    truncated = len(text) > max_chars
    snippet = text[:max_chars]
    data: dict[str, Any] = {
        "path": str(path),
        "extension": suffix,
        "char_count": len(text),
        "truncated": truncated,
        "content": snippet,
    }
    if total_pages is not None:
        data["total_pages"] = total_pages
    return data


def _create_document_impl(
    guard: PathGuard,
    raw_path: str,
    content: str,
    overwrite: bool,
) -> dict[str, Any]:
    path = guard.validate(raw_path)
    if path.suffix.lower() not in {".md", ".txt", ".json", ".csv"}:
        raise ValueError("Allowed document extensions: .md, .txt, .json, .csv")
    if path.exists() and not overwrite:
        raise FileExistsError(f"Document already exists: '{path}'. Set overwrite=true to replace.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return {"path": str(path), "size_bytes": len(content.encode("utf-8"))}


def build_read_file_tool(guard: PathGuard, timeout_seconds: float = 30.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        max_chars = max(100, min(int(args.get("max_chars", 6000)), _MAX_READ_CHARS))
        max_pages = max(1, min(int(args.get("max_pages", 10)), 50))
        try:
            data = await asyncio.to_thread(
                _read_file_impl, guard, str(args["path"]), max_chars, max_pages
            )
        except (PathAccessError, ValueError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Read {data['char_count']} character(s) from '{data['path']}'.",
        )

    return Tool(
        name="read_file",
        description="Read text or PDF content from a file inside an allowed directory.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path to read."},
                "max_chars": {
                    "type": "integer",
                    "description": "Maximum characters to return (default 6000, max 12000).",
                },
                "max_pages": {
                    "type": "integer",
                    "description": "Maximum PDF pages to extract (default 10, max 50).",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_create_document_tool(guard: PathGuard, timeout_seconds: float = 15.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        overwrite = bool(args.get("overwrite", False))
        try:
            data = await asyncio.to_thread(
                _create_document_impl,
                guard,
                str(args["path"]),
                str(args["content"]),
                overwrite,
            )
        except (PathAccessError, ValueError, FileExistsError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Created document '{data['path']}' ({data['size_bytes']} bytes).",
        )

    return Tool(
        name="create_document",
        description=(
            "Create a text, Markdown, JSON, or CSV document/report inside an allowed directory. "
            "Requires user approval."
        ),
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Target file path (.md/.txt/.json/.csv).",
                },
                "content": {"type": "string", "description": "Document text content."},
                "overwrite": {
                    "type": "boolean",
                    "description": "Allow overwriting an existing file (default false).",
                },
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.WRITE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )
