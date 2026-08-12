"""Deterministic mock provider for AI abstraction testing."""

from __future__ import annotations

from pydantic import ValidationError

from app.services.ai.base import AIProvider, AIRequest, AIResponse, T
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIError,
    AIInferenceError,
    AIValidationError,
)


class MockAIProvider(AIProvider):
    """In-memory deterministic AI provider test double."""

    def __init__(
        self,
        *,
        configured: bool = True,
        text_responses: list[AIResponse] | None = None,
        structured_responses: list[object] | None = None,
        error_to_raise: AIError | None = None,
    ) -> None:
        self.calls: list[AIRequest] = []
        self._configured = configured
        self._text_responses = list(text_responses or [])
        self._structured_responses = list(structured_responses or [])
        self.error_to_raise = error_to_raise

    def queue_text_response(self, response: AIResponse) -> None:
        """Queue a deterministic response for the next generate_text call."""
        self._text_responses.append(response)

    def queue_structured_response(self, response: object) -> None:
        """Queue a deterministic response for the next structured call."""
        self._structured_responses.append(response)

    def is_configured(self) -> bool:
        return self._configured

    def _assert_ready(self) -> None:
        if self.error_to_raise is not None:
            raise self.error_to_raise

        if not self.is_configured():
            raise AIConfigurationError("Mock provider is not configured")

    async def generate_text(self, request: AIRequest) -> AIResponse:
        self.calls.append(request)
        self._assert_ready()

        if not self._text_responses:
            raise AIInferenceError("No mock text response configured")

        return self._text_responses.pop(0)

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[T],
    ) -> T:
        self.calls.append(request)
        self._assert_ready()

        if not self._structured_responses:
            raise AIInferenceError("No mock structured response configured")

        payload = self._structured_responses.pop(0)
        if isinstance(payload, response_model):
            return payload

        try:
            return response_model.model_validate(payload)
        except ValidationError as exc:
            raise AIValidationError("Structured output validation failed") from exc
