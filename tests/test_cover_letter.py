from __future__ import annotations

import inspect

import pytest

from app.services.ai.base import AIProvider, AIRequest, AIResponse
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIInferenceError,
    AIRateLimitError,
    AIValidationError,
)
from app.services.ai.mock import MockAIProvider
from app.services.assistance import CoverLetterGenerationService
from app.services.assistance import cover_letter as cover_letter_module


class SequencedTextProvider(AIProvider):
    def __init__(
        self,
        *,
        outcomes: list[AIResponse | Exception],
        configured: bool = True,
    ) -> None:
        self._outcomes = list(outcomes)
        self._configured = configured
        self.calls: list[AIRequest] = []

    def is_configured(self) -> bool:
        return self._configured

    async def generate_text(self, request: AIRequest) -> AIResponse:
        self.calls.append(request)
        if not self._outcomes:
            raise AIInferenceError("No queued outcome")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[object],
    ) -> object:  # pragma: no cover
        raise NotImplementedError


@pytest.mark.anyio
async def test_prompt_demarcation() -> None:
    job_title = "Senior Backend Engineer"
    company_name = "Acme Robotics"
    job_description = (
        "Design backend services and improve observability for production systems."
    )
    career_history = (
        "Experience: Built Python APIs with FastAPI.\nEducation: BSc Computer Science."
    )
    tone = "Emphasize reliability and cross-team collaboration."

    provider = MockAIProvider(text_responses=[AIResponse(text="draft")])
    service = CoverLetterGenerationService(primary_provider=provider)

    await service.generate_cover_letter_draft(
        job_title=job_title,
        job_description=job_description,
        company_name=company_name,
        career_history=career_history,
        tone_instructions=tone,
    )

    request = provider.calls[0]
    assert "<role_context>" in request.prompt
    assert "</role_context>" in request.prompt
    assert "<job_specification>" in request.prompt
    assert "</job_specification>" in request.prompt
    assert "<candidate_career_history>" in request.prompt
    assert "</candidate_career_history>" in request.prompt
    assert "<style_and_tone_instructions>" in request.prompt
    assert "</style_and_tone_instructions>" in request.prompt
    assert company_name in request.prompt
    assert job_title in request.prompt
    assert job_description in request.prompt
    assert career_history in request.prompt
    assert tone in request.prompt


@pytest.mark.anyio
async def test_generation_success() -> None:
    draft = "Dear Hiring Team at Acme Robotics,\n\nThank you for your time."
    provider = MockAIProvider(text_responses=[AIResponse(text=draft)])
    service = CoverLetterGenerationService(primary_provider=provider)

    result = await service.generate_cover_letter_draft(
        job_title="Backend Engineer",
        job_description="Build backend APIs.",
        company_name="Acme Robotics",
        career_history="Experience: Built Python APIs.",
    )

    assert len(provider.calls) == 1
    assert provider.calls[0].temperature == 0.0
    assert result == draft


@pytest.mark.anyio
async def test_rate_limit_failover() -> None:
    primary = SequencedTextProvider(outcomes=[AIRateLimitError("rate limited")])
    fallback = SequencedTextProvider(
        outcomes=[AIResponse(text="Fallback-generated cover letter draft")]
    )
    service = CoverLetterGenerationService(
        primary_provider=primary,
        fallback_provider=fallback,
    )

    result = await service.generate_cover_letter_draft(
        job_title="Backend Engineer",
        job_description="Build backend APIs.",
        company_name="Acme Robotics",
        career_history="Experience: Built Python APIs.",
    )

    assert result == "Fallback-generated cover letter draft"
    assert len(primary.calls) == 1
    assert len(fallback.calls) == 1


@pytest.mark.anyio
async def test_unconfigured_primary_raises_error() -> None:
    primary = MockAIProvider(configured=False)
    service = CoverLetterGenerationService(primary_provider=primary)

    with pytest.raises(AIConfigurationError):
        await service.generate_cover_letter_draft(
            job_title="Backend Engineer",
            job_description="Build backend APIs.",
            company_name="Acme Robotics",
            career_history="Experience: Built Python APIs.",
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("job_title", "job_description", "company_name", "career_history"),
    [
        ("", "Build backend APIs.", "Acme Robotics", "Experience: Built Python APIs."),
        ("Backend Engineer", "", "Acme Robotics", "Experience: Built Python APIs."),
        (
            "Backend Engineer",
            "Build backend APIs.",
            "",
            "Experience: Built Python APIs.",
        ),
        ("Backend Engineer", "Build backend APIs.", "Acme Robotics", ""),
    ],
)
async def test_empty_input_validation(
    *,
    job_title: str,
    job_description: str,
    company_name: str,
    career_history: str,
) -> None:
    provider = MockAIProvider(text_responses=[AIResponse(text="unused")])
    service = CoverLetterGenerationService(primary_provider=provider)

    with pytest.raises(AIValidationError):
        await service.generate_cover_letter_draft(
            job_title=job_title,
            job_description=job_description,
            company_name=company_name,
            career_history=career_history,
        )


def test_no_direct_provider_sdk_calls_in_service_module() -> None:
    source = inspect.getsource(cover_letter_module)
    assert "from google" not in source
    assert "google.genai" not in source
    assert "from groq" not in source
    assert "AsyncGroq" not in source
