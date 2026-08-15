from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel

from app.services.ai import (
    AIConfigurationError,
    AIInferenceError,
    AIRateLimitError,
    AIRequest,
    AIResponse,
    AIValidationError,
    GeminiProvider,
    GroqProvider,
)

RUN_LIVE_TESTS = os.getenv("RUN_LIVE_AI_TESTS") == "true"


class UserProfile(BaseModel):
    name: str


@pytest.mark.anyio
@patch("app.services.ai.gemini.genai.Client")
async def test_gemini_generate_text_returns_standardized_response(
    mock_client_cls: MagicMock,
) -> None:
    response = SimpleNamespace(
        text="Hello from Gemini",
        usage_metadata=SimpleNamespace(
            prompt_token_count=12,
            candidates_token_count=18,
        ),
    )
    generate_content = AsyncMock(return_value=response)
    mock_client = MagicMock()
    mock_client.aio = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content),
    )
    mock_client_cls.return_value = mock_client

    provider = GeminiProvider(api_key="gemini-key")
    request = AIRequest(
        prompt="Summarize this profile",
        system_instruction="Be concise",
        temperature=0.2,
        max_tokens=150,
    )

    result = await provider.generate_text(request)

    assert result == AIResponse(
        text="Hello from Gemini",
        prompt_tokens=12,
        completion_tokens=18,
    )
    mock_client_cls.assert_called_once_with(api_key="gemini-key")

    kwargs = generate_content.await_args.kwargs
    assert kwargs["model"] == "gemini-3.5-flash-lite"
    assert kwargs["contents"] == request.prompt
    assert kwargs["config"].system_instruction == request.system_instruction
    assert kwargs["config"].temperature == request.temperature
    assert kwargs["config"].max_output_tokens == request.max_tokens


@pytest.mark.anyio
@patch("app.services.ai.gemini.genai.Client")
async def test_gemini_generate_structured_output_validates_json(
    mock_client_cls: MagicMock,
) -> None:
    generate_content = AsyncMock(return_value=SimpleNamespace(text='{"name":"Ava"}'))
    mock_client = MagicMock()
    mock_client.aio = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content),
    )
    mock_client_cls.return_value = mock_client

    provider = GeminiProvider(api_key="gemini-key")
    result = await provider.generate_structured_output(
        AIRequest(prompt="Return a user JSON"),
        UserProfile,
    )

    assert result == UserProfile(name="Ava")
    kwargs = generate_content.await_args.kwargs
    assert kwargs["config"].response_mime_type == "application/json"


@pytest.mark.anyio
@patch("app.services.ai.gemini.genai.Client")
async def test_gemini_maps_rate_limit_errors(
    mock_client_cls: MagicMock,
) -> None:
    api_error = genai_errors.APIError(code=429, response_json={"error": "rate"})
    generate_content = AsyncMock(side_effect=api_error)
    mock_client = MagicMock()
    mock_client.aio = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content),
    )
    mock_client_cls.return_value = mock_client

    provider = GeminiProvider(api_key="gemini-key")

    with pytest.raises(AIRateLimitError):
        await provider.generate_text(AIRequest(prompt="Hello"))


@pytest.mark.anyio
@patch("app.services.ai.groq.AsyncGroq")
async def test_groq_generate_text_returns_standardized_response(
    mock_client_cls: MagicMock,
) -> None:
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Hello from Groq"))],
        usage=SimpleNamespace(prompt_tokens=7, completion_tokens=10),
    )
    create = AsyncMock(return_value=completion)
    mock_client = MagicMock()
    mock_client.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
    mock_client_cls.return_value = mock_client

    provider = GroqProvider(api_key="groq-key")
    request = AIRequest(
        prompt="Summarize this profile",
        system_instruction="Be concise",
        temperature=0.4,
        max_tokens=120,
    )

    result = await provider.generate_text(request)

    assert result == AIResponse(
        text="Hello from Groq",
        prompt_tokens=7,
        completion_tokens=10,
    )
    kwargs = create.await_args.kwargs
    assert kwargs["model"] == "llama-3.3-70b-versatile"
    assert kwargs["temperature"] == request.temperature
    assert kwargs["max_tokens"] == request.max_tokens
    assert kwargs["messages"] == [
        {"role": "system", "content": "Be concise"},
        {"role": "user", "content": "Summarize this profile"},
    ]


