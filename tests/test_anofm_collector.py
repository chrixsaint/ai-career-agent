from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.services.collection.exceptions import CollectionResponseError
from app.services.collection.models import (
    EmploymentType,
    ExperienceLevel,
    RawJobCapture,
)
from app.services.collection.providers.anofm import ANOFMCollector

pytestmark = pytest.mark.anyio


def _anofm_row(
    *,
    job_id: int = 1001,
    created_at: str,
    county_id: int = 2,
) -> dict[str, object]:
    return {
        "id": job_id,
        "occupation": "Software Developer",
        "employer_name": "Example SRL",
        "address_locality_name": "Bucuresti",
        "description": "Build and maintain backend systems",
        "created_at": created_at,
        "job_expiry_date": "2026-09-01",
        "contract_type_name": "Contract de munca",
        "work_type_name": "Norma intreaga",
        "professional_experience_name": "Senior",
        "work_regime_name": "Munca la distanta",
        "minimum_salary": 7000,
        "maximum_salary": 10000,
        "job_domain_name": "IT",
        "education_level_name": "Studii superioare",
        "job_posting_target_name": "Persoane active",
        "county_name": "Bucuresti",
        "county_id": county_id,
    }


async def test_anofm_collector_parses_and_normalizes_payload() -> None:
    now = datetime.now(timezone.utc)
    created_at = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

    payload = {
        "statusCode": 200,
        "total": 1,
        "rows": [_anofm_row(created_at=created_at)],
    }

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = ANOFMCollector(client=client)

    result = await collector.fetch()

    assert len(result) == 1
    job = result[0]
    assert isinstance(job, RawJobCapture)
    assert job.source.name == "anofm"
    assert job.source.provider_job_id == "1001"
    assert job.title == "Software Developer"
    assert job.company_name == "Example SRL"
    assert job.location == "Bucuresti"
    assert job.date_posted is not None and job.date_posted.tzinfo is not None
    assert job.deadline is not None and job.deadline.tzinfo is not None
    assert job.employment_type == EmploymentType.FULL_TIME
    assert job.experience_level == ExperienceLevel.SENIOR
    assert job.remote_status is True
    assert job.salary_text == "min=7000, max=10000"
    assert "IT" in job.tags
    assert "Bucuresti" in job.tags
    assert collector.fingerprint(job) == "anofm:1001"

    await client.aclose()


async def test_anofm_collector_paginates_and_stops_after_cutoff() -> None:
    now = datetime.now(timezone.utc)
    fresh_page_1 = (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    fresh_page_2 = (now - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
    old_page_2 = (now - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S")

    requested_pages: list[int] = []
    seen_county_ids: list[int | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.read().decode("utf-8")
        if '"current":1' in body:
            requested_pages.append(1)
            seen_county_ids.append(2 if '"county_id":2' in body else None)
            return httpx.Response(
                status_code=200,
                json={
                    "statusCode": 200,
                    "total": 250,
                    "rows": [
                        _anofm_row(job_id=1, created_at=fresh_page_1),
                    ],
                },
            )

        if '"current":2' in body:
            requested_pages.append(2)
            seen_county_ids.append(2 if '"county_id":2' in body else None)
            return httpx.Response(
                status_code=200,
                json={
                    "statusCode": 200,
                    "total": 250,
                    "rows": [
                        _anofm_row(job_id=2, created_at=fresh_page_2),
                        _anofm_row(job_id=3, created_at=old_page_2),
                    ],
                },
            )

        requested_pages.append(99)
        seen_county_ids.append(2 if '"county_id":2' in body else None)
        return httpx.Response(
            status_code=200,
            json={"statusCode": 200, "total": 250, "rows": []},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = ANOFMCollector(client=client, county_ids=[2], freshness_days=14)

    rows = await collector.fetch_raw_data()

    assert requested_pages == [1, 2]
    assert seen_county_ids == [2, 2]
    assert len(rows) == 2
    assert {str(row.get("id")) for row in rows} == {"1", "2"}

    await client.aclose()


async def test_anofm_collector_rejects_malformed_response() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={"statusCode": 200, "total": 1, "rows": "invalid"},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = ANOFMCollector(client=client)

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()


async def test_anofm_collector_skips_incomplete_and_invalid_records() -> None:
    now = datetime.now(timezone.utc)
    created_at = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

    incomplete = _anofm_row(job_id=11, created_at=created_at)
    incomplete["occupation"] = ""

    payload = {
        "statusCode": 200,
        "total": 2,
        "rows": [
            incomplete,
            _anofm_row(job_id=12, created_at="not-a-date"),
        ],
    }

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = ANOFMCollector(client=client)

    result = await collector.fetch()

    assert result == []

    await client.aclose()


async def test_anofm_collector_maps_deadline_and_provider_job_id() -> None:
    now = datetime.now(timezone.utc)
    created_at = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

    normalized = ANOFMCollector().normalize_to_schema(
        [_anofm_row(job_id=777, created_at=created_at)]
    )

    assert len(normalized) == 1
    assert normalized[0].source.provider_job_id == "777"
    assert normalized[0].deadline is not None
    assert normalized[0].deadline.tzinfo is not None
