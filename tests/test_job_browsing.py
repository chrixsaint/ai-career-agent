from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CareerProfile,
    CareerProfileJobLink,
    Company,
    EmploymentType,
    Job,
    JobSource,
    JobStatus,
)
from app.models.job_source import SourceType

pytestmark = pytest.mark.anyio


async def _seed_jobs(session: AsyncSession, *, count: int = 5) -> None:
    company = Company(name="Example Labs", website="https://example.com")
    source = JobSource(
        name="greenhouse",
        type=SourceType.career_page,
        base_url="https://boards.greenhouse.io/example",
    )
    session.add(company)
    session.add(source)
    await session.flush()

    base_time = datetime.now()
    for index in range(count):
        session.add(
            Job(
                fingerprint=f"job-browse-{index}",
                title=f"Platform Engineer {index}",
                description="Build software platforms.",
                location="Remote",
                remote_status=True,
                salary="$120k",
                date_posted=base_time - timedelta(days=index),
                job_url=f"https://jobs.example.com/{index}",
                status=JobStatus.discovered,
                company_id=company.id,
                source_id=source.id,
            )
        )
    await session.flush()


async def test_browse_endpoint_success(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await _seed_jobs(session, count=3)

    response = await client.get("/api/v1/jobs?page=1&page_size=20")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    assert payload["page"] == 1
    assert payload["page_size"] == 20
    assert payload["total_pages"] == 1
    assert len(payload["items"]) == 3
    assert payload["items"][0]["title"] == "Platform Engineer 0"
    assert payload["items"][0]["company"]["name"] == "Example Labs"
    assert payload["items"][0]["source"]["name"] == "greenhouse"


async def test_browse_filters_by_query_location_employment_and_profile(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    company = Company(name="Filter Labs", website="https://filter.example.com")
    source = JobSource(
        name="lever",
        type=SourceType.career_page,
        base_url="https://jobs.filter.example.com",
    )
    session.add_all([company, source])
    await session.flush()

    profile = CareerProfile(
        name="backend-engineering",
        description="Backend roles",
        matching_keywords=["python", "fastapi", "api"],
    )
    session.add(profile)
    await session.flush()

    jobs = [
        Job(
            fingerprint="filter-python-1",
            title="Senior Python Engineer",
            description="Build Python APIs for real-time data processing.",
            location="New York, NY",
            remote_status=False,
            salary="$150k",
            date_posted=datetime.now() - timedelta(days=2),
            job_url="https://jobs.example.com/python-1",
            status=JobStatus.discovered,
            employment_type=EmploymentType.full_time,
            company_id=company.id,
            source_id=source.id,
        ),
        Job(
            fingerprint="filter-python-2",
            title="Platform Engineer",
            description="Design resilient infrastructure and distributed systems.",
            location="Austin, TX",
            remote_status=True,
            salary="$140k",
            date_posted=datetime.now() - timedelta(days=1),
            job_url="https://jobs.example.com/python-2",
            status=JobStatus.discovered,
            employment_type=EmploymentType.contract,
            company_id=company.id,
            source_id=source.id,
        ),
        Job(
            fingerprint="filter-python-3",
            title="Backend Engineer",
            description="Ship APIs for financial workflows in Python.",
            location="New York, NY",
            remote_status=False,
            salary="$160k",
            date_posted=datetime.now() - timedelta(days=3),
            job_url="https://jobs.example.com/python-3",
            status=JobStatus.discovered,
            employment_type=EmploymentType.full_time,
            company_id=company.id,
            source_id=source.id,
        ),
    ]
    session.add_all(jobs)
    await session.flush()

    session.add_all(
        [
            CareerProfileJobLink(profile_id=profile.id, job_id=jobs[0].id),
            CareerProfileJobLink(profile_id=profile.id, job_id=jobs[2].id),
        ]
    )
    await session.commit()

    response = await client.get(
        "/api/v1/jobs",
        params={
            "q": "real-time data processing",
            "location": "new york",
            "employment_type": EmploymentType.full_time.value,
            "profile_id": str(profile.id),
            "page": 1,
            "page_size": 20,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["title"] == "Senior Python Engineer"
    assert payload["items"][0]["location"] == "New York, NY"


@pytest.mark.parametrize("query", [{"q": ""}, {"q": "x" * 101}])
async def test_browse_invalid_q_lengths_rejected(
    client: AsyncClient,
    query: dict[str, str],
) -> None:
    response = await client.get("/api/v1/jobs", params=query)
    assert response.status_code == 422


async def test_browse_pagination_limit_offset(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await _seed_jobs(session, count=5)

    response = await client.get("/api/v1/jobs?page=2&page_size=2")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 5
    assert payload["page"] == 2
    assert payload["page_size"] == 2
    assert payload["total_pages"] == 3
    assert [item["title"] for item in payload["items"]] == [
        "Platform Engineer 2",
        "Platform Engineer 3",
    ]


@pytest.mark.parametrize("query", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
async def test_browse_invalid_parameters_rejected(
    client: AsyncClient,
    query: dict[str, int],
) -> None:
    response = await client.get("/api/v1/jobs", params=query)
    assert response.status_code == 422


async def test_browse_empty_database_returns_safe_zero(client: AsyncClient) -> None:
    response = await client.get("/api/v1/jobs")

    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == []
    assert payload["total"] == 0
    assert payload["page"] == 1
    assert payload["page_size"] == 20
    assert payload["total_pages"] == 0


async def test_browse_metadata_calculations(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await _seed_jobs(session, count=25)

    response = await client.get("/api/v1/jobs?page=2&page_size=10")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 25
    assert payload["page"] == 2
    assert payload["page_size"] == 10
    assert payload["total_pages"] == 3
    assert len(payload["items"]) == 10


async def test_browse_uses_isolated_test_database(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    assert "ai_career_agent_test" in os.environ.get("DATABASE_URL", "")
    await _seed_jobs(session, count=2)

    response = await client.get("/api/v1/jobs")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert payload["items"][0]["source"]["type"] == "career_page"
