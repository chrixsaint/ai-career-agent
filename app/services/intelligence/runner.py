"""Daily recommendation pipeline runner with raw SQL persistence."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.services.ai.base import AIProvider
from app.services.ai.exceptions import (
    AIInferenceError,
    AIValidationError,
)
from app.services.ai.gemini import GeminiProvider
from app.services.ai.groq import GroqProvider
from app.services.intelligence.filtering import CareerProfileFilteringEngine
from app.services.intelligence.recommendation import (
    JobRecommendation,
    RecommendationEngine,
)

JOBS_QUERY = text(
    """
    SELECT
        j.id,
        j.title,
        j.description,
        j.location,
        j.salary,
        j.job_url,
        c.name AS company_name
    FROM job AS j
    JOIN company AS c ON c.id = j.company_id
    WHERE j.status = 'discovered'
    ORDER BY j.created_at ASC, j.id ASC
    """
)

CAREER_PROFILES_QUERY = text(
    """
    SELECT
        id,
        name,
        description,
        matching_keywords
    FROM career_profile
    ORDER BY name ASC
    """
)

JOB_RECOMMENDATION_INSERT = text(
    """
    INSERT INTO job_recommendation (
        id,
        created_at,
        updated_at,
        job_id,
        score,
        position,
        ai_explanation,
        date_generated
    )
    VALUES (
        :id,
        :created_at,
        :updated_at,
        :job_id,
        :score,
        :position,
        :ai_explanation,
        :date_generated
    )
    ON CONFLICT (job_id, date_generated) DO NOTHING
    """
)

CAREER_PROFILE_JOB_LINK_INSERT = text(
    """
    INSERT INTO career_profile_job_link (
        job_id,
        profile_id
    )
    VALUES (
        :job_id,
        :profile_id
    )
    ON CONFLICT (profile_id, job_id) DO NOTHING
    """
)


async def run_daily_recommendation_pipeline(
    session: AsyncSession,
    *,
    filtering_engine: CareerProfileFilteringEngine | None = None,
    recommendation_engine: RecommendationEngine | None = None,
    primary_provider: AIProvider | None = None,
    fallback_provider: AIProvider | None = None,
    generated_at: datetime | None = None,
    logger: logging.Logger | None = None,
) -> list[JobRecommendation]:
    """Run the daily recommendation pipeline with per-job resilience and"""
    "idempotent writes."
    logger = logger or logging.getLogger(__name__)
    run_started_at = generated_at or datetime.now(timezone.utc)
    date_generated = run_started_at.replace(hour=0, minute=0, second=0, microsecond=0)

    if filtering_engine is None:
        filtering_engine = await _load_filtering_engine(session)

    if recommendation_engine is None:
        recommendation_engine = _build_recommendation_engine(
            filtering_engine=filtering_engine,
            primary_provider=primary_provider,
            fallback_provider=fallback_provider,
        )

    discovered_jobs = await _load_discovered_jobs(session)
    scored_jobs: list[
        tuple[SimpleNamespace, JobRecommendation, tuple[object, ...]]
    ] = []

    for job in discovered_jobs:
        matched_profiles = tuple(filtering_engine.match(job))
        if not matched_profiles:
            continue

        try:
            recommendations = await recommendation_engine.generate_recommendations(
                [job]
            )
        except (AIValidationError, AIInferenceError) as exc:
            logger.warning(
                "Skipping job %s after scoring failure: %s",
                getattr(job, "id", "unknown"),
                exc,
            )
            continue

        if not recommendations:
            continue

        scored_jobs.append((job, recommendations[0], matched_profiles))

    scored_jobs.sort(key=lambda item: item[1].score, reverse=True)

    persisted_recommendations: list[JobRecommendation] = []
    for position, (job, recommendation, matched_profiles) in enumerate(
        scored_jobs,
        start=1,
    ):
        ranked_recommendation = JobRecommendation(
            job=job,
            score=recommendation.score,
            position=position,
            ai_explanation=recommendation.ai_explanation,
        )

        await session.execute(
            JOB_RECOMMENDATION_INSERT,
            {
                "id": uuid4(),
                "created_at": run_started_at,
                "updated_at": run_started_at,
                "job_id": job.id,
                "score": ranked_recommendation.score,
                "position": ranked_recommendation.position,
                "ai_explanation": ranked_recommendation.ai_explanation,
                "date_generated": date_generated,
            },
        )

        for profile in matched_profiles:
            profile_id = getattr(profile, "profile_id", None)
            if profile_id is None:
                continue
            await session.execute(
                CAREER_PROFILE_JOB_LINK_INSERT,
                {
                    "job_id": job.id,
                    "profile_id": profile_id,
                },
            )

        persisted_recommendations.append(ranked_recommendation)

    await session.commit()
    return persisted_recommendations


async def _load_discovered_jobs(session: AsyncSession) -> list[SimpleNamespace]:
    result = await session.execute(JOBS_QUERY)
    rows = result.mappings().all()
    jobs: list[SimpleNamespace] = []
    for row in rows:
        jobs.append(
            SimpleNamespace(
                id=row["id"],
                title=row["title"],
                description=row["description"],
                location=row["location"],
                salary=row["salary"],
                job_url=row["job_url"],
                company=SimpleNamespace(name=row["company_name"]),
            )
        )
    return jobs


async def _load_filtering_engine(session: AsyncSession) -> CareerProfileFilteringEngine:
    result = await session.execute(CAREER_PROFILES_QUERY)
    rows = result.mappings().all()
    profiles = [
        SimpleNamespace(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            matching_keywords=tuple(row["matching_keywords"] or ()),
        )
        for row in rows
    ]
    return CareerProfileFilteringEngine.from_profile_records(profiles)


def _build_recommendation_engine(
    *,
    filtering_engine: CareerProfileFilteringEngine,
    primary_provider: AIProvider | None,
    fallback_provider: AIProvider | None,
) -> RecommendationEngine:
    settings = get_settings()
    primary = primary_provider or GeminiProvider(api_key=settings.gemini_api_key or "")
    fallback = fallback_provider or GroqProvider(api_key=settings.groq_api_key or "")

    return RecommendationEngine(
        filtering_engine=filtering_engine,
        primary_provider=primary,
        fallback_provider=fallback,
    )
