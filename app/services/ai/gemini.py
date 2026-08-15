"""Gemini provider adapter implementing the AIProvider abstraction."""

from __future__ import annotations

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from app.services.ai.base import AIProvider, AIRequest, AIResponse, T
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIInferenceError,
    AIRateLimitError,
    AIValidationError,
)


class GeminiProvider(AIProvider):
    """Google Gemini adapter for provider-independent text generation."""

    def __init__(self, api_key: str, model: str = "gemini-3.5-flash-lite") -> None:
        self.api_key = api_key
        self.model = model

    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    async def generate_text(self, request: AIRequest) -> AIResponse:
        self._ensure_configured()
        client = genai.Client(api_key=self.api_key)

        config = types.GenerateContentConfig(
            system_instruction=request.system_instruction,
            temperature=request.temperature,
            max_output_tokens=request.max_tokens,
        )

        try:
            response = await client.aio.models.generate_content(
                model=self.model,
                contents=request.prompt,
                config=config,
            )
        except genai_errors.APIError as exc:
            raise self._map_api_error(exc) from exc
        except Exception as exc:
            raise AIInferenceError("Gemini text generation failed") from exc

        text = getattr(response, "text", None)
        if not text:
            raise AIInferenceError("Gemini returned empty text response")

        usage = getattr(response, "usage_metadata", None)
        return AIResponse(
            text=text,
            prompt_tokens=getattr(usage, "prompt_token_count", None),
            completion_tokens=getattr(usage, "candidates_token_count", None),
        )

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[T],
    ) -> T:
        self._ensure_configured()
        client = genai.Client(api_key=self.api_key)

        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=response_model,
            system_instruction=request.system_instruction,
            temperature=request.temperature,
            max_output_tokens=request.max_tokens,
        )

        try:
            response = await client.aio.models.generate_content(
                model=self.model,
                contents=request.prompt,
                config=config,
            )
        except genai_errors.APIError as exc:
            raise self._map_api_error(exc) from exc
        except Exception as exc:
            raise AIInferenceError("Gemini structured generation failed") from exc

        text = getattr(response, "text", None)
        if not text:
            raise AIInferenceError("Gemini returned empty structured response")

        try:
            return response_model.model_validate_json(text)
        except ValidationError as exc:
            raise AIValidationError(
                "Gemini structured output validation failed",
            ) from exc

    def _ensure_configured(self) -> None:
        if not self.is_configured():
            raise AIConfigurationError("Gemini API key is not configured")

    @staticmethod
    def _map_api_error(error: genai_errors.APIError) -> Exception:
        status = getattr(error, "status_code", None) or getattr(error, "code", None)
        if status == 429:
            return AIRateLimitError("Gemini API rate limit exceeded")
        return AIInferenceError(
            f"Gemini API request failed: status={status}, message={error}"
        )
