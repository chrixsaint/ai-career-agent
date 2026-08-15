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
    JobRelevanceScore,
    RecommendationEngine,
)


class SequencedProvider(AIProvider):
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


def _job(*, title: str, description: str, url_suffix: str) -> RawJobCapture:
    return RawJobCapture(
        source=_source(),
        title=title,
        company_name="Example",
        job_url=f"https://jobs.example.com/{url_suffix}",
        description=description,
    )


def _filtering_engine() -> CareerProfileFilteringEngine:
    return CareerProfileFilteringEngine(
        profiles=[
            CareerProfileConfig(
                name="Software Engineering",
                matching_keywords=(
                    "python",
                    "backend",
                    "software engineer",
                    "qa",
                    "devops",
                ),
            ),
            CareerProfileConfig(
                name="Biomedical Engineering",
                matching_keywords=("medical device", "fda", "clinical"),
            ),
            CareerProfileConfig(
                name="Biochemistry",
                matching_keywords=("biochemistry", "assay", "pcr", "genomic"),
            ),
            CareerProfileConfig(
                name="Interdisciplinary / Hybrid Careers",
                matching_keywords=("interdisciplinary", "hybrid"),
            ),
        ]
    )


@pytest.mark.anyio
async def test_successful_orchestration_skips_out_of_scope_and_ranks_results() -> None:
    primary = SequencedProvider(
        outcomes=[
            JobRelevanceScore(
                thinking="<thinking>Primary profile alignment trace</thinking>",
                score=0.95,
                reasoning="Strong software fit",
            ),
            JobRelevanceScore(
                thinking="<thinking>Secondary profile alignment trace</thinking>",
                score=0.55,
                reasoning="Moderate chemistry fit",
            ),
        ]
    )
    fallback = SequencedProvider(outcomes=[])
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    recommendations = await engine.generate_recommendations(
        [
            _job(
                title="Python Backend Developer",
                description="FastAPI platform development",
                url_suffix="software",
            ),
            _job(
                title="Assay Scientist",
                description="PCR laboratory biochemistry assays",
                url_suffix="biochem",
            ),
            _job(
                title="Store Associate",
                description="Sales and cash register duties",
                url_suffix="retail",
            ),
        ]
    )

    assert len(recommendations) == 2
    assert recommendations[0].position == 1
    assert recommendations[1].position == 2
    assert recommendations[0].score >= recommendations[1].score
    assert recommendations[0].job.title == "Python Backend Developer"
    assert recommendations[1].job.title == "Assay Scientist"
    assert len(primary.calls) == 2


@pytest.mark.anyio
async def test_rate_limit_failover_uses_fallback_for_remainder_of_batch() -> None:
    primary = SequencedProvider(
        outcomes=[AIRateLimitError("rate limited")],
    )
    fallback = SequencedProvider(
        outcomes=[
            JobRelevanceScore(
                thinking="<thinking>Fallback first scoring trace</thinking>",
                score=0.90,
                reasoning="Recovered via fallback",
            ),
            JobRelevanceScore(
                thinking="<thinking>Fallback second scoring trace</thinking>",
                score=0.70,
                reasoning="Fallback continued",
            ),
        ]
    )
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    recommendations = await engine.generate_recommendations(
        [
            _job(
                title="Python Backend Developer",
                description="FastAPI services",
                url_suffix="first",
            ),
            _job(
                title="QA Engineer",
                description="Python test automation",
                url_suffix="second",
            ),
        ]
    )

    assert len(recommendations) == 2
    assert len(primary.calls) == 1
    assert len(fallback.calls) == 2


@pytest.mark.anyio
async def test_complete_fallback_failure_propagates_error() -> None:
    primary = SequencedProvider(outcomes=[AIRateLimitError("rate limited")])
    fallback = SequencedProvider(outcomes=[AIInferenceError("fallback failed")])
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    with pytest.raises(AIInferenceError):
        await engine.generate_recommendations(
            [
                _job(
                    title="Python Backend Developer",
                    description="FastAPI services",
                    url_suffix="first",
                )
            ]
        )


@pytest.mark.anyio
async def test_unconfigured_providers_raise_configuration_error() -> None:
    primary = SequencedProvider(outcomes=[], configured=False)
    fallback = SequencedProvider(outcomes=[], configured=False)
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    with pytest.raises(AIConfigurationError):
        await engine.generate_recommendations([])


@pytest.mark.anyio
async def test_new_run_starts_with_primary_again_after_previous_failover() -> None:
    primary = SequencedProvider(
        outcomes=[
            AIRateLimitError("rate limited"),
            JobRelevanceScore(
                thinking="<thinking>Primary restored scoring trace</thinking>",
                score=0.99,
                reasoning="Primary restored",
            ),
        ]
    )
    fallback = SequencedProvider(
        outcomes=[
            JobRelevanceScore(
                thinking="<thinking>Fallback backup scoring trace</thinking>",
                score=0.80,
                reasoning="Fallback score",
            )
        ],
    )
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    await engine.generate_recommendations(
        [
            _job(
                title="Python Backend Developer",
                description="FastAPI services",
                url_suffix="first",
            )
        ]
    )

    await engine.generate_recommendations(
        [
            _job(
                title="Python Backend Developer",
                description="FastAPI services",
                url_suffix="second",
            )
        ]
    )

    assert len(primary.calls) == 2
