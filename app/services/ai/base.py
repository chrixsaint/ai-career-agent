"""Provider-independent contracts for AI service integration."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class AIRequest(BaseModel):
    """Standardized request payload for AI text and structured generation."""

    prompt: str
    system_instruction: str | None = None
    temperature: float = 0.0
    max_tokens: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AIResponse(BaseModel):
    """Standardized text generation response payload."""

    text: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    stop_reason: str | None = None


class AIProvider(ABC):
    """Abstract contract for provider-independent AI generation."""

    @abstractmethod
    async def generate_text(self, request: AIRequest) -> AIResponse:
        """Asynchronously executes plain text generation."""

    @abstractmethod
    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[T],
    ) -> T:
        """Asynchronously returns a validated Pydantic model response."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Synchronously checks if provider credentials are configured."""
