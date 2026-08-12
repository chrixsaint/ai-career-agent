"""Groq provider adapter implementing the AIProvider abstraction."""

from __future__ import annotations

from groq import APIStatusError, AsyncGroq, GroqError
from pydantic import ValidationError

from app.services.ai.base import AIProvider, AIRequest, AIResponse, T
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIInferenceError,
    AIRateLimitError,
    AIValidationError,
)


class GroqProvider(AIProvider):
    """Groq adapter for provider-independent text generation."""

    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.3-70b-versatile",
    ) -> None:
        self.api_key = api_key
        self.model = model

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    async def generate_text(self, request: AIRequest) -> AIResponse:
        self._ensure_configured()
        client = AsyncGroq(api_key=self.api_key)

        try:
            completion = await client.chat.completions.create(
                model=self.model,
                messages=self._build_messages(request),
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
        except APIStatusError as exc:
            raise self._map_status_error(exc) from exc
        except GroqError as exc:
            raise AIInferenceError("Groq text generation failed") from exc
        except Exception as exc:
            raise AIInferenceError("Groq text generation failed") from exc

        content = completion.choices[0].message.content
        if not content:
            raise AIInferenceError("Groq returned empty text response")

        usage = getattr(completion, "usage", None)
        return AIResponse(
            text=content,
            prompt_tokens=getattr(usage, "prompt_tokens", None),
            completion_tokens=getattr(usage, "completion_tokens", None),
        )

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[T],
    ) -> T:
        self._ensure_configured()
        client = AsyncGroq(api_key=self.api_key)

        try:
            completion = await client.chat.completions.create(
                model=self.model,
                messages=self._build_messages(request),
                response_format={"type": "json_object"},
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
        except APIStatusError as exc:
            raise self._map_status_error(exc) from exc
        except GroqError as exc:
            raise AIInferenceError("Groq structured generation failed") from exc
        except Exception as exc:
            raise AIInferenceError("Groq structured generation failed") from exc

        content = completion.choices[0].message.content
        if not content:
            raise AIInferenceError("Groq returned empty structured response")

        try:
            return response_model.model_validate_json(content)
        except ValidationError as exc:
            raise AIValidationError("Groq structured output validation failed") from exc

    def _ensure_configured(self) -> None:
        if not self.is_configured():
            raise AIConfigurationError("Groq API key is not configured")

    @staticmethod
    def _map_status_error(error: APIStatusError) -> Exception:
        if error.status_code == 429:
            return AIRateLimitError("Groq API rate limit exceeded")
        return AIInferenceError("Groq API request failed")

    @staticmethod
    def _build_messages(request: AIRequest) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})
        messages.append({"role": "user", "content": request.prompt})
        return messages
