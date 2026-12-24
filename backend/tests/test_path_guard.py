"""Security tests for PathGuard traversal and protected directory blocking."""

from __future__ import annotations

from pathlib import Path

import pytest

from security.path_guard import PathAccessError, PathGuard


def test_path_guard_allows_inside_root(tmp_path: Path) -> None:
    root = tmp_path / "allowed"
    root.mkdir()
    target = root / "notes.txt"
    target.write_text("ok", encoding="utf-8")

    guard = PathGuard(allowed_roots=[root], blocked_dirs=[])
    resolved = guard.validate(target, must_exist=True)
    assert resolved == target.resolve()


def test_path_guard_blocks_traversal_and_outside_roots(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("no", encoding="utf-8")

    guard = PathGuard(allowed_roots=[allowed], blocked_dirs=[])

    with pytest.raises(PathAccessError):
        guard.validate("../outside/secret.txt")
    with pytest.raises(PathAccessError):
        guard.validate(allowed / ".." / "outside" / "secret.txt")
    with pytest.raises(PathAccessError):
        guard.validate(secret)
    with pytest.raises(PathAccessError):
        guard.validate(Path(allowed.anchor))


def test_path_guard_blocks_protected_dirs(tmp_path: Path) -> None:
    root = tmp_path / "root"
    protected = root / "Windows"
    protected.mkdir(parents=True)
    guard = PathGuard(allowed_roots=[root], blocked_dirs=[protected])

    with pytest.raises(PathAccessError, match="protected directory"):
        guard.validate(protected / "system32")
