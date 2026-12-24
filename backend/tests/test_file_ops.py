"""Tests for file intelligence, PDF/document tools, and safety enforcement."""

from __future__ import annotations

from pathlib import Path

from security.path_guard import PathGuard
from tools.document import build_create_document_tool, build_read_file_tool
from tools.file_ops import (
    build_find_duplicates_tool,
    build_organize_files_tool,
    build_rename_file_tool,
    build_search_files_tool,
)


async def test_search_organize_rename_and_duplicates(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "ee_notes.txt").write_text("Kirchhoff voltage law", encoding="utf-8")
    (root / "dup_a.bin").write_bytes(b"identical-content-12345")
    (root / "dup_b.bin").write_bytes(b"identical-content-12345")
    (root / "unique.bin").write_bytes(b"different-content")

    guard = PathGuard(allowed_roots=[root], blocked_dirs=[])

    # Search by keyword
    search = build_search_files_tool(guard)
    sr = await search.execute({"directory": str(root), "keyword": "kirchhoff"})
    assert sr.success
    assert sr.data["count"] == 1
    assert sr.data["files"][0]["name"] == "ee_notes.txt"

    # Find duplicates by SHA-256
    dedupe = build_find_duplicates_tool(guard)
    dr = await dedupe.execute({"directory": str(root)})
    assert dr.success
    assert dr.data["duplicate_groups"] == 1
    assert len(dr.data["groups"][0]["files"]) == 2

    # Organize (move into subfolder)
    organize = build_organize_files_tool(guard)
    assert organize.permission_tier.value == "destructive"
    org_res = await organize.execute(
        {
            "source_paths": [str(root / "ee_notes.txt")],
            "destination_dir": str(root / "EE"),
        }
    )
    assert org_res.success
    assert (root / "EE" / "ee_notes.txt").is_file()

    # Rename
    rename = build_rename_file_tool(guard)
    assert rename.permission_tier.value == "write"
    ren_res = await rename.execute(
        {"path": str(root / "EE" / "ee_notes.txt"), "new_name": "circuits.txt"}
    )
    assert ren_res.success
    assert (root / "EE" / "circuits.txt").is_file()

    # Traversal rejection
    bad_rename = await rename.execute(
        {"path": str(root / "EE" / "circuits.txt"), "new_name": "../escape.txt"}
    )
    assert not bad_rename.success


async def test_create_and_read_document(tmp_path: Path) -> None:
    root = tmp_path / "docs"
    root.mkdir()
    guard = PathGuard(allowed_roots=[root], blocked_dirs=[])

    create = build_create_document_tool(guard)
    bad_ext = await create.execute({"path": str(root / "evil.exe"), "content": "nope"})
    assert not bad_ext.success

    doc_path = root / "report.md"
    cr = await create.execute({"path": str(doc_path), "content": "# Research Summary\nOK"})
    assert cr.success

    read = build_read_file_tool(guard)
    rr = await read.execute({"path": str(doc_path)})
    assert rr.success
    assert "Research Summary" in rr.data["content"]
