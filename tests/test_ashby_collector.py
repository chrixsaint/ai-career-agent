from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from app.core.config import Settings
from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import EmploymentType, RawJobCapture, SourceType
from app.services.collection.providers.ashby import AshbyCollector

pytestmark = pytest.mark.anyio


def _ashby_job_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": "Product Manager",
        "location": "Houston, TX",
        "department": "Product",
        "team": "Growth",
        "isListed": True,
        "isRemote": True,
        "workplaceType": "Remote",
        "descriptionHtml": "<p>Join our team</p>",
        "descriptionPlain": "Join our team",
        "publishedAt": "2021-04-30T16:21:55.393+00:00",
        "employmentType": "FullTime",
        "address": {
            "postalAddress": {
                "addressLocality": "Houston",
                "addressRegion": "Texas",
                "addressCountry": "USA",
            }
        },
        "jobUrl": "https://jobs.ashbyhq.com/example_job",
        "applyUrl": "https://jobs.ashbyhq.com/example/apply",
        "compensation": {
            "compensationTierSummary": "$81K – $87K • 0.5% – 1.75% • Offers Bonus",
            "scrapeableCompensationSalarySummary": "$81K - $87K",
        },
    }
    payload.update(overrides)
    return payload


@pytest.mark.anyio
async def test_ashby_collector_fetch_returns_raw_job_capture() -> None:
    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        assert request.method == "GET"
        assert str(request.url).startswith(
            "https://api.ashbyhq.com/posting-api/job-board/ashby"
        )
        assert request.url.params.get("includeCompensation") == "true"

        return httpx.Response(
            status_code=200,
            json={
                "apiVersion": "1",
                "jobs": [_ashby_job_payload()],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = AshbyCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_name="ashby",
        include_compensation=True,
    )

    result = await collector.fetch()

    assert request_count == 1
    assert len(result) == 1
    assert isinstance(result[0], RawJobCapture)
    assert result[0].source.name == "ashby"
    assert result[0].source.type == SourceType.PUBLIC_API
    assert result[0].title == "Product Manager"
    assert result[0].company_name == "ashby"
    assert str(result[0].job_url) == "https://jobs.ashbyhq.com/example_job"
    assert result[0].location == "Houston, TX"
    assert result[0].description == "Join our team"
    assert result[0].date_posted == datetime(
        2021,
        4,
        30,
        16,
        21,
        55,
        393000,
        tzinfo=timezone.utc,
    )
    assert result[0].employment_type == EmploymentType.FULL_TIME
    assert result[0].remote_status is True
    assert result[0].salary_text == "$81K - $87K"
    assert result[0].raw_payload["team"] == "Growth"
    assert not hasattr(result[0], "title_translated")

    await client.aclose()


@pytest.mark.anyio
async def test_ashby_collector_handles_optional_and_missing_fields() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "apiVersion": "1",
                "jobs": [
                    {
                        "title": "Analyst",
                        "jobUrl": "https://jobs.ashbyhq.com/analyst",
                        "address": {
                            "postalAddress": {
                                "addressLocality": "Cluj-Napoca",
                                "addressRegion": "Cluj",
                                "addressCountry": "Romania",
                            }
                        },
                    }
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = AshbyCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_name="ashby",
    )

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].description is None
    assert result[0].location == "Cluj-Napoca, Cluj, Romania"
    assert result[0].employment_type is None
    assert result[0].remote_status is None
    assert result[0].salary_text is None
    assert result[0].date_posted is None

    await client.aclose()


@pytest.mark.anyio
async def test_ashby_collector_maps_compensation_summary_to_salary_text() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "apiVersion": "1",
                "jobs": [
                    _ashby_job_payload(
                        compensation={
                            "compensationTierSummary": "Base + bonus",
                            "scrapeableCompensationSalarySummary": "",
                        }
                    )
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = AshbyCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_name="ashby",
        include_compensation=True,
    )

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].salary_text == "Base + bonus"

    await client.aclose()


@pytest.mark.anyio
async def test_ashby_collector_returns_empty_list_for_empty_jobs_response() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"apiVersion": "1", "jobs": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = AshbyCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_name="ashby",
    )

    result = await collector.fetch()

    assert result == []

    await client.aclose()


@pytest.mark.anyio
async def test_ashby_collector_raises_request_error_on_http_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, json={"error": "server"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = AshbyCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_name="ashby",
    )

    with pytest.raises(CollectionRequestError):
        await collector.fetch_raw_data()

    await client.aclose()


@pytest.mark.anyio
async def test_ashby_collector_raises_response_error_for_malformed_shape() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"jobs": {"not": "a-list"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = AshbyCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_name="ashby",
    )

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()
