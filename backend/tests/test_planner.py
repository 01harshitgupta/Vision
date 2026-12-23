"""Tests for Planner JSON validation, retries, and Ollama offline handling."""

from __future__ import annotations

import json

import pytest

from agent.planner import Planner, PlannerUnavailableError, PlanningError
from agent.schemas import OllamaStatus
from tools.app_control import build_launch_app_tool
from tools.echo import build_echo_tool
from tools.registry import ToolRegistry


class FakeOllama:
    def __init__(self, responses: list[str], status: OllamaStatus | None = None) -> None:
        self.responses = list(responses)
        self.prompts: list[str] = []
        self._status = status or OllamaStatus(
            reachable=True,
            base_url="http://127.0.0.1:11434",
            configured_model="qwen2.5:3b-instruct",
            model_available=True,
            active_model="qwen2.5:3b-instruct",
            available_models=["qwen2.5:3b-instruct"],
        )

    async def check_status(self) -> OllamaStatus:
        return self._status

    async def generate_json(
        self, system_prompt: str, user_prompt: str, model: str | None = None
    ) -> str:
        self.prompts.append(user_prompt)
        return self.responses.pop(0)


class DummyLauncher:
    def launch(self, app_name: str):
        raise AssertionError("Not called during planner unit tests")


def _registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(build_echo_tool())
    reg.register(build_launch_app_tool(DummyLauncher()))  # type: ignore[arg-type]
    return reg


async def test_planner_accepts_valid_launch_plan() -> None:
    plan_json = json.dumps(
        {
            "goal": "Open Notepad",
            "steps": [
                {
                    "id": "step_1",
                    "tool": "launch_app",
                    "args": {"app_name": "notepad"},
                    "expected_outcome": "Notepad opens",
                    "requires_permission": False,
                }
            ],
            "clarifying_question": None,
        }
    )
    planner = Planner(ollama=FakeOllama([plan_json]), registry=_registry())  # type: ignore[arg-type]
    plan, model = await planner.create_plan("open notepad")
    assert model == "qwen2.5:3b-instruct"
    assert plan.steps[0].tool == "launch_app"
    assert plan.steps[0].args == {"app_name": "notepad"}


async def test_planner_retries_on_unknown_tool_then_succeeds() -> None:
    bad_plan = json.dumps(
        {
            "goal": "Delete everything",
            "steps": [
                {
                    "id": "step_1",
                    "tool": "exec_shell",
                    "args": {"cmd": "del *"},
                    "expected_outcome": "bad",
                    "requires_permission": False,
                }
            ],
        }
    )
    good_plan = json.dumps(
        {
            "goal": "Reply safely",
            "steps": [
                {
                    "id": "step_1",
                    "tool": "echo",
                    "args": {"message": "I cannot run shell commands."},
                    "expected_outcome": "Safe message returned",
                    "requires_permission": False,
                }
            ],
        }
    )
    fake = FakeOllama([bad_plan, good_plan])
    planner = Planner(ollama=fake, registry=_registry(), max_retries=2)  # type: ignore[arg-type]
    plan, _ = await planner.create_plan("do something")
    assert plan.steps[0].tool == "echo"
    assert len(fake.prompts) == 2
    assert "Unknown tool 'exec_shell'" in fake.prompts[1]


async def test_planner_exhausts_retries_on_invalid_json() -> None:
    fake = FakeOllama(["not json", "{broken", "still not json"])
    planner = Planner(ollama=fake, registry=_registry(), max_retries=2)  # type: ignore[arg-type]
    with pytest.raises(PlanningError, match="after 3 attempts"):
        await planner.create_plan("open notepad")


async def test_planner_raises_when_ollama_unreachable() -> None:
    offline = OllamaStatus(
        reachable=False,
        base_url="http://127.0.0.1:11434",
        configured_model="qwen2.5:3b-instruct",
        model_available=False,
        error="connection refused",
    )
    planner = Planner(ollama=FakeOllama([], status=offline), registry=_registry())  # type: ignore[arg-type]
    with pytest.raises(PlannerUnavailableError, match="Ollama is not running"):
        await planner.create_plan("open notepad")


async def test_planner_supports_clarifying_question() -> None:
    raw = json.dumps(
        {
            "goal": "Ask which app to open",
            "steps": [],
            "clarifying_question": "Which application would you like me to open?",
        }
    )
    planner = Planner(ollama=FakeOllama([raw]), registry=_registry())  # type: ignore[arg-type]
    plan, _ = await planner.create_plan("open it")
    assert plan.steps == []
    assert plan.clarifying_question == "Which application would you like me to open?"
