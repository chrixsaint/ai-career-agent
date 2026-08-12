"""Recommendation engine orchestrating filtering, scoring, and ranking."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, Field

from app.models.job import Job
from app.services.ai.base import AIProvider, AIRequest
from app.services.ai.exceptions import (
    AIConfigurationError,
    AIError,
    AIRateLimitError,
)
from app.services.collection.models import RawJobCapture
from app.services.intelligence.filtering import (
    CareerProfileFilteringEngine,
    CareerProfileMatch,
)

RELEVANCE_SYSTEM_INSTRUCTION = (
    "You are an expert, conservative Technical Recruiter. "
    "Your task is to evaluate a job opportunity against a target career profile "
    "and return a structured JSON response containing a numerical relevance score "
    "and a concise explanation."
)


class JobRelevanceScore(BaseModel):
    """Structured AI score for a profile-matched job opportunity."""

    thinking: str = Field(
        ...,
        description=(
            "Internal step-by-step alignment analysis comparing profile keywords "
            "to job requirements. STRICTLY PRIVATE; never exposed to end-users."
        ),
    )

    score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Numerical relevance score between 0.0 (completely irrelevant) "
            "and 1.0 (perfect match)."
        ),
    )
    reasoning: str = Field(
        ...,
        description=(
            "A concise, human-readable justification of the score, "
            "highlighting specific keyword and experience matches."
        ),
    )


@dataclass(frozen=True)
class JobRecommendation:
    """Ranked recommendation produced for one filtered job."""

    job: RawJobCapture | Job
    score: float
    position: int
    ai_explanation: str


@dataclass(frozen=True)
class ActiveCareerProfileContext:
    """Active career-profile context used to build AI scoring prompts."""

    name: str
    description: str
    matching_keywords: tuple[str, ...]


class RecommendationEngine:
    """Batch recommendation orchestrator with deterministic failover behavior."""

    def __init__(
        self,
        *,
        filtering_engine: CareerProfileFilteringEngine,
        primary_provider: AIProvider,
        fallback_provider: AIProvider,
    ) -> None:
        self._filtering_engine = filtering_engine
        self._primary_provider = primary_provider
        self._fallback_provider = fallback_provider

    async def generate_recommendations(
        self,
        jobs: Sequence[RawJobCapture | Job],
    ) -> list[JobRecommendation]:
        """Score filtered jobs, fail over on rate limits, then return ranked output."""
        active_provider = self._select_starting_provider()

        scored: list[
            tuple[
                RawJobCapture | Job,
                tuple[CareerProfileMatch, ...],
                JobRelevanceScore,
            ]
        ] = []
        for job in jobs:
            matches = tuple(self._filtering_engine.match(job))
            if not matches:
                continue

            active_profile = _active_profile_context(matches)

            request = AIRequest(
                prompt=build_relevance_prompt(
                    active_profile=active_profile,
                    job=job,
                ),
                system_instruction=RELEVANCE_SYSTEM_INSTRUCTION,
                temperature=0.0,
                max_tokens=1000,
                metadata={
                    "matched_profiles": [match.profile_name for match in matches],
                    "active_profile": active_profile.name,
                },
            )

            try:
                score = await active_provider.generate_structured_output(
                    request,
                    JobRelevanceScore,
                )
            except AIRateLimitError:
                if active_provider is self._primary_provider:
                    if not self._fallback_provider.is_configured():
                        raise
                    active_provider = self._fallback_provider
                    score = await active_provider.generate_structured_output(
                        request,
                        JobRelevanceScore,
                    )
                else:
                    raise
            except AIError:
                raise

            scored.append((job, matches, score))

        ranked = sorted(scored, key=lambda item: item[2].score, reverse=True)
        return [
            JobRecommendation(
                job=job,
                score=score.score,
                position=index,
                ai_explanation=score.reasoning,
            )
            for index, (job, matches, score) in enumerate(ranked, start=1)
        ]

    def _select_starting_provider(self) -> AIProvider:
        if self._primary_provider.is_configured():
            return self._primary_provider
        if self._fallback_provider.is_configured():
            return self._fallback_provider
        raise AIConfigurationError("No configured AI providers are available")


def _active_profile_context(
    matches: tuple[CareerProfileMatch, ...],
) -> ActiveCareerProfileContext:
    active = matches[0]
    return ActiveCareerProfileContext(
        name=active.profile_name,
        description="",
        matching_keywords=active.matched_keywords,
    )


def build_relevance_prompt(
    *,
    active_profile: ActiveCareerProfileContext,
    job: RawJobCapture | Job,
) -> str:
    """Build deterministic XML-scoped relevance prompt for one active profile."""
    profile_keywords = ", ".join(active_profile.matching_keywords)
    return (
        "Evaluate the following job opportunity against the specified "
        "career profile.\n\n"
        "<career_profile>\n"
        f"Name: {active_profile.name}\n"
        f"Description: {active_profile.description}\n"
        f"Keywords: {profile_keywords}\n"
        "</career_profile>\n\n"
        "<job_opportunity>\n"
        f"Title: {job.title or ''}\n"
        f"Company: {_job_company_name(job)}\n"
        f"Description: {job.description or ''}\n"
        "</job_opportunity>\n\n"
        "Analyze the alignment between the job title, requirements, and the "
        "career profile criteria. Assign a score from 0.0 to 1.0. "
        "If the job does not match the profile, assign a low score. "
        "Return the output in the requested JSON structure.\n\n"
        "Instructions for your analysis:\n"
        '- You must perform your analysis inside the "thinking" JSON field '
        "using <thinking> and </thinking> tags to structure your alignment "
        "reasoning.\n"
        "- Evaluate specific matches and mismatches between profile criteria and "
        "job requirements.\n"
        '- Summarize your final conclusion inside the "reasoning" JSON field '
        "as a clear, professional, user-facing explanation. Do not include XML "
        'tags inside the "reasoning" field.'
    )


def _job_company_name(job: RawJobCapture | Job) -> str:
    if isinstance(job, RawJobCapture):
        return job.company_name
    if job.company is not None and job.company.name is not None:
        return job.company.name
    return ""
