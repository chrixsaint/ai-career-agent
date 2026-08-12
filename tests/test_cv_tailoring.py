from __future__ import annotations

import pytest

from app.services.ai.base import AIProvider, AIRequest, AIResponse
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIInferenceError,
    AIRateLimitError,
    AIValidationError,
)
from app.services.ai.mock import MockAIProvider
from app.services.assistance import (
    CVTailoringItem,
    CVTailoringService,
    CVTailoringSuggestions,
)


class SequencedProvider(AIProvider):
    def __init__(
        self,
        *,
        outcomes: list[CVTailoringSuggestions | Exception],
        configured: bool = True,
    ) -> None:
        self._outcomes = list(outcomes)
        self._configured = configured
        self.calls: list[AIRequest] = []

    def is_configured(self) -> bool:
        return self._configured

    async def generate_text(self, request: AIRequest) -> AIResponse:  # pragma: no cover
        raise NotImplementedError

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[CVTailoringSuggestions],
    ) -> CVTailoringSuggestions:
        self.calls.append(request)
        if not self._outcomes:
            raise AIInferenceError("No queued outcome")

        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return response_model.model_validate(outcome)


def _valid_suggestions(*, original_text: str) -> CVTailoringSuggestions:
    return CVTailoringSuggestions(
        alignments=["Strong Python and backend API experience"],
        gaps=["No explicit Kubernetes production ownership"],
        recommendations=[
            CVTailoringItem(
                target_section="Experience",
                original_text=original_text,
                suggested_revision=(
                    "Led Python API delivery using FastAPI for cross-team workflows."
                ),
                rationale="Clarifies verified backend impact and role ownership.",
            )
        ],
    )


@pytest.mark.anyio
async def test_prompt_construction() -> None:
    job_title = "Senior Backend Engineer"
    job_description = "Build resilient distributed APIs with Python and observability."
    career_history = (
        "CV: Built FastAPI APIs for data pipelines.\n"
        "EXP: Coordinated on-call rotations and SLO reviews.\n"
        "EDU: BSc Computer Science."
    )

    provider = MockAIProvider(
        structured_responses=[
            _valid_suggestions(
                original_text="CV: Built FastAPI APIs for data pipelines."
            )
        ]
    )
    service = CVTailoringService(primary_provider=provider)

    await service.generate_tailored_recommendations(
        job_title=job_title,
        job_description=job_description,
        career_history=career_history,
    )

    request = provider.calls[0]
    assert "<job_specification>" in request.prompt
    assert "</job_specification>" in request.prompt
    assert "<career_history>" in request.prompt
    assert "</career_history>" in request.prompt
    assert f"Title: {job_title}" in request.prompt
    assert f"Description: {job_description}" in request.prompt
    assert career_history in request.prompt
    for line in career_history.splitlines():
        assert line in request.prompt


@pytest.mark.anyio
async def test_tailoring_success() -> None:
    career_history = "CV: Built FastAPI APIs for data pipelines."
    expected = _valid_suggestions(original_text=career_history)
    provider = MockAIProvider(structured_responses=[expected])
    service = CVTailoringService(primary_provider=provider)

    result = await service.generate_tailored_recommendations(
        job_title="Backend Engineer",
        job_description="Develop APIs and services.",
        career_history=career_history,
    )

    assert result == expected


@pytest.mark.anyio
async def test_strict_hallucination_prevention() -> None:
    provider = MockAIProvider(
        structured_responses=[
            CVTailoringSuggestions(
                alignments=["API development experience"],
                gaps=["No public cloud migration bullets"],
                recommendations=[
                    CVTailoringItem(
                        target_section="Projects",
                        original_text="Invented blockchain optimization at scale",
                        suggested_revision="Expanded platform scalability metrics.",
                        rationale="Adds impact language.",
                    )
                ],
            )
        ]
    )
    service = CVTailoringService(primary_provider=provider)

    with pytest.raises(AIValidationError):
        await service.generate_tailored_recommendations(
            job_title="Backend Engineer",
            job_description="Develop APIs and services.",
            career_history="CV: Built FastAPI APIs for data pipelines.",
        )


@pytest.mark.anyio
async def test_rate_limit_failover() -> None:
    career_history = "CV: Built FastAPI APIs for data pipelines."
    primary = SequencedProvider(outcomes=[AIRateLimitError("rate limited")])
    fallback = SequencedProvider(
        outcomes=[_valid_suggestions(original_text=career_history)]
    )
    service = CVTailoringService(
        primary_provider=primary,
        fallback_provider=fallback,
    )

    result = await service.generate_tailored_recommendations(
        job_title="Backend Engineer",
        job_description="Develop APIs and services.",
        career_history=career_history,
    )

    assert len(primary.calls) == 1
    assert len(fallback.calls) == 1
    assert result.recommendations[0].original_text == career_history


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("job_title", "job_description", "career_history"),
    [
        (
            "",
            "Develop APIs and services.",
            "CV: Built FastAPI APIs for data pipelines.",
        ),
        ("Backend Engineer", "", "CV: Built FastAPI APIs for data pipelines."),
        ("Backend Engineer", "Develop APIs and services.", ""),
    ],
)
async def test_empty_input_validation(
    *,
    job_title: str,
    job_description: str,
    career_history: str,
) -> None:
    provider = MockAIProvider(structured_responses=[])
    service = CVTailoringService(primary_provider=provider)

    with pytest.raises(AIValidationError):
        await service.generate_tailored_recommendations(
            job_title=job_title,
            job_description=job_description,
            career_history=career_history,
        )


@pytest.mark.anyio
async def test_unconfigured_primary_provider_raises_configuration_error() -> None:
    provider = MockAIProvider(configured=False)
    service = CVTailoringService(primary_provider=provider)

    with pytest.raises(AIConfigurationError):
        await service.generate_tailored_recommendations(
            job_title="Backend Engineer",
            job_description="Develop APIs and services.",
            career_history="CV: Built FastAPI APIs for data pipelines.",
        )
