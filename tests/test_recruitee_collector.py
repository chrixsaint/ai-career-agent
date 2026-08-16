from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import EmploymentType, RawJobCapture, SourceType
from app.services.collection.providers.recruitee import RecruiteeCollector

pytestmark = pytest.mark.anyio


def _offer(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "id": 2641972,
        "guid": "c2pf3",
        "title": "Data Engineering Expert",
        "description": "<p>Build modern data pipelines.</p>",
        "requirements": "<p>3+ years Python and SQL.</p>",
        "careers_url": "https://tbibankro.recruitee.com/o/data-engineering-expert",
        "published_at": "2026-06-16 07:15:57 UTC",
        "department": "Data Science and Decision Lab",
        "employment_type_code": "fulltime_permanent",
        "remote": True,
        "location": "Remote job",
        "city": "Bucuresti",
        "country": "Romania",
        "locations": [
            {
                "city": "Bucuresti",
                "state": "Bucuresti",
                "country": "Romania",
            },
            {
                "city": "Sofia",
                "state": "Sofia",
                "country": "Bulgaria",
            },
        ],
        "tags": ["Remote", "Data"],
    }
    payload.update(overrides)
    return payload


def _collector(
    *,
    client: httpx.AsyncClient,
    company_name: str = "tbi bank",
    subdomain: str = "tbibankro",
) -> RecruiteeCollector:
    return RecruiteeCollector(
        client=client,
        company_name=company_name,
        subdomain=subdomain,
        careers_url=f"https://{subdomain}.recruitee.com",
    )


async def test_recruitee_collector_fetch_returns_standardized_jobs() -> None:
    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        assert request.method == "GET"
        assert str(request.url) == "https://tbibankro.recruitee.com/api/offers/"
        return httpx.Response(status_code=200, json={"offers": [_offer()]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert request_count == 1
    assert len(result) == 1
    job = result[0]
    assert isinstance(job, RawJobCapture)
    assert job.source.name == "recruitee"
    assert job.source.type == SourceType.CAREER_PAGE
    assert job.source.provider_job_id == "2641972"
    assert job.title == "Data Engineering Expert"
    assert job.company_name == "tbi bank"
    assert (
        str(job.job_url) == "https://tbibankro.recruitee.com/o/data-engineering-expert"
    )
    assert job.location == "Bucuresti, Bucuresti, Romania | Sofia, Sofia, Bulgaria"
    assert job.remote_status is True
    assert job.employment_type == EmploymentType.FULL_TIME
    assert job.date_posted == datetime(2026, 6, 16, 7, 15, 57, tzinfo=timezone.utc)
    assert "Requirements:" in (job.description or "")
    assert "3+ years Python and SQL" in (job.description or "")
    assert "Data Science and Decision Lab" in job.tags
    assert "Remote" in job.tags

    await client.aclose()


async def test_recruitee_collector_supports_multiple_jobs() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "offers": [
                    _offer(title="Data Engineering Expert"),
                    _offer(
                        id=2620364,
                        title="Administrator Credite",
                        careers_url="https://tbibankro.recruitee.com/o/administrator-credite",
                    ),
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert len(result) == 2
    assert result[0].title == "Data Engineering Expert"
    assert result[1].title == "Administrator Credite"

    await client.aclose()


async def test_recruitee_collector_handles_missing_optional_fields() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "offers": [
                    {
                        "title": "Customer Support Specialist",
                        "slug": "customer-support-specialist",
                        "guid": "abc123",
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client, company_name="Veo", subdomain="veocareers")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].description is None
    assert result[0].location is None
    assert result[0].date_posted is None
    assert result[0].employment_type is None
    assert result[0].tags == []
    assert str(result[0].job_url) == (
        "https://veocareers.recruitee.com/o/customer-support-specialist"
    )

    await client.aclose()


async def test_recruitee_collector_returns_empty_list_for_empty_response() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"offers": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert result == []

    await client.aclose()


async def test_recruitee_collector_raises_request_error_on_http_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, json={"error": "server"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    with pytest.raises(CollectionRequestError):
        await collector.fetch_raw_data()

    await client.aclose()


async def test_recruitee_collector_raises_for_malformed_response_shape() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"offers": {"bad": "shape"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()
