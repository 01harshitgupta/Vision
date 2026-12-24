"""PathGuard-protected file intelligence tools (search, dedupe, rename, organize, delete)."""

from __future__ import annotations

import asyncio
import hashlib
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from agent.schemas import PermissionTier, ToolExecutionResult
from security.path_guard import PathAccessError, PathGuard
from tools.base import Tool

_MAX_RESULTS = 200
_CHUNK_SIZE = 65536


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def _search_files_impl(
    guard: PathGuard,
    directory: str,
    pattern: str,
    keyword: str | None,
    recursive: bool,
    max_results: int,
) -> dict[str, Any]:
    root = guard.validate(directory, must_exist=True)
    if not root.is_dir():
        raise ValueError(f"'{root}' is not a directory.")

    iterator = root.rglob(pattern) if recursive else root.glob(pattern)
    needle = keyword.lower().strip() if keyword else None
    matches: list[dict[str, Any]] = []

    for entry in iterator:
        if len(matches) >= max_results:
            break
        try:
            safe = guard.validate(entry)
        except PathAccessError:
            continue
        if not safe.is_file():
            continue
        if needle and needle not in safe.name.lower():
            # Light text match for small text-like files only
            if safe.suffix.lower() in {".txt", ".md", ".py", ".ts", ".json", ".csv"}:
                try:
                    if safe.stat().st_size <= 512_000:
                        text = safe.read_text(encoding="utf-8", errors="ignore").lower()
                        if needle not in text:
                            continue
                    else:
                        continue
                except OSError:
                    continue
            else:
                continue
        try:
            stat = safe.stat()
            matches.append(
                {
                    "path": str(safe),
                    "name": safe.name,
                    "size_bytes": stat.st_size,
                    "extension": safe.suffix.lower(),
                }
            )
        except OSError:
            continue

    return {
        "directory": str(root),
        "count": len(matches),
        "truncated": len(matches) >= max_results,
        "files": matches,
    }


def _find_duplicates_impl(guard: PathGuard, directory: str, recursive: bool) -> dict[str, Any]:
    root = guard.validate(directory, must_exist=True)
    if not root.is_dir():
        raise ValueError(f"'{root}' is not a directory.")

    by_size: dict[int, list[Path]] = defaultdict(list)
    iterator = root.rglob("*") if recursive else root.glob("*")
    for entry in iterator:
        try:
            safe = guard.validate(entry)
            if safe.is_file():
                size = safe.stat().st_size
                if size > 0:
                    by_size[size].append(safe)
        except (PathAccessError, OSError):
            continue

    groups: list[dict[str, Any]] = []
    wasted_bytes = 0
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash: dict[str, list[str]] = defaultdict(list)
        for path in paths:
            try:
                by_hash[_sha256_file(path)].append(str(path))
            except OSError:
                continue
        for digest, dup_paths in by_hash.items():
            if len(dup_paths) >= 2:
                groups.append(
                    {
                        "sha256": digest,
                        "size_bytes": size,
                        "files": sorted(dup_paths),
                    }
                )
                wasted_bytes += size * (len(dup_paths) - 1)

    return {
        "directory": str(root),
        "duplicate_groups": len(groups),
        "wasted_bytes": wasted_bytes,
        "groups": groups[:50],
    }


def _rename_file_impl(guard: PathGuard, path: str, new_name: str) -> dict[str, Any]:
    source = guard.validate(path, must_exist=True)
    clean_name = new_name.strip()
    if not clean_name or any(sep in clean_name for sep in ("/", "\\", "..")):
        raise ValueError("new_name must be a plain filename without directory separators.")
    destination = guard.validate(source.parent / clean_name)
    if destination.exists():
        raise FileExistsError(f"Target already exists: '{destination}'.")
    source.rename(destination)
    return {"old_path": str(source), "new_path": str(destination)}


def _organize_files_impl(
    guard: PathGuard,
    source_paths: list[str],
    destination_dir: str,
    copy: bool,
) -> dict[str, Any]:
    dest = guard.validate(destination_dir)
    dest.mkdir(parents=True, exist_ok=True)
    moved: list[dict[str, str]] = []

    for raw in source_paths:
        src = guard.validate(raw, must_exist=True)
        if not src.is_file():
            raise ValueError(f"Source is not a file: '{src}'.")
        target = guard.validate(dest / src.name)
        if target.exists():
            # Avoid silently overwriting existing files
            stem, suffix = target.stem, target.suffix
            counter = 1
            while target.exists():
                target = guard.validate(dest / f"{stem}_{counter}{suffix}")
                counter += 1
        if copy:
            shutil.copy2(str(src), str(target))
        else:
            shutil.move(str(src), str(target))
        moved.append({"from": str(src), "to": str(target)})

    return {
        "operation": "copy" if copy else "move",
        "destination_dir": str(dest),
        "count": len(moved),
        "files": moved,
    }


def _delete_files_impl(guard: PathGuard, paths: list[str]) -> dict[str, Any]:
    from send2trash import send2trash

    trashed: list[str] = []
    for raw in paths:
        safe = guard.validate(raw, must_exist=True)
        send2trash(str(safe))
        trashed.append(str(safe))
    return {"count": len(trashed), "method": "recycle_bin", "files": trashed}


