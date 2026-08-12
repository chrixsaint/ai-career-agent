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
from app.services.assistance import ApplicationAdviceResponse, ApplicationAdviceService


class SequencedStructuredProvider(AIProvider):
    def __init__(
        self,
        *,
        outcomes: list[dict[str, object] | Exception],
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
        response_model: type[object],
    ) -> object:
        self.calls.append(request)
        if not self._outcomes:
            raise AIInferenceError("No queued outcome")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return response_model.model_validate(outcome)


def _grounded_payload(career_history_line: str) -> dict[str, object]:
    return {
        "thinking": "Internal reasoning only.",
        "advice": {
            "interview_preparation": [
                "* Prepare one concise STAR example tied to backend delivery."
            ],
            "job_specific_talking_points": [career_history_line],
            "gaps_and_risks": ["<gap>No production Kubernetes ownership stated.</gap>"],
            "candidate_questions_to_answer": [
                "- What reliability outcomes did your API changes improve?"
            ],
            "company_questions_to_ask": [
                "• How does the team measure backend service health?"
            ],
        },
    }


@pytest.mark.anyio
async def test_prompt_demarcation() -> None:
    job_title = "Senior Backend Engineer"
    company_name = "Acme Robotics"
    job_description = "Build and operate reliable backend APIs at scale."
    career_history = "Built FastAPI services for internal data products."

    provider = MockAIProvider(structured_responses=[_grounded_payload(career_history)])
    service = ApplicationAdviceService(primary_provider=provider)

    await service.generate_application_advice(
        job_title=job_title,
        job_description=job_description,
        company_name=company_name,
        career_history=career_history,
        relevance_score=None,
    )

    request = provider.calls[0]
    assert "<target_role>" in request.prompt
    assert "</target_role>" in request.prompt
    assert "<job_specification>" in request.prompt
    assert "</job_specification>" in request.prompt
    assert "<candidate_career_history>" in request.prompt
    assert "</candidate_career_history>" in request.prompt
    assert company_name in request.prompt
    assert job_title in request.prompt
    assert job_description in request.prompt
    assert career_history in request.prompt
    assert "Relevance score: Not evaluated" in request.prompt


@pytest.mark.anyio
async def test_generation_success_and_private_thinking_not_exposed() -> None:
    career_history = "Built FastAPI services for internal data products."
    provider = MockAIProvider(structured_responses=[_grounded_payload(career_history)])
    service = ApplicationAdviceService(primary_provider=provider)

    result = await service.generate_application_advice(
        job_title="Backend Engineer",
        job_description="Build and operate backend APIs.",
        company_name="Acme Robotics",
        career_history=career_history,
        relevance_score=0.88,
    )

    assert isinstance(result, ApplicationAdviceResponse)
    assert result.job_specific_talking_points == [career_history]
    assert result.interview_preparation == [
        "Prepare one concise STAR example tied to backend delivery."
    ]
    assert result.gaps_and_risks == ["No production Kubernetes ownership stated."]
    assert result.candidate_questions_to_answer == [
        "What reliability outcomes did your API changes improve?"
    ]
    assert result.company_questions_to_ask == [
        "How does the team measure backend service health?"
    ]
    assert not hasattr(result, "thinking")


@pytest.mark.anyio
async def test_rate_limit_failover() -> None:
    career_history = "Built FastAPI services for internal data products."
    primary = SequencedStructuredProvider(outcomes=[AIRateLimitError("rate limited")])
    fallback = SequencedStructuredProvider(outcomes=[_grounded_payload(career_history)])
    service = ApplicationAdviceService(
        primary_provider=primary,
        fallback_provider=fallback,
    )

    result = await service.generate_application_advice(
        job_title="Backend Engineer",
        job_description="Build and operate backend APIs.",
        company_name="Acme Robotics",
        career_history=career_history,
    )

    assert len(primary.calls) == 1
    assert len(fallback.calls) == 1
    assert result.job_specific_talking_points == [career_history]


@pytest.mark.anyio
async def test_original_text_lock_raises_validation_error_for_ungrounded_content() -> (
    None
):
    career_history = "Built FastAPI services for internal data products."
    provider = MockAIProvider(
        structured_responses=[
            {
                "thinking": "Internal reasoning only.",
                "advice": {
                    "interview_preparation": ["Prepare one concise STAR example."],
                    "job_specific_talking_points": [
                        "Led global platform migrations across five regions."
                    ],
                    "gaps_and_risks": ["No public cloud leadership listed."],
                    "candidate_questions_to_answer": [
                        "How did you measure migration outcomes?"
                    ],
                    "company_questions_to_ask": [
                        "How is platform reliability measured?"
                    ],
                },
            }
        ]
    )
    service = ApplicationAdviceService(primary_provider=provider)

    with pytest.raises(AIValidationError):
        await service.generate_application_advice(
            job_title="Backend Engineer",
            job_description="Build and operate backend APIs.",
            company_name="Acme Robotics",
            career_history=career_history,
        )


@pytest.mark.anyio
async def test_unconfigured_primary_raises_error() -> None:
    primary = MockAIProvider(configured=False)
    service = ApplicationAdviceService(primary_provider=primary)

    with pytest.raises(AIConfigurationError):
        await service.generate_application_advice(
            job_title="Backend Engineer",
            job_description="Build and operate backend APIs.",
            company_name="Acme Robotics",
            career_history="Built FastAPI services for internal data products.",
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("job_title", "job_description", "company_name", "career_history"),
    [
        (
            "",
            "Build and operate backend APIs.",
            "Acme Robotics",
            "Built FastAPI services for internal data products.",
        ),
        (
            "Backend Engineer",
            "",
            "Acme Robotics",
            "Built FastAPI services for internal data products.",
        ),
        (
            "Backend Engineer",
            "Build and operate backend APIs.",
            "",
            "Built FastAPI services for internal data products.",
        ),
        ("Backend Engineer", "Build and operate backend APIs.", "Acme Robotics", ""),
    ],
)
async def test_empty_input_validation(
    *,
    job_title: str,
    job_description: str,
    company_name: str,
    career_history: str,
) -> None:
    provider = MockAIProvider(structured_responses=[])
    service = ApplicationAdviceService(primary_provider=provider)

    with pytest.raises(AIValidationError):
        await service.generate_application_advice(
            job_title=job_title,
            job_description=job_description,
            company_name=company_name,
            career_history=career_history,
        )
