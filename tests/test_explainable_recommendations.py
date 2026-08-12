from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone

import pytest

from app.services.ai.base import AIProvider, AIRequest, AIResponse
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIInferenceError,
    AIRateLimitError,
)
from app.services.collection.models import RawJobCapture, RawJobSource, SourceType
from app.services.intelligence import (
    CareerProfileConfig,
    CareerProfileFilteringEngine,
    JobRecommendation,
    JobRelevanceScore,
    RecommendationEngine,
    build_relevance_prompt,
)


class SequencedScoringProvider(AIProvider):
    def __init__(
        self,
        *,
        outcomes: Sequence[JobRelevanceScore | Exception],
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
        response_model: type[JobRelevanceScore],
    ) -> JobRelevanceScore:
        self.calls.append(request)
        if not self._outcomes:
            raise AIInferenceError("No queued outcome")

        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _source() -> RawJobSource:
    return RawJobSource(
        name="source",
        type=SourceType.PUBLIC_API,
        collected_at=datetime.now(timezone.utc),
    )


def _job(*, title: str, description: str, suffix: str) -> RawJobCapture:
    return RawJobCapture(
        source=_source(),
        title=title,
        company_name="Example Labs",
        job_url=f"https://jobs.example.com/{suffix}",
        description=description,
    )


def _engine() -> CareerProfileFilteringEngine:
    return CareerProfileFilteringEngine(
        profiles=[
            CareerProfileConfig(
                name="Software Engineering",
                matching_keywords=("python", "backend", "fastapi"),
            )
        ]
    )


@pytest.mark.anyio
async def test_recommendation_maps_reasoning_and_discards_thinking() -> None:
    primary = SequencedScoringProvider(
        outcomes=[
            JobRelevanceScore(
                thinking="<thinking>Internal matching trace</thinking>",
                score=0.84,
                reasoning="Strong alignment with Python backend work.",
            )
        ]
    )
    fallback = SequencedScoringProvider(outcomes=[])

    service = RecommendationEngine(
        filtering_engine=_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    recommendations = await service.generate_recommendations(
        [
            _job(
                title="Python Backend Developer",
                description="FastAPI development",
                suffix="backend",
            )
        ]
    )

    assert recommendations == [
        JobRecommendation(
            job=recommendations[0].job,
            score=0.84,
            position=1,
            ai_explanation="Strong alignment with Python backend work.",
        )
    ]
    assert not hasattr(recommendations[0], "thinking")


def test_build_relevance_prompt_includes_thinking_and_xml_sections() -> None:
    job = _job(
        title="Python Backend Developer",
        description="FastAPI development",
        suffix="backend",
    )
    from app.services.intelligence.recommendation import ActiveCareerProfileContext

    prompt = build_relevance_prompt(
        active_profile=ActiveCareerProfileContext(
            name="Software Engineering",
            description="",
            matching_keywords=("python", "backend", "fastapi"),
        ),
        job=job,
    )

    assert "<career_profile>" in prompt
    assert "</career_profile>" in prompt
    assert "<job_opportunity>" in prompt
    assert "</job_opportunity>" in prompt
    assert "<thinking>" in prompt
    assert "</thinking>" in prompt


@pytest.mark.anyio
async def test_rate_limit_failover_preserves_ai_explanation_mapping() -> None:
    primary = SequencedScoringProvider(
        outcomes=[AIRateLimitError("rate limited")],
    )
    fallback = SequencedScoringProvider(
        outcomes=[
            JobRelevanceScore(
                thinking="<thinking>Fallback analysis</thinking>",
                score=0.63,
                reasoning="Fallback provider found relevant backend signals.",
            )
        ]
    )

    service = RecommendationEngine(
        filtering_engine=_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    recommendations = await service.generate_recommendations(
        [
            _job(
                title="Python Backend Developer",
                description="FastAPI development",
                suffix="backend",
            )
        ]
    )

    assert recommendations[0].ai_explanation == (
        "Fallback provider found relevant backend signals."
    )
    assert len(primary.calls) == 1
    assert len(fallback.calls) == 1


@pytest.mark.anyio
async def test_unconfigured_providers_raise_configuration_error() -> None:
    primary = SequencedScoringProvider(outcomes=[], configured=False)
    fallback = SequencedScoringProvider(outcomes=[], configured=False)
    service = RecommendationEngine(
        filtering_engine=_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    with pytest.raises(AIConfigurationError):
        await service.generate_recommendations([])