def build_search_files_tool(guard: PathGuard, timeout_seconds: float = 30.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        directory = str(args["directory"])
        pattern = str(args.get("pattern", "*")).strip() or "*"
        keyword = str(args["keyword"]).strip() if args.get("keyword") else None
        recursive = bool(args.get("recursive", True))
        max_results = max(1, min(int(args.get("max_results", 50)), _MAX_RESULTS))
        try:
            data = await asyncio.to_thread(
                _search_files_impl, guard, directory, pattern, keyword, recursive, max_results
            )
        except (PathAccessError, ValueError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Found {data['count']} matching file(s) in {data['directory']}.",
        )

    return Tool(
        name="search_files",
        description=(
            "Search files inside an allowed directory by glob pattern (e.g. '*.pdf') "
            "and optional keyword."
        ),
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Allowed directory path to search."},
                "pattern": {"type": "string", "description": "Glob pattern (default '*')."},
                "keyword": {
                    "type": "string",
                    "description": "Optional filename/text keyword filter.",
                },
                "recursive": {
                    "type": "boolean",
                    "description": "Search subfolders (default true).",
                },
                "max_results": {"type": "integer", "description": "Limit (1-200, default 50)."},
            },
            "required": ["directory"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_find_duplicates_tool(guard: PathGuard, timeout_seconds: float = 60.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        directory = str(args["directory"])
        recursive = bool(args.get("recursive", True))
        try:
            data = await asyncio.to_thread(_find_duplicates_impl, guard, directory, recursive)
        except (PathAccessError, ValueError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=(
                f"Found {data['duplicate_groups']} duplicate group(s) "
                f"({data['wasted_bytes']} wasted bytes)."
            ),
        )

    return Tool(
        name="find_duplicates",
        description=(
            "Find duplicate files inside an allowed directory using SHA-256 content hashes."
        ),
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Allowed directory path to scan."},
                "recursive": {"type": "boolean", "description": "Scan subfolders (default true)."},
            },
            "required": ["directory"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.READ,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_rename_file_tool(guard: PathGuard, timeout_seconds: float = 15.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        try:
            data = await asyncio.to_thread(
                _rename_file_impl, guard, str(args["path"]), str(args["new_name"])
            )
        except (PathAccessError, ValueError, FileExistsError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Renamed to '{data['new_path']}'.",
        )

    return Tool(
        name="rename_file",
        description="Rename a file inside an allowed directory. Requires user approval.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Existing file path."},
                "new_name": {"type": "string", "description": "New filename (no folder path)."},
            },
            "required": ["path", "new_name"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.WRITE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_organize_files_tool(guard: PathGuard, timeout_seconds: float = 30.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        raw_sources = args.get("source_paths")
        if not isinstance(raw_sources, list) or not raw_sources:
            return ToolExecutionResult(
                success=False,
                error="source_paths must be a non-empty list of file paths.",
            )
        copy = bool(args.get("copy", False))
        try:
            data = await asyncio.to_thread(
                _organize_files_impl,
                guard,
                [str(p) for p in raw_sources],
                str(args["destination_dir"]),
                copy,
            )
        except (PathAccessError, ValueError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        verb = "Copied" if copy else "Moved"
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"{verb} {data['count']} file(s) to '{data['destination_dir']}'.",
        )

    return Tool(
        name="organize_files",
        description=(
            "Move or copy files into a destination folder inside allowed directories. "
            "Requires explicit confirmation."
        ),
        parameters={
            "type": "object",
            "properties": {
                "source_paths": {
                    "type": "array",
                    "description": "List of file paths to move or copy.",
                },
                "destination_dir": {
                    "type": "string",
                    "description": "Destination directory path (created if missing).",
                },
                "copy": {
                    "type": "boolean",
                    "description": "Copy instead of move (default false).",
                },
            },
            "required": ["source_paths", "destination_dir"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.DESTRUCTIVE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )


def build_delete_files_tool(guard: PathGuard, timeout_seconds: float = 30.0) -> Tool:
    async def _handle(args: dict[str, Any]) -> ToolExecutionResult:
        raw_paths = args.get("paths")
        if not isinstance(raw_paths, list) or not raw_paths:
            return ToolExecutionResult(
                success=False,
                error="paths must be a non-empty list of file or folder paths.",
            )
        try:
            data = await asyncio.to_thread(_delete_files_impl, guard, [str(p) for p in raw_paths])
        except (PathAccessError, ValueError) as exc:
            return ToolExecutionResult(success=False, error=str(exc))
        return ToolExecutionResult(
            success=True,
            data=data,
            evidence=f"Moved {data['count']} item(s) to the Recycle Bin.",
        )

    return Tool(
        name="delete_files",
        description=(
            "Move files/folders inside allowed directories to the Recycle Bin "
            "(never hard-deletes). Requires explicit confirmation."
        ),
        parameters={
            "type": "object",
            "properties": {
                "paths": {"type": "array", "description": "List of paths to send to Recycle Bin."}
            },
            "required": ["paths"],
            "additionalProperties": False,
        },
        permission_tier=PermissionTier.DESTRUCTIVE,
        timeout_seconds=timeout_seconds,
        handler=_handle,
    )
