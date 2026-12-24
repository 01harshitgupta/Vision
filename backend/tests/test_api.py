"""Integration tests for FastAPI routes, orchestrator, permissions, audit log, and WS."""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from agent.schemas import OllamaStatus
from agent.verifier import ActionVerifier
from main import create_app
from security.audit_log import AuditLog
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


def test_health_and_tools_endpoints(tmp_path: Path) -> None:
    app = create_app(
        ollama_client=FakeOllama([], reachable=False),  # type: ignore[arg-type]
        audit_log=AuditLog(tmp_path / "audit.db"),
    )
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
        assert names == {
            "echo",
            "launch_app",
            "focus_window",
            "read_ui",
            "screenshot",
            "close_app",
            "type_text",
            "press_keys",
            "click",
            "search_files",
            "read_file",
            "find_duplicates",
            "rename_file",
            "create_document",
            "organize_files",
            "delete_files",
            "browser_open",
            "browser_search",
            "browser_extract",
            "browser_fill_form",
            "browser_download",
            "remember",
            "recall",
            "run_terminal",
            "run_tests",
            "adjust_volume",
        }


def test_command_open_notepad_end_to_end_and_ws_events(tmp_path: Path) -> None:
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
    verifier = ActionVerifier(pid_check=lambda pid: pid == 9999)
    app = create_app(
        ollama_client=FakeOllama([plan_json]),  # type: ignore[arg-type]
        app_launcher=launcher,  # type: ignore[arg-type]
        audit_log=AuditLog(tmp_path / "audit.db"),
        verifier=verifier,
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

        audit = client.get("/audit?limit=10")
        assert audit.status_code == 200
        actions = {row["action"] for row in audit.json()}
        assert {"task_submitted", "launch_app"} <= actions


def test_write_tool_requires_permission_and_denial_stops_task(tmp_path: Path) -> None:
    plan_json = json.dumps(
        {
            "goal": "Type text",
            "steps": [
                {
                    "id": "step_1",
                    "tool": "type_text",
                    "args": {"text": "hello"},
                    "expected_outcome": "Type hello",
                    "requires_permission": True,
                }
            ],
        }
    )
    app = create_app(
        ollama_client=FakeOllama([plan_json]),  # type: ignore[arg-type]
        audit_log=AuditLog(tmp_path / "audit.db"),
    )

    with TestClient(app) as client, client.websocket_connect("/ws") as ws:
        ws.receive_json()  # initial status
        resp = client.post("/commands", json={"instruction": "type hello"})
        assert resp.status_code == 202
        task_id = resp.json()["task_id"]

        request_id = None
        for _ in range(10):
            ev = ws.receive_json()
            if ev["type"] == "permission_request":
                request_id = ev["payload"]["request_id"]
                assert ev["payload"]["tool"] == "type_text"
                assert ev["payload"]["tier"] == "write"
                break
        assert request_id is not None

        decision = client.post(
            f"/permissions/{request_id}/decision",
            json={"approved": False, "allow_for_task": False},
        )
        assert decision.status_code == 200
        assert decision.json()["resolved"] is True

        task = _wait_for_terminal(client, task_id)
        assert task["status"] == "failed"
        assert task["steps"][0]["status"] == "skipped"


def test_cancel_running_task(tmp_path: Path) -> None:
    slow_ollama = FakeOllama([json.dumps({"goal": "x", "steps": []})], delay=5.0)
    app = create_app(
        ollama_client=slow_ollama,  # type: ignore[arg-type]
        audit_log=AuditLog(tmp_path / "audit.db"),
    )

    with TestClient(app) as client:
        resp = client.post("/commands", json={"instruction": "open notepad"})
        assert resp.status_code == 202
        task_id = resp.json()["task_id"]

        cancel = client.post(f"/tasks/{task_id}/cancel")
        assert cancel.status_code == 200
        assert cancel.json()["cancelled"] is True
        assert cancel.json()["status"] == "cancelled"


def test_memory_notes_and_workflow_replay_endpoints(tmp_path: Path) -> None:
    app = create_app(
        ollama_client=FakeOllama([], reachable=False),  # type: ignore[arg-type]
        audit_log=AuditLog(tmp_path / "jarvis.db"),
    )
    with TestClient(app) as client:
        note = client.post(
            "/memory/notes",
            json={"content": "Prefer concise reports", "kind": "preference"},
        )
        assert note.status_code == 201
        note_id = note.json()["id"]

        listed = client.get("/memory/notes?query=concise")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        wf = client.post(
            "/workflows",
            json={
                "name": "Smoke Echo",
                "description": "Quick echo workflow",
                "steps": [
                    {
                        "id": "step_1",
                        "tool": "echo",
                        "args": {"message": "workflow ok"},
                        "expected_outcome": "Echoes message",
                        "requires_permission": False,
                    }
                ],
            },
        )
        assert wf.status_code == 201
        wf_id = wf.json()["id"]

        run = client.post(f"/workflows/{wf_id}/run")
        assert run.status_code == 202
        task = _wait_for_terminal(client, run.json()["task_id"])
        assert task["status"] == "completed"
        assert task["summary"] == "workflow ok"

        assert client.delete(f"/memory/notes/{note_id}").status_code == 200
        assert client.delete(f"/workflows/{wf_id}").status_code == 200
