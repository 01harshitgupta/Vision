"""Integration tests for FastAPI routes, orchestrator, cancellation, and WebSocket."""

from __future__ import annotations

import asyncio
import json
import time

from fastapi.testclient import TestClient

from agent.schemas import OllamaStatus
from main import create_app
from services.app_launcher import AppInfo


class FakeOllama:
    def __init__(self, responses: list[str], delay: float = 0.0, reachable: bool = True) -> None:
        self.responses = list(responses)
        self.delay = delay
        self.reachable = reachable

    async def check_status(self) -> OllamaStatus:
        return OllamaStatus(
            reachable=self.reachable,
            base_url="http://127.0.0.1:11434",
            configured_model="qwen2.5:3b-instruct",
            model_available=self.reachable,
            active_model="qwen2.5:3b-instruct" if self.reachable else None,
            available_models=["qwen2.5:3b-instruct"] if self.reachable else [],
            error=None if self.reachable else "offline",
        )

    async def generate_json(
        self, system_prompt: str, user_prompt: str, model: str | None = None
    ) -> str:
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.responses.pop(0)


class FakeLauncher:
    def __init__(self) -> None:
        self.launched: list[str] = []

    def launch(self, app_name: str) -> tuple[AppInfo, int]:
        self.launched.append(app_name)
        info = AppInfo(
            name="notepad",
            executable=r"C:\Windows\System32\notepad.exe",
            source="test",
        )
        return info, 9999


def _wait_for_terminal(client: TestClient, task_id: str, timeout: float = 2.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get(f"/tasks/{task_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "failed", "cancelled"):
            return data
        time.sleep(0.02)
    raise AssertionError(f"Task {task_id} did not finish within {timeout}s")


def test_health_and_tools_endpoints() -> None:
    app = create_app(ollama_client=FakeOllama([], reachable=False))  # type: ignore[arg-type]
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["ollama"]["reachable"] is False
        assert body["agent_state"] == "Idle"

        tools = client.get("/tools")
        assert tools.status_code == 200
        names = {t["name"] for t in tools.json()}
        assert names == {"echo", "launch_app"}


def test_command_open_notepad_end_to_end_and_ws_events() -> None:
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
        }
    )
    launcher = FakeLauncher()
    app = create_app(
        ollama_client=FakeOllama([plan_json]),  # type: ignore[arg-type]
        app_launcher=launcher,  # type: ignore[arg-type]
    )

    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        initial = ws.receive_json()
        assert initial["type"] == "status"
        assert initial["payload"]["state"] == "Idle"

        resp = client.post("/commands", json={"instruction": "open notepad"})
        assert resp.status_code == 202
        task_id = resp.json()["task_id"]

        task = _wait_for_terminal(client, task_id)
        assert task["status"] == "completed"
        assert launcher.launched == ["notepad"]
        assert task["steps"][0]["status"] == "success"
        assert "Opened notepad" in task["summary"]

        seen_types = set()
        for _ in range(10):
            ev = ws.receive_json()
            seen_types.add(ev["type"])
            if ev["type"] == "status" and ev["payload"]["state"] == "Completed":
                break
        expected = {"plan", "step_start", "step_result", "assistant_message", "task_complete"}
        assert expected <= seen_types


def test_cancel_running_task() -> None:
    slow_ollama = FakeOllama([json.dumps({"goal": "x", "steps": []})], delay=5.0)
    app = create_app(ollama_client=slow_ollama)  # type: ignore[arg-type]

    with TestClient(app) as client:
        resp = client.post("/commands", json={"instruction": "open notepad"})
        assert resp.status_code == 202
        task_id = resp.json()["task_id"]

        cancel = client.post(f"/tasks/{task_id}/cancel")
        assert cancel.status_code == 200
        assert cancel.json()["cancelled"] is True
        assert cancel.json()["status"] == "cancelled"
