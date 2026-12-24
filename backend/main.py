"""JARVIS FastAPI backend entry point (localhost only)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from agent.orchestrator import TaskOrchestrator
from agent.planner import Planner
from agent.schemas import HealthResponse
from agent.verifier import ActionVerifier
from api.routes_commands import router as commands_router
from api.routes_memory import router as memory_router
from api.routes_security import router as security_router
from api.routes_settings import router as settings_router
from api.routes_tasks import router as tasks_router
from api.routes_voice import router as voice_router
from api.ws import WebSocketManager
from api.ws import router as ws_router
from config import Settings, get_settings
from memory.db import Database
from memory.repository import MemoryRepository
from security.audit_log import AuditLog
from security.command_allowlist import CommandAllowlist
from security.path_guard import PathGuard
from security.permissions import PermissionManager
from services.app_launcher import AppLauncher
from services.health import HealthService
from services.ollama_client import OllamaClient
from services.settings_service import SettingsService
from tools.app_control import build_launch_app_tool
from tools.browser import BrowserSession, build_browser_tools
from tools.document import build_create_document_tool, build_read_file_tool
from tools.echo import build_echo_tool
from tools.file_ops import (
    build_delete_files_tool,
    build_find_duplicates_tool,
    build_organize_files_tool,
    build_rename_file_tool,
    build_search_files_tool,
)
from tools.keyboard_mouse import build_click_tool, build_press_keys_tool, build_type_text_tool
from tools.memory_tool import build_memory_tools
from tools.registry import ToolRegistry
from tools.screenshot import build_screenshot_tool
from tools.system_control import build_adjust_volume_tool
from tools.terminal import build_terminal_tools
from tools.ui_automation import (
    build_close_app_tool,
    build_focus_window_tool,
    build_read_ui_tool,
)
from voice.stt import SpeechToText
from voice.tts import TextToSpeech
from voice.wakeword import WakeWordDetector


def create_app(
    settings: Settings | None = None,
    ollama_client: OllamaClient | None = None,
    app_launcher: AppLauncher | None = None,
    audit_log: AuditLog | None = None,
    verifier: ActionVerifier | None = None,
    stt: SpeechToText | None = None,
    tts: TextToSpeech | None = None,
    path_guard: PathGuard | None = None,
    browser_session: BrowserSession | None = None,
) -> FastAPI:
    cfg = settings or get_settings()

    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )

    ws_manager = WebSocketManager()
    launcher = app_launcher or AppLauncher()
    registry = ToolRegistry()

    # Phase 1 tools
    registry.register(build_echo_tool(timeout_seconds=min(10.0, cfg.tool_timeout_seconds)))
    registry.register(build_launch_app_tool(launcher, timeout_seconds=cfg.tool_timeout_seconds))

    # Phase 2 desktop automation tools
    registry.register(build_focus_window_tool(timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_read_ui_tool(timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_screenshot_tool(timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_close_app_tool(timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_type_text_tool(timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_press_keys_tool(timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_click_tool(timeout_seconds=cfg.tool_timeout_seconds))

    # Phase 4 file intelligence, PDF/document, and Playwright browser tools
    guard = path_guard or PathGuard(allowed_roots=cfg.allowed_roots or None)
    browser = browser_session or BrowserSession()
    registry.register(build_search_files_tool(guard, timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_read_file_tool(guard, timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_find_duplicates_tool(guard, timeout_seconds=60.0))
    registry.register(build_rename_file_tool(guard, timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_create_document_tool(guard, timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_organize_files_tool(guard, timeout_seconds=cfg.tool_timeout_seconds))
    registry.register(build_delete_files_tool(guard, timeout_seconds=cfg.tool_timeout_seconds))
    for tool in build_browser_tools(browser, guard, timeout_seconds=35.0):
        registry.register(tool)

    # Phase 5 SQLite memory, workflows, and allowlisted terminal tools
    db_audit = audit_log or AuditLog(cfg.db_path)
    db = Database(db_audit.db_path)
    memory_repo = MemoryRepository(db)
    settings_service = SettingsService(memory_repo, default_whisper_model=cfg.whisper_model)
    allowlist = CommandAllowlist()
    for tool in build_memory_tools(memory_repo, timeout_seconds=10.0):
        registry.register(tool)
    for tool in build_terminal_tools(allowlist, guard, timeout_seconds=60.0):
        registry.register(tool)

    # Phase 7 safe system controls (adjust_volume = read tier, 0-100% bounded)
    registry.register(build_adjust_volume_tool(timeout_seconds=10.0))

    permissions = PermissionManager(
        emit_event=ws_manager.broadcast,
        timeout_seconds=cfg.permission_timeout_seconds,
    )
    action_verifier = verifier or ActionVerifier()

    ollama = ollama_client or OllamaClient(
        base_url=cfg.ollama_base_url,
        model=cfg.ollama_model,
        fallback_model=cfg.ollama_fallback_model,
        timeout_seconds=cfg.ollama_timeout_seconds,
    )
    planner = Planner(ollama=ollama, registry=registry, max_retries=cfg.planner_max_retries)
    orchestrator = TaskOrchestrator(
        planner=planner,
        registry=registry,
        emit_event=ws_manager.broadcast,
        permissions=permissions,
        verifier=action_verifier,
        audit_log=db_audit,
        memory=memory_repo,
    )
    health_service = HealthService(version=cfg.version, ollama=ollama)
    voice_stt = stt or SpeechToText(
        model_name=cfg.whisper_model,
        idle_unload_seconds=cfg.whisper_idle_unload_seconds,
    )
    voice_tts = tts or TextToSpeech(voices_dir=cfg.piper_voices_dir)
    voice_wakeword = WakeWordDetector(enabled=cfg.wakeword_enabled)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await app.state.orchestrator.shutdown()
        await app.state.browser.close()
        app.state.stt.unload()

    app = FastAPI(title="JARVIS Backend", version=cfg.version, lifespan=lifespan)
    app.state.settings = cfg
    app.state.ws_manager = ws_manager
    app.state.registry = registry
    app.state.ollama = ollama
    app.state.audit_log = db_audit
    app.state.memory = memory_repo
    app.state.settings_service = settings_service
    app.state.permissions = permissions
    app.state.orchestrator = orchestrator
    app.state.health_service = health_service
    app.state.path_guard = guard
    app.state.browser = browser
    app.state.stt = voice_stt
    app.state.tts = voice_tts
    app.state.wakeword = voice_wakeword

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.get("/health", response_model=HealthResponse)
    async def health(request: Request) -> HealthResponse:
        service: HealthService = request.app.state.health_service
        orch: TaskOrchestrator = request.app.state.orchestrator
        return await service.get_health(
            agent_state=orch.state,
            active_task_id=orch.active_task_id,
        )

    app.include_router(commands_router)
    app.include_router(tasks_router)
    app.include_router(memory_router)
    app.include_router(settings_router)
    app.include_router(security_router)
    app.include_router(voice_router)
    app.include_router(ws_router)
    return app


app = create_app()


if __name__ == "__main__":
    cfg = get_settings()
    uvicorn.run(
        "main:app",
        host=cfg.host,
        port=cfg.port,
        log_level=cfg.log_level.lower(),
    )
