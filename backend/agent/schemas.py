"""Pydantic schemas shared across planner, orchestrator, API, and WebSocket."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class AgentState(StrEnum):
    IDLE = "Idle"
    LISTENING = "Listening"
    THINKING = "Thinking"
    PLANNING = "Planning"
    EXECUTING = "Executing"
    WAITING_PERMISSION = "WaitingPermission"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


class PermissionTier(StrEnum):
    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"
    NETWORK = "network"
    TERMINAL = "terminal"


class TaskStatus(StrEnum):
    PLANNED = "planned"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class PlanStep(BaseModel):
    id: str = Field(..., min_length=1)
    tool: str = Field(..., min_length=1)
    args: dict[str, Any] = Field(default_factory=dict)
    expected_outcome: str = Field(..., min_length=1)
    requires_permission: bool = False


class TaskPlan(BaseModel):
    goal: str = Field(..., min_length=1)
    steps: list[PlanStep] = Field(default_factory=list)
    clarifying_question: str | None = None
    spoken_summary: str | None = None


class ToolSpec(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]
    permission_tier: PermissionTier
    timeout_seconds: float


class ToolExecutionResult(BaseModel):
    success: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    evidence: str | None = None


class TaskStepRecord(BaseModel):
    id: str
    idx: int
    tool_name: str
    args: dict[str, Any] = Field(default_factory=dict)
    expected_outcome: str = ""
    status: StepStatus = StepStatus.PENDING
    result: ToolExecutionResult | None = None
    error: str | None = None
    started_at: str | None = None
    completed_at: str | None = None


class TaskRecord(BaseModel):
    id: str
    user_instruction: str
    goal: str | None = None
    status: TaskStatus = TaskStatus.PLANNED
    steps: list[TaskStepRecord] = Field(default_factory=list)
    summary: str | None = None
    clarifying_question: str | None = None
    error: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    started_at: str | None = None
    completed_at: str | None = None


class CommandRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=4000)
    conversation_id: str | None = None
    mode: str = Field(default="default", pattern="^(default|developer|research)$")
    language: str = Field(default="auto", pattern="^(auto|en|hi|hinglish)$")


class CommandResponse(BaseModel):
    task_id: str
    status: TaskStatus


class CancelResponse(BaseModel):
    task_id: str
    cancelled: bool
    status: TaskStatus


class OllamaStatus(BaseModel):
    reachable: bool
    base_url: str
    configured_model: str
    model_available: bool
    active_model: str | None = None
    available_models: list[str] = Field(default_factory=list)
    error: str | None = None


class HealthResponse(BaseModel):
    status: str
    version: str
    agent_state: AgentState
    active_task_id: str | None = None
    ollama: OllamaStatus


class PermissionDecision(BaseModel):
    approved: bool
    allow_for_task: bool = False


class PermissionDecisionResponse(BaseModel):
    request_id: str
    resolved: bool
    approved: bool


class AuditLogEntry(BaseModel):
    id: int
    timestamp: str
    actor: str
    action: str
    target: str | None = None
    permission_tier: str | None = None
    approved_by_user: bool | None = None
    result: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)
    language: str | None = Field(default=None, pattern="^(en|hi|hinglish)$")


class TranscriptionResponse(BaseModel):
    text: str
    normalized_text: str = ""
    language: str | None = None
    language_tag: str = "en"
    script: str = "latin"
    duration_seconds: float
    speech_detected: bool
    is_interruption: bool = False
    is_wake_word: bool = False
    is_exit_phrase: bool = False
    command_after_wake: str | None = None


class VoiceStatusResponse(BaseModel):
    stt: dict[str, Any]
    tts: dict[str, Any]
    wakeword: dict[str, Any]


class WSEvent(BaseModel):
    type: str
    payload: dict[str, Any]
    timestamp: str = Field(default_factory=utc_now_iso)
