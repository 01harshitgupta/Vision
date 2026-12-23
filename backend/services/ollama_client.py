"""Async HTTP client for local Ollama server."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from agent.schemas import OllamaStatus

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Raised when Ollama is unreachable or returns an invalid response."""


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        fallback_model: str = "phi3:mini",
        timeout_seconds: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.fallback_model = fallback_model
        self.timeout_seconds = timeout_seconds
        self._transport = transport

    def _client(self, timeout: float | None = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout or self.timeout_seconds),
            transport=self._transport,
        )

    async def list_models(self) -> list[str]:
        """Return installed model names from Ollama."""
        try:
            async with self._client(timeout=5.0) as client:
                response = await client.get("/api/tags")
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise OllamaError(f"Cannot reach Ollama at {self.base_url}: {exc}") from exc

        models = payload.get("models", [])
        return [str(m["name"]) for m in models if isinstance(m, dict) and m.get("name")]

    @staticmethod
    def _match_model(target: str, available: list[str]) -> str | None:
        if target in available:
            return target
        # Match tagless references like "qwen2.5:3b" or "phi3"
        target_base = target.split(":", 1)[0]
        for candidate in available:
            if candidate == f"{target}:latest":
                return candidate
            if ":" not in target and candidate.split(":", 1)[0] == target_base:
                return candidate
        return None

    async def check_status(self) -> OllamaStatus:
        """Check whether Ollama is reachable and the configured/fallback model exists."""
        try:
            available = await self.list_models()
        except OllamaError as exc:
            return OllamaStatus(
                reachable=False,
                base_url=self.base_url,
                configured_model=self.model,
                model_available=False,
                active_model=None,
                available_models=[],
                error=str(exc),
            )

        active = self._match_model(self.model, available)
        if active is None and self.fallback_model:
            active = self._match_model(self.fallback_model, available)

        return OllamaStatus(
            reachable=True,
            base_url=self.base_url,
            configured_model=self.model,
            model_available=active is not None,
            active_model=active,
            available_models=available,
            error=None
            if active is not None
            else (
                f"Model '{self.model}' is not pulled. "
                f"Run: ollama pull {self.model}"
            ),
        )

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
    ) -> str:
        """Request a strict JSON response from Ollama /api/chat."""
        target_model = model or self.model
        body: dict[str, Any] = {
            "model": target_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            async with self._client() as client:
                response = await client.post("/api/chat", json=body)
                if response.status_code == 404:
                    raise OllamaError(
                        f"Model '{target_model}' not found in Ollama. "
                        f"Run: ollama pull {target_model}"
                    )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama request failed ({self.base_url}): {exc}") from exc

        message = payload.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise OllamaError("Ollama returned an empty response.")
        return content.strip()
