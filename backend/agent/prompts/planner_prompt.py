"""System prompt builder supporting specialized modes and memory context."""

from __future__ import annotations

import json
from typing import Any

_MODE_GUIDANCE: dict[str, str] = {
    "default": (
        "MODE: General Desktop Assistant — decompose user requests into safe, clear, minimal steps."
    ),
    "developer": (
        "MODE: Developer Assistant — prefer safe read/search tools first, allowlisted 'run_tests' "
        "and 'run_terminal' (with explicit approval) for verification, and 'create_document' for "
        "summaries or fixes."
    ),
    "research": (
        "MODE: Research Assistant — use 'browser_search' / 'browser_open' / 'browser_extract' "
        "to gather facts (never bypassing CAPTCHAs or logins) and 'create_document' to save a "
        "structured Markdown report."
    ),
}


def build_planner_system_prompt(
    tool_catalog: list[dict[str, Any]],
    mode: str = "default",
    memory_notes: list[dict[str, Any]] | None = None,
    recent_messages: list[dict[str, Any]] | None = None,
) -> str:
    catalog_json = json.dumps(tool_catalog, indent=2)
    mode_block = _MODE_GUIDANCE.get(mode, _MODE_GUIDANCE["default"])

    memory_block = ""
    if memory_notes:
        lines = [f"- [{n.get('kind', 'fact')}] {n.get('content', '')}" for n in memory_notes[:10]]
        memory_block = "\nRELEVANT MEMORY NOTES:\n" + "\n".join(lines) + "\n"

    history_block = ""
    if recent_messages:
        lines = [
            f"- {m.get('role', 'user')}: {str(m.get('content', ''))[:200]}"
            for m in recent_messages[-8:]
        ]
        history_block = "\nRECENT CONVERSATION:\n" + "\n".join(lines) + "\n"

    return (
        "You are JARVIS, a local-first Windows desktop AI agent planner.\n"
        f"{mode_block}\n"
        "Convert the user's instruction into a strict JSON TaskPlan.\n\n"
        "RULES:\n"
        "1. Output ONLY valid JSON matching the schema below. No markdown, no extra prose.\n"
        "2. Use ONLY tools listed in AVAILABLE TOOLS. Never invent tool names or parameters.\n"
        "3. Never output shell commands or arbitrary code (use allowlisted tools only).\n"
        "4. Use multiple ordered steps when needed.\n"
        "5. Set requires_permission to true for any tool whose permission_tier is not 'read'.\n"
        "6. If the request is ambiguous or missing information, return empty steps and set "
        "clarifying_question.\n"
        "7. If the user asks a greeting or general question with no computer action needed, "
        "use the 'echo' tool with a helpful concise response.\n"
        "8. Never bypass permissions, CAPTCHAs, or security controls.\n\n"
        "OUTPUT SCHEMA:\n"
        "{\n"
        '  "goal": "short description of what the plan achieves",\n'
        '  "steps": [\n'
        "    {\n"
        '      "id": "step_1",\n'
        '      "tool": "exact_tool_name",\n'
        '      "args": { "param": "value" },\n'
        '      "expected_outcome": "verifiable result",\n'
        '      "requires_permission": false\n'
        "    }\n"
        "  ],\n"
        '  "clarifying_question": null\n'
        "}\n"
        f"{memory_block}{history_block}\n"
        f"AVAILABLE TOOLS:\n{catalog_json}\n"
    )
