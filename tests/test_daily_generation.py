from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from app.services.ai.exceptions import AIValidationError
from app.services.intelligence import (
    JobRecommendation,
    run_daily_recommendation_pipeline,
)


@dataclass
class _FakeMappingsResult:
    rows: list[dict]

    def mappings(self) -> _FakeMappingsResult:
        return self

    def all(self) -> list[dict]:
        return list(self.rows)


class _FakeSession:
    def __init__(
        self,
        *,
        jobs: list[dict],
        profiles: list[dict],
    ) -> None:
        self.jobs = jobs
        self.profiles = profiles
        self.executed: list[tuple[str, dict]] = []
        self.persisted_recommendations: list[dict] = []
        self.persisted_links: list[dict] = []
        self._recommendation_keys: set[tuple[UUID, datetime]] = set()
        self._link_keys: set[tuple[UUID, UUID]] = set()
        self.commit_count = 0

    async def execute(self, statement: object, params: dict | None = None) -> object:
        query = getattr(statement, "text", str(statement))
        parameters = params or {}
        self.executed.append((query, parameters))

        if "FROM job" in query:
            return _FakeMappingsResult(self.jobs)

        if "FROM career_profile" in query:
            return _FakeMappingsResult(self.profiles)

        if "INSERT INTO job_recommendation" in query:
            key = (parameters["job_id"], parameters["date_generated"])
            if key not in self._recommendation_keys:
                self._recommendation_keys.add(key)
                self.persisted_recommendations.append(parameters)
            return None

        if "INSERT INTO career_profile_job_link" in query:
            key = (parameters["job_id"], parameters["profile_id"])
            if key not in self._link_keys:
                self._link_keys.add(key)
                self.persisted_links.append(parameters)
            return None

        raise AssertionError(f"Unexpected SQL: {query}")

    async def commit(self) -> None:
        self.commit_count += 1


class _FakeRecommendationEngine:
    def __init__(self, outcomes: dict[UUID, JobRecommendation | Exception]) -> None:
        self.outcomes = outcomes
        self.calls: list[UUID] = []

    async def generate_recommendations(
        self,
        jobs: list[SimpleNamespace],
    ) -> list[JobRecommendation]:
        job = jobs[0]
        self.calls.append(job.id)
        outcome = self.outcomes[job.id]
        if isinstance(outcome, Exception):
            raise outcome
        return [outcome]


def _job_row(*, title: str, score_hint: str) -> dict:
    job_id = uuid4()
    return {
        "id": job_id,
        "title": title,
        "description": f"{title} description {score_hint}",
        "location": "Remote",
        "salary": "100k",
        "job_url": f"https://jobs.example.com/{score_hint}",
        "company_name": "Example Labs",
    }


def _profile_row(*, name: str, keywords: list[str]) -> dict:
    return {
        "id": uuid4(),
        "name": name,
        "description": f"{name} profile",
        "matching_keywords": keywords,
    }


def _recommendation(job_id: UUID, score: float, explanation: str) -> JobRecommendation:
    return JobRecommendation(
        job=SimpleNamespace(id=job_id),
        score=score,
        position=1,
        ai_explanation=explanation,
    )


@pytest.mark.anyio
async def test_daily_pipeline_persists_ranked_recommendations_with_utc_timestamps() -> (
    None
):
    software_job = _job_row(title="Python Backend Developer", score_hint="software")
    data_job = _job_row(title="Python Data Engineer", score_hint="data")
    skipped_job = _job_row(title="Store Associate", score_hint="retail")
    profile_row = _profile_row(
        name="Software Engineering",
        keywords=["python", "backend"],
    )

    session = _FakeSession(
        jobs=[software_job, data_job, skipped_job],
        profiles=[profile_row],
    )
    recommendation_engine = _FakeRecommendationEngine(
        outcomes={
            software_job["id"]: _recommendation(
                software_job["id"], 0.91, "Strong software fit"
            ),
            data_job["id"]: _recommendation(
                data_job["id"], 0.77, "Relevant data profile"
            ),
        }
    )

    generated_at = datetime(2026, 8, 12, 15, 30, tzinfo=timezone.utc)
    recommendations = await run_daily_recommendation_pipeline(
        session,
        recommendation_engine=recommendation_engine,
        generated_at=generated_at,
    )

    assert [item.score for item in recommendations] == [0.91, 0.77]
    assert [item.position for item in recommendations] == [1, 2]
    assert [item.ai_explanation for item in recommendations] == [
        "Strong software fit",
        "Relevant data profile",
    ]
    assert recommendation_engine.calls == [software_job["id"], data_job["id"]]

    assert len(session.persisted_recommendations) == 2
    assert len(session.persisted_links) == 2
    assert all(
        row["created_at"].tzinfo is timezone.utc
        for row in session.persisted_recommendations
    )
    assert all(
        row["updated_at"].tzinfo is timezone.utc
        for row in session.persisted_recommendations
    )
    assert all(
        row["date_generated"].tzinfo is timezone.utc
        for row in session.persisted_recommendations
    )
    assert all(
        row["date_generated"]
        == generated_at.replace(hour=0, minute=0, second=0, microsecond=0)
        for row in session.persisted_recommendations
    )
    assert all(
        "Store Associate" not in str(row) for row in session.persisted_recommendations
    )


@pytest.mark.anyio
async def test_daily_pipeline_skips_job_on_validation_and_inference_errors() -> None:
    first_job = _job_row(title="Python Backend Developer", score_hint="first")
    second_job = _job_row(title="Python Data Engineer", score_hint="second")
    session = _FakeSession(
        jobs=[first_job, second_job],
        profiles=[_profile_row(name="Software Engineering", keywords=["python"])],
    )
    recommendation_engine = _FakeRecommendationEngine(
        outcomes={
            first_job["id"]: AIValidationError("bad json"),
            second_job["id"]: _recommendation(
                second_job["id"],
                0.88,
                "Recovered",
            ),
        }
    )

    recommendations = await run_daily_recommendation_pipeline(
        session,
        recommendation_engine=recommendation_engine,
        generated_at=datetime(2026, 8, 12, 15, 30, tzinfo=timezone.utc),
    )

    assert [item.job.id for item in recommendations] == [second_job["id"]]
    assert recommendation_engine.calls == [first_job["id"], second_job["id"]]
    assert len(session.persisted_recommendations) == 1


@pytest.mark.anyio
async def test_daily_pipeline_is_idempotent_for_same_day_rerun() -> None:
    job = _job_row(title="Python Backend Developer", score_hint="idempotent")
    profile = _profile_row(name="Software Engineering", keywords=["python"])
    session = _FakeSession(jobs=[job], profiles=[profile])
    recommendation_engine = _FakeRecommendationEngine(
        outcomes={job["id"]: _recommendation(job["id"], 0.95, "Idempotent fit")}
    )
    generated_at = datetime(2026, 8, 12, 9, 0, tzinfo=timezone.utc)

    first = await run_daily_recommendation_pipeline(
        session,
        recommendation_engine=recommendation_engine,
        generated_at=generated_at,
    )
    second = await run_daily_recommendation_pipeline(
        session,
        recommendation_engine=recommendation_engine,
        generated_at=generated_at,
    )

    assert len(first) == 1
    assert len(second) == 1
    assert len(session.persisted_recommendations) == 1
    assert len(session.persisted_links) == 1
    assert session.commit_count == 2
