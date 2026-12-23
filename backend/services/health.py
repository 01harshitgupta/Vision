"""Aggregated health check service."""

from __future__ import annotations

from agent.schemas import AgentState, HealthResponse
from services.ollama_client import OllamaClient


class HealthService:
    def __init__(self, version: str, ollama: OllamaClient) -> None:
        self.version = version
        self.ollama = ollama

    async def get_health(
        self,
        agent_state: AgentState,
        active_task_id: str | None = None,
    ) -> HealthResponse:
        ollama_status = await self.ollama.check_status()
        return HealthResponse(
            status="ok",
            version=self.version,
            agent_state=agent_state,
            active_task_id=active_task_id,
            ollama=ollama_status,
        )
