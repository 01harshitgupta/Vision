"""Safe Windows application discovery and launching (no shell=True)."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppInfo:
    name: str
    executable: str
    source: str


# Well-known built-in Windows utilities & common desktop apps (normalized keys).
_KNOWN_ALIASES: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "mspaint": ["mspaint.exe"],
    "explorer": ["explorer.exe"],
    "file explorer": ["explorer.exe"],
    "files": ["explorer.exe"],
    "task manager": ["taskmgr.exe"],
    "taskmgr": ["taskmgr.exe"],
    "command prompt": ["cmd.exe"],
    "cmd": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "windows terminal": ["wt.exe"],
    "vscode": ["Code.exe", "code.cmd"],
    "vs code": ["Code.exe", "code.cmd"],
    "visual studio code": ["Code.exe", "code.cmd"],
    "chrome": ["chrome.exe"],
    "google chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "microsoft edge": ["msedge.exe"],
    "firefox": ["firefox.exe"],
}

_ALLOWED_EXTENSIONS = {".exe"}


class AppLauncher:
    """Discovers installed Windows apps via Registry/PATH and launches safely."""

    def __init__(self, popen_fn=subprocess.Popen) -> None:
        self._popen = popen_fn
        self._cache: dict[str, AppInfo] | None = None

    @staticmethod
    def _normalize(name: str) -> str:
        return " ".join(name.strip().lower().split())

    def discover_apps(self, force_refresh: bool = False) -> dict[str, AppInfo]:
        """Build or return cached map of normalized app names to AppInfo."""
        if self._cache is not None and not force_refresh:
            return dict(self._cache)

        found: dict[str, AppInfo] = {}

        # 1. Windows Registry App Paths (safe read-only lookup)
        if sys.platform == "win32":
            self._scan_registry_app_paths(found)

        # 2. Well-known aliases resolved via System32 / PATH
        for alias, candidates in _KNOWN_ALIASES.items():
            if alias in found:
                continue
            for exe in candidates:
                resolved = self._resolve_executable(exe)
                if resolved:
                    found[alias] = AppInfo(name=alias, executable=resolved, source="system")
                    break

        self._cache = found
        return dict(found)

    def _scan_registry_app_paths(self, found: dict[str, AppInfo]) -> None:
        import winreg  # imported conditionally for cross-platform testability

        subkey = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
        hives = [
            (winreg.HKEY_CURRENT_USER, "hkcu"),
            (winreg.HKEY_LOCAL_MACHINE, "hklm"),
        ]
        for hive, label in hives:
            try:
                with winreg.OpenKey(hive, subkey) as root:
                    index = 0
                    while True:
                        try:
                            entry_name = winreg.EnumKey(root, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            with winreg.OpenKey(root, entry_name) as app_key:
                                exe_path, _ = winreg.QueryValueEx(app_key, "")
                        except OSError:
                            continue
                        if not exe_path or not isinstance(exe_path, str):
                            continue
                        cleaned = os.path.expandvars(exe_path.strip().strip('"'))
                        path = Path(cleaned)
                        if path.suffix.lower() not in _ALLOWED_EXTENSIONS or not path.is_file():
                            continue
                        stem = self._normalize(path.stem)
                        key_name = self._normalize(entry_name.removesuffix(".exe"))
                        info = AppInfo(
                            name=key_name,
                            executable=str(path),
                            source=f"registry:{label}",
                        )
                        found.setdefault(key_name, info)
                        found.setdefault(stem, info)
            except OSError:
                continue

    @staticmethod
    def _resolve_executable(candidate: str) -> str | None:
        # Check PATH first
        resolved = shutil.which(candidate)
        if resolved and Path(resolved).suffix.lower() in _ALLOWED_EXTENSIONS:
            return str(Path(resolved).resolve())

        # Check Windows system directories directly
        if sys.platform == "win32":
            system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
            for sub in ("System32", ""):
                target = Path(system_root) / sub / candidate
                if target.is_file() and target.suffix.lower() in _ALLOWED_EXTENSIONS:
                    return str(target.resolve())
        return None

    def resolve_app(self, app_name: str) -> AppInfo | None:
        """Resolve a user-friendly app name to a discovered executable."""
        normalized = self._normalize(app_name)
        if not normalized:
            return None
        # Reject shell metacharacters or path traversal attempts in app names
        if any(ch in normalized for ch in (";", "&", "|", "`", "$", "\n", "\r")):
            return None
        if normalized.endswith(".exe"):
            normalized_no_ext = normalized.removesuffix(".exe")
        else:
            normalized_no_ext = normalized

        apps = self.discover_apps()
        if normalized in apps:
            return apps[normalized]
        if normalized_no_ext in apps:
            return apps[normalized_no_ext]

        # Match aliases explicitly pointing to registry entries (e.g. "vs code" -> "code")
        for candidate in _KNOWN_ALIASES.get(normalized_no_ext, []):
            cand_key = self._normalize(candidate.removesuffix(".exe"))
            if cand_key in apps:
                return apps[cand_key]
            resolved = self._resolve_executable(candidate)
            if resolved:
                return AppInfo(name=normalized_no_ext, executable=resolved, source="system")

        # Substring fallback ONLY against discovered apps (never arbitrary paths)
        for key, info in apps.items():
            if len(normalized_no_ext) >= 3 and (
                normalized_no_ext == key or key.startswith(normalized_no_ext)
            ):
                return info

        return None

    def launch(self, app_name: str) -> tuple[AppInfo, int]:
        """Launch a resolved app with shell=False and return (AppInfo, pid)."""
        info = self.resolve_app(app_name)
        if info is None:
            raise ValueError(
                f"Application '{app_name}' was not found among installed or allowlisted apps."
            )

        exe_path = Path(info.executable)
        if exe_path.suffix.lower() not in _ALLOWED_EXTENSIONS:
            raise ValueError(f"Refusing to launch non-executable path: {exe_path.name}")

        popen_kwargs: dict = {"shell": False}
        if sys.platform == "win32":
            # Detach GUI child cleanly so closing backend doesn't crash launched apps
            popen_kwargs["creationflags"] = (
                subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            )

        logger.info("Launching app '%s' -> %s", info.name, info.executable)
        proc = self._popen([info.executable], **popen_kwargs)
        return info, int(proc.pid)