@pytest.mark.anyio
@patch("app.services.ai.groq.AsyncGroq")
async def test_groq_generate_structured_output_uses_json_response_format(
    mock_client_cls: MagicMock,
) -> None:
    completion = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"name":"Mia"}'))],
        usage=SimpleNamespace(prompt_tokens=3, completion_tokens=5),
    )
    create = AsyncMock(return_value=completion)
    mock_client = MagicMock()
    mock_client.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
    mock_client_cls.return_value = mock_client

    provider = GroqProvider(api_key="groq-key")
    result = await provider.generate_structured_output(
        AIRequest(prompt="Return a user JSON"),
        UserProfile,
    )

    assert result == UserProfile(name="Mia")
    kwargs = create.await_args.kwargs
    assert kwargs["response_format"] == {"type": "json_object"}


@pytest.mark.anyio
@patch("app.services.ai.groq.AsyncGroq")
async def test_groq_maps_rate_limit_errors(
    mock_client_cls: MagicMock,
) -> None:
    response = httpx.Response(
        status_code=429,
        request=httpx.Request(
            "POST", "https://api.groq.com/openai/v1/chat/completions"
        ),
    )
    from groq import APIStatusError

    api_error = APIStatusError("rate limited", response=response, body={})
    create = AsyncMock(side_effect=api_error)
    mock_client = MagicMock()
    mock_client.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
    mock_client_cls.return_value = mock_client

    provider = GroqProvider(api_key="groq-key")

    with pytest.raises(AIRateLimitError):
        await provider.generate_text(AIRequest(prompt="Hello"))


@pytest.mark.anyio
async def test_providers_raise_configuration_error_when_unconfigured() -> None:
    with pytest.raises(AIConfigurationError):
        await GeminiProvider(api_key="").generate_text(AIRequest(prompt="Hi"))

    with pytest.raises(AIConfigurationError):
        await GroqProvider(api_key="").generate_text(AIRequest(prompt="Hi"))


@pytest.mark.anyio
@patch("app.services.ai.gemini.genai.Client")
async def test_gemini_maps_json_validation_errors(
    mock_client_cls: MagicMock,
) -> None:
    generate_content = AsyncMock(return_value=SimpleNamespace(text='{"invalid":true}'))
    mock_client = MagicMock()
    mock_client.aio = SimpleNamespace(
        models=SimpleNamespace(generate_content=generate_content),
    )
    mock_client_cls.return_value = mock_client

    provider = GeminiProvider(api_key="gemini-key")

    with pytest.raises(AIValidationError):
        await provider.generate_structured_output(
            AIRequest(prompt="Return a user JSON"),
            UserProfile,
        )


@pytest.mark.anyio
@patch("app.services.ai.groq.AsyncGroq")
async def test_groq_maps_non_rate_limit_errors_to_inference_error(
    mock_client_cls: MagicMock,
) -> None:
    from groq import GroqError

    create = AsyncMock(side_effect=GroqError("provider failure"))
    mock_client = MagicMock()
    mock_client.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
    mock_client_cls.return_value = mock_client

    provider = GroqProvider(api_key="groq-key")

    with pytest.raises(AIInferenceError):
        await provider.generate_text(AIRequest(prompt="Hello"))


@pytest.mark.skipif(
    not RUN_LIVE_TESTS,
    reason="Live AI tests are disabled by default",
)
@pytest.mark.anyio
async def test_live_gemini_connectivity() -> None:
    provider = GeminiProvider(api_key=os.getenv("GEMINI_API_KEY", ""))
    result = await provider.generate_text(AIRequest(prompt="Reply with OK"))
    assert result.text


@pytest.mark.skipif(
    not RUN_LIVE_TESTS,
    reason="Live AI tests are disabled by default",
)
@pytest.mark.anyio
async def test_live_groq_connectivity() -> None:
    provider = GroqProvider(api_key=os.getenv("GROQ_API_KEY", ""))
    result = await provider.generate_text(AIRequest(prompt="Reply with OK"))
    assert result.text
