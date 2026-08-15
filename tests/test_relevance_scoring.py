from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.services.ai.base import AIProvider, AIRequest, AIResponse
from app.services.ai.exceptions import AIValidationError
from app.services.collection.models import RawJobCapture, RawJobSource, SourceType
from app.services.intelligence import (
    CareerProfileConfig,
    CareerProfileFilteringEngine,
    JobRelevanceScore,
    RecommendationEngine,
)


class CapturingProvider(AIProvider):
    def __init__(self) -> None:
        self._generate_structured_output_mock = AsyncMock(
            return_value=JobRelevanceScore(
                thinking="<thinking>Captured scoring trace</thinking>",
                score=0.7,
                reasoning="Good fit",
            ),
        )

    def is_configured(self) -> bool:
        return True

    async def generate_text(self, request: AIRequest) -> AIResponse:  # pragma: no cover
        raise NotImplementedError

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[JobRelevanceScore],
    ) -> JobRelevanceScore:
        return await self._generate_structured_output_mock(request, response_model)


class InvalidJsonProvider(AIProvider):
    def __init__(self) -> None:
        self.calls: list[tuple[AIRequest, type[JobRelevanceScore]]] = []

    def is_configured(self) -> bool:
        return True

    async def generate_text(self, request: AIRequest) -> AIResponse:  # pragma: no cover
        raise NotImplementedError

    async def generate_structured_output(
        self,
        request: AIRequest,
        response_model: type[JobRelevanceScore],
    ) -> JobRelevanceScore:
        self.calls.append((request, response_model))
        try:
            return response_model.model_validate_json("{invalid-json")
        except ValidationError as exc:
            raise AIValidationError("Invalid JSON payload") from exc


def _source() -> RawJobSource:
    return RawJobSource(
        name="source",
        type=SourceType.PUBLIC_API,
        collected_at=datetime.now(timezone.utc),
    )


def _job() -> RawJobCapture:
    return RawJobCapture(
        source=_source(),
        title="Python Backend Developer",
        company_name="Example Labs",
        job_url="https://jobs.example.com/backend",
        description="FastAPI platform services",
    )


def _filtering_engine() -> CareerProfileFilteringEngine:
    return CareerProfileFilteringEngine(
        profiles=[
            CareerProfileConfig(
                name="Software Engineering",
                matching_keywords=("python", "backend", "fastapi"),
            )
        ]
    )


@pytest.mark.anyio
async def test_prompt_construction_boundaries() -> None:
    provider = CapturingProvider()
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=provider,
        fallback_provider=provider,
    )

    await engine.generate_recommendations([_job()])

    called_request = provider._generate_structured_output_mock.await_args.args[0]
    called_model = provider._generate_structured_output_mock.await_args.args[1]

    assert called_model is JobRelevanceScore
    assert called_request.system_instruction is not None
    assert "Technical Recruiter" in called_request.system_instruction
    assert called_request.temperature == 0.0
    assert called_request.max_tokens == 1000

    prompt = called_request.prompt
    assert "<career_profile>" in prompt
    assert "</career_profile>" in prompt
    assert "<job_opportunity>" in prompt
    assert "</job_opportunity>" in prompt
    assert "Name: Software Engineering" in prompt
    assert "Keywords: python, backend, fastapi" in prompt
    assert "Title: Python Backend Developer" in prompt
    assert "Company: Example Labs" in prompt
    assert "Description: FastAPI platform services" in prompt
    assert "user_profile" not in prompt
    assert "preferred location" not in prompt.casefold()
    assert "education" not in prompt.casefold()


def test_score_boundary_validation_fails() -> None:
    with pytest.raises(ValidationError):
        JobRelevanceScore(
            thinking="<thinking>Boundary test high</thinking>",
            score=1.5,
            reasoning="Invalid high score",
        )

    with pytest.raises(ValidationError):
        JobRelevanceScore(
            thinking="<thinking>Boundary test low</thinking>",
            score=-0.1,
            reasoning="Invalid low score",
        )


@pytest.mark.anyio
async def test_invalid_json_raises_ai_validation_error() -> None:
    primary = InvalidJsonProvider()
    fallback = CapturingProvider()
    engine = RecommendationEngine(
        filtering_engine=_filtering_engine(),
        primary_provider=primary,
        fallback_provider=fallback,
    )

    with pytest.raises(AIValidationError):
        await engine.generate_recommendations([_job()])

    assert len(primary.calls) == 1
    assert primary.calls[0][1] is JobRelevanceScore
