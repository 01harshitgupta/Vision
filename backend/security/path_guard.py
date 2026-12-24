"""Strict filesystem path guard preventing traversal and access to protected directories."""

from __future__ import annotations

import os
import sys
from collections.abc import Iterable
from pathlib import Path


class PathAccessError(PermissionError):
    """Raised when a path escapes allowed roots or targets a protected location."""


def default_allowed_roots() -> list[Path]:
    """Return safe user directories allowed by default on Windows."""
    home = Path.home()
    candidates = [
        home / "Documents",
        home / "Downloads",
        home / "Desktop",
        Path.cwd(),
    ]
    roots: list[Path] = []
    seen: set[str] = set()
    for p in candidates:
        try:
            resolved = p.resolve()
        except OSError:
            continue
        key = str(resolved).lower() if sys.platform == "win32" else str(resolved)
        if key not in seen:
            seen.add(key)
            roots.append(resolved)
    return roots


def _default_blocked_dirs() -> list[Path]:
    blocked: list[Path] = []
    if sys.platform == "win32":
        system_root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
        for p in (
            system_root,
            Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")),
            Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")),
            Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")),
        ):
            try:
                blocked.append(p.resolve())
            except OSError:
                continue
    return blocked


class PathGuard:
    """Resolves symlinks and enforces allowlisted root directories."""

    def __init__(
        self,
        allowed_roots: Iterable[Path | str] | None = None,
        blocked_dirs: Iterable[Path | str] | None = None,
    ) -> None:
        raw_roots = list(allowed_roots) if allowed_roots is not None else default_allowed_roots()
        self.allowed_roots: list[Path] = [Path(r).expanduser().resolve() for r in raw_roots]
        raw_blocked = list(blocked_dirs) if blocked_dirs is not None else _default_blocked_dirs()
        self.blocked_dirs: list[Path] = [Path(b).expanduser().resolve() for b in raw_blocked]

    @staticmethod
    def _is_within(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            return False

    @staticmethod
    def _is_drive_root(path: Path) -> bool:
        return path == path.parent

    def validate(self, raw_path: str | Path, *, must_exist: bool = False) -> Path:
        """Resolve path strictly and reject traversal, drive roots, or protected dirs."""
        text = str(raw_path).strip()
        if not text:
            raise PathAccessError("Path must not be empty.")
        if "\x00" in text:
            raise PathAccessError("Path contains null byte.")

        candidate = Path(text).expanduser()
        if not candidate.is_absolute():
            # Reject raw traversal segments early
            if ".." in candidate.parts:
                raise PathAccessError(f"Path traversal is not allowed: '{text}'.")
            if not self.allowed_roots:
                raise PathAccessError("No allowed root directories are configured.")
            candidate = self.allowed_roots[0] / candidate

        try:
            resolved = candidate.resolve(strict=must_exist)
        except FileNotFoundError as exc:
            raise PathAccessError(f"Path does not exist: '{text}'.") from exc
        except OSError as exc:
            raise PathAccessError(f"Invalid path '{text}': {exc}") from exc

        if self._is_drive_root(resolved):
            raise PathAccessError(f"Refusing access to drive root '{resolved}'.")

        for blocked in self.blocked_dirs:
            if self._is_within(resolved, blocked):
                raise PathAccessError(f"Access to protected directory is blocked: '{resolved}'.")

        if not any(self._is_within(resolved, root) for root in self.allowed_roots):
            roots_str = ", ".join(str(r) for r in self.allowed_roots)
            raise PathAccessError(
                f"Path '{resolved}' is outside allowed directories ({roots_str})."
            )

        return resolved

    def downloads_dir(self) -> Path:
        downloads = (Path.home() / "Downloads").resolve()
        if any(self._is_within(downloads, root) for root in self.allowed_roots):
            downloads.mkdir(parents=True, exist_ok=True)
            return downloads
        target = self.allowed_roots[0] / "Downloads"
        target.mkdir(parents=True, exist_ok=True)
        return target
