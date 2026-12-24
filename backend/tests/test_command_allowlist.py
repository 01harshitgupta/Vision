"""Security tests for CommandAllowlist preventing injection and arbitrary commands."""

from __future__ import annotations

import pytest

from security.command_allowlist import CommandAllowlist, CommandRejectedError


def test_command_allowlist_blocks_injection_and_unknown_binaries() -> None:
    allowlist = CommandAllowlist()

    for cmd in ("powershell", "cmd", "rm", "del", "curl", "C:/Windows/System32/cmd.exe"):
        with pytest.raises(CommandRejectedError):
            allowlist.validate(cmd, [])

    for bad_args in (
        ["status; whoami"],
        ["status && calc"],
        ["status | findstr x"],
        ["$(calc)"],
        ["--output>out.txt"],
    ):
        with pytest.raises(CommandRejectedError):
            allowlist.validate("git", bad_args)

    exe, clean = allowlist.validate("git", ["status", "--short"])
    assert "git" in exe.lower()
    assert clean == ["status", "--short"]
