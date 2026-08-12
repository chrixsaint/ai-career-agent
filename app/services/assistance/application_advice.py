"""Provider-agnostic application advice generation service."""

from __future__ import annotations

import logging
import re

from pydantic import BaseModel, Field

from app.services.ai.base import AIProvider, AIRequest
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIRateLimitError,
    AIValidationError,
)

logger = logging.getLogger(__name__)

APPLICATION_ADVICE_SYSTEM_INSTRUCTION = (
    "You are an expert interview coach, technical recruiter, and career "
    "advisor. Return structured JSON only. Keep recommendations grounded in "
    "the provided job context and candidate career history. Never fabricate "
    "achievements, titles, skills, certifications, projects, metrics, "
    "company products, or company commercial facts. Unsupported requirements "
    "must be identified as gaps or risks."
)

_XML_TAG_PATTERN = re.compile(r"</?[^>]+>")
_BULLET_PREFIX_PATTERN = re.compile(r"^\s*[-*•]+\s*")


class ApplicationAdviceResponse(BaseModel):
    """User-facing application preparation advice sections."""

    interview_preparation: list[str] = Field(default_factory=list)
    job_specific_talking_points: list[str] = Field(default_factory=list)
    gaps_and_risks: list[str] = Field(default_factory=list)
    candidate_questions_to_answer: list[str] = Field(default_factory=list)
    company_questions_to_ask: list[str] = Field(default_factory=list)


class PrivateApplicationAdviceSchema(BaseModel):
    """Structured model including internal reasoning and public advice."""

    thinking: str = Field(...)
    advice: ApplicationAdviceResponse = Field(...)


class ApplicationAdviceService:
    """Provider-agnostic application advice service using AI abstraction."""

    def __init__(
        self,
        *,
        primary_provider: AIProvider,
        fallback_provider: AIProvider | None = None,
    ) -> None:
        self._primary_provider = primary_provider
        self._fallback_provider = fallback_provider

    async def generate_application_advice(
        self,
        *,
        job_title: str,
        job_description: str,
        company_name: str,
        career_history: str,
        relevance_score: float | None = None,
    ) -> ApplicationAdviceResponse:
        """Generate grounded, structured application advice."""
        self._validate_non_empty_input(
            job_title=job_title,
            job_description=job_description,
            company_name=company_name,
            career_history=career_history,
        )

        if not self._primary_provider.is_configured():
            raise AIConfigurationError("Primary AI provider is not configured")

        request = AIRequest(
            prompt=build_application_advice_prompt(
                job_title=job_title,
                job_description=job_description,
                company_name=company_name,
                career_history=career_history,
                relevance_score=relevance_score,
            ),
            system_instruction=APPLICATION_ADVICE_SYSTEM_INSTRUCTION,
            temperature=0.0,
            max_tokens=2000,
        )

        private_response = await self._generate_with_failover(request)

        sanitized_advice = _sanitize_application_advice(private_response.advice)
        self._enforce_original_text_lock(
            career_history=career_history,
            talking_points=sanitized_advice.job_specific_talking_points,
        )
        return sanitized_advice

    async def _generate_with_failover(
        self,
        request: AIRequest,
    ) -> PrivateApplicationAdviceSchema:
        try:
            return await self._primary_provider.generate_structured_output(
                request,
                PrivateApplicationAdviceSchema,
            )
        except AIRateLimitError:
            if (
                self._fallback_provider is None
                or not self._fallback_provider.is_configured()
            ):
                raise
            logger.warning(
                "Primary AI provider rate-limited; using configured fallback provider"
            )
            return await self._fallback_provider.generate_structured_output(
                request,
                PrivateApplicationAdviceSchema,
            )

    @staticmethod
    def _validate_non_empty_input(
        *,
        job_title: str,
        job_description: str,
        company_name: str,
        career_history: str,
    ) -> None:
        if not job_title.strip():
            raise AIValidationError("job_title must be non-empty")
        if not job_description.strip():
            raise AIValidationError("job_description must be non-empty")
        if not company_name.strip():
            raise AIValidationError("company_name must be non-empty")
        if not career_history.strip():
            raise AIValidationError("career_history must be non-empty")

    @staticmethod
    def _enforce_original_text_lock(
        *,
        career_history: str,
        talking_points: list[str],
    ) -> None:
        for item in talking_points:
            if item and item not in career_history:
                raise AIValidationError(
                    "Application advice is ungrounded: "
                    "talking point not found in provided career history"
                )


def build_application_advice_prompt(
    *,
    job_title: str,
    job_description: str,
    company_name: str,
    career_history: str,
    relevance_score: float | None,
) -> str:
    """Build deterministic XML-scoped prompt for application advice."""
    relevance_text = (
        f"{relevance_score:.2f}" if relevance_score is not None else "Not evaluated"
    )
    return (
        "Analyze the role and candidate context. Produce practical preparation "
        "advice for the application and interview process.\n\n"
        "<target_role>\n"
        f"Company: {company_name}\n"
        f"Title: {job_title}\n"
        f"Relevance score: {relevance_text}\n"
        "</target_role>\n\n"
        "<job_specification>\n"
        f"{job_description}\n"
        "</job_specification>\n\n"
        "<candidate_career_history>\n"
        f"{career_history}\n"
        "</candidate_career_history>\n\n"
        "Return JSON with: thinking (internal analysis only) and advice. "
        "Advice must include these list fields: interview_preparation, "
        "job_specific_talking_points, gaps_and_risks, "
        "candidate_questions_to_answer, company_questions_to_ask."
    )


def _sanitize_item(value: str) -> str:
    no_xml = _XML_TAG_PATTERN.sub("", value)
    no_bullet = _BULLET_PREFIX_PATTERN.sub("", no_xml)
    return no_bullet.strip()


def _sanitize_application_advice(
    advice: ApplicationAdviceResponse,
) -> ApplicationAdviceResponse:
    return ApplicationAdviceResponse(
        interview_preparation=[
            _sanitize_item(item) for item in advice.interview_preparation
        ],
        job_specific_talking_points=[
            _sanitize_item(item) for item in advice.job_specific_talking_points
        ],
        gaps_and_risks=[_sanitize_item(item) for item in advice.gaps_and_risks],
        candidate_questions_to_answer=[
            _sanitize_item(item) for item in advice.candidate_questions_to_answer
        ],
        company_questions_to_ask=[
            _sanitize_item(item) for item in advice.company_questions_to_ask
        ],
    )
