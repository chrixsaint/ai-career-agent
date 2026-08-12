from __future__ import annotations

import pytest
from pydantic import BaseModel

from app.services.ai import (
    AIInferenceError,
    AIRateLimitError,
    AIRequest,
    AIResponse,
    AIValidationError,
    MockAIProvider,
)


@pytest.mark.anyio
async def test_generate_text_returns_queued_response_and_tracks_request() -> None:
    request = AIRequest(prompt="Summarize this")
    expected = AIResponse(text="Summary output")
    provider = MockAIProvider(text_responses=[expected])

    result = await provider.generate_text(request)

    assert result == expected
    assert provider.calls == [request]


class User(BaseModel):
    name: str


@pytest.mark.anyio
async def test_generate_structured_output_returns_valid_model() -> None:
    request = AIRequest(prompt="Create a user")
    provider = MockAIProvider(structured_responses=[{"name": "Alice"}])

    result = await provider.generate_structured_output(request, User)

    assert result == User(name="Alice")
    assert provider.calls == [request]


@pytest.mark.anyio
async def test_generate_structured_output_raises_validation_error() -> None:
    request = AIRequest(prompt="Create a user")
    provider = MockAIProvider(structured_responses=[{"missing_name": "Alice"}])

    with pytest.raises(AIValidationError):
        await provider.generate_structured_output(request, User)


@pytest.mark.anyio
async def test_generate_text_propagates_injected_rate_limit_error() -> None:
    request = AIRequest(prompt="Try inference")
    provider = MockAIProvider(error_to_raise=AIRateLimitError("Too many requests"))

    with pytest.raises(AIRateLimitError):
        await provider.generate_text(request)


@pytest.mark.anyio
async def test_generate_text_propagates_injected_inference_error() -> None:
    request = AIRequest(prompt="Try inference")
    provider = MockAIProvider(error_to_raise=AIInferenceError("Inference failed"))

    with pytest.raises(AIInferenceError):
        await provider.generate_text(request)


def test_is_configured_reflects_provider_setup_state() -> None:
    assert MockAIProvider(configured=True).is_configured() is True
    assert MockAIProvider(configured=False).is_configured() is False
