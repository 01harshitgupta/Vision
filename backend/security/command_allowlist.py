"""Strict command allowlist validator for run_terminal / run_tests (shell=False)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "allowed_commands.json"


class CommandRejectedError(PermissionError):
    """Raised when a command or argument violates the allowlist."""


class CommandAllowlist:
    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH) -> None:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        self.allowed_commands: set[str] = {c.lower() for c in data.get("allowed_commands", [])}
        self.blocked_tokens: tuple[str, ...] = tuple(data.get("blocked_arg_tokens", []))

    def validate(self, command: str, args: list[str]) -> tuple[str, list[str]]:
        base = command.strip().lower()
        if not base:
            raise CommandRejectedError("Command must not be empty.")
        if any(sep in base for sep in ("/", "\\")):
            raise CommandRejectedError("Command must be a plain allowlisted executable name.")
        if base.endswith(".exe"):
            base = base.removesuffix(".exe")
        if base not in self.allowed_commands:
            allowed_list = ", ".join(sorted(self.allowed_commands))
            raise CommandRejectedError(
                f"Command '{command}' is not allowlisted. Allowed: {allowed_list}."
            )

        clean_args: list[str] = []
        for raw_arg in args:
            arg = str(raw_arg)
            if "\x00" in arg:
                raise CommandRejectedError("Argument contains null byte.")
            for token in self.blocked_tokens:
                if token in arg:
                    raise CommandRejectedError(
                        f"Argument rejected because it contains disallowed token '{token}'."
                    )
            clean_args.append(arg)

        resolved = shutil.which(base)
        if not resolved:
            raise CommandRejectedError(f"Allowlisted command '{base}' is not installed on PATH.")
        return resolved, clean_args
