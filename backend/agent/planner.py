"""Natural-language to validated TaskPlan planner using Ollama JSON mode."""

from __future__ import annotations

import json
import logging

from pydantic import ValidationError

from agent.prompts.planner_prompt import build_planner_system_prompt
from agent.schemas import TaskPlan
from services.ollama_client import OllamaClient, OllamaError
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class PlannerUnavailableError(Exception):
    """Raised when Ollama or the configured model is not available."""


class PlanningError(Exception):
    """Raised when the planner fails to produce a valid plan after retries."""


class Planner:
    def __init__(
        self,
        ollama: OllamaClient,
        registry: ToolRegistry,
        max_retries: int = 2,
    ) -> None:
        self.ollama = ollama
        self.registry = registry
        self.max_retries = max_retries

    def _validate_plan(self, raw_json: str) -> TaskPlan:
        try:
            data = json.loads(raw_json)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Output is not valid JSON: {exc}") from exc

        try:
            plan = TaskPlan.model_validate(data)
        except ValidationError as exc:
            raise ValueError(f"Plan failed schema validation: {exc}") from exc

        if not plan.steps and not plan.clarifying_question:
            raise ValueError(
                "Plan must contain at least one step or a clarifying_question."
            )

        validation_errors: list[str] = []
        for step in plan.steps:
            validation_errors.extend(self.registry.validate_call(step.tool, step.args))

        if validation_errors:
            raise ValueError(" ".join(validation_errors))

        return plan

    async def create_plan(
        self,
        instruction: str,
        *,
        mode: str = "default",
        memory_notes: list[dict] | None = None,
        recent_messages: list[dict] | None = None,
        response_language: str = "en",
    ) -> tuple[TaskPlan, str]:
        """Return (validated TaskPlan, active model name)."""
        status = await self.ollama.check_status()
        if not status.reachable:
            raise PlannerUnavailableError(
                "Ollama is not running at "
                f"{status.base_url}. Install from https://ollama.com "
                "(or run: winget install Ollama.Ollama) and start Ollama."
            )
        if not status.model_available or not status.active_model:
            raise PlannerUnavailableError(
                f"No compatible Ollama model found (configured: '{status.configured_model}'). "
                f"Run: ollama pull {status.configured_model}"
            )

        system_prompt = build_planner_system_prompt(
            self.registry.catalog_for_prompt(),
            mode=mode,
            memory_notes=memory_notes,
            recent_messages=recent_messages,
            response_language=response_language,
        )
        user_prompt = f"User instruction: {instruction.strip()}"
        last_error: str | None = None

        for attempt in range(self.max_retries + 1):
            prompt = user_prompt
            if last_error:
                prompt = (
                    f"{user_prompt}\n\n"
                    f"Your previous JSON output was rejected:\n{last_error}\n"
                    "Return a corrected JSON TaskPlan only."
                )

            try:
                raw = await self.ollama.generate_json(
                    system_prompt=system_prompt,
                    user_prompt=prompt,
                    model=status.active_model,
                )
            except OllamaError as exc:
                raise PlannerUnavailableError(str(exc)) from exc

            try:
                plan = self._validate_plan(raw)
                return plan, status.active_model
            except ValueError as exc:
                last_error = str(exc)
                logger.warning(
                    "Planner validation failed (attempt %d/%d): %s",
                    attempt + 1,
                    self.max_retries + 1,
                    last_error,
                )

        raise PlanningError(
            f"Planner could not produce a valid plan after {self.max_retries + 1} attempts. "
            f"Last error: {last_error}"
        )
