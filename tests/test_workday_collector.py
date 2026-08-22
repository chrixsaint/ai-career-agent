from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest

from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import RawJobCapture, SourceType
from app.services.collection.providers.workday import WorkdayCollector

pytestmark = pytest.mark.anyio


def _posting(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "title": "Software Engineer",
        "externalPath": "/job/Bucharest/Software-Engineer_R0123456",
        "locationsText": "Bucharest, Romania",
        "postedOn": "Posted 2 Days Ago",
        "bulletFields": ["R0123456", "Division: Engineering"],
        "shortDescription": "Build resilient backend services.",
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            {
                "description": "Full responsibilities and qualifications.",
                "jobDescription": "Secondary full description.",
                "shortDescription": "Teaser only.",
            },
            "Full responsibilities and qualifications.",
        ),
        (
            {
                "jobDescription": "Detailed technical requirements.",
                "shortDescription": "Teaser only.",
            },
            "Detailed technical requirements.",
        ),
        (
            {
                "bulletFields": ["Responsibilities: investigate incidents"],
                "shortDescription": "Teaser only.",
            },
            "Responsibilities: investigate incidents",
        ),
        (
            {
                "bulletFields": ["R0123456"],
                "shortDescription": "Teaser only.",
            },
            "Teaser only.",
        ),
    ],
)
def test_workday_description_prefers_substantive_sources(
    payload: dict[str, object], expected: str
) -> None:
    assert WorkdayCollector._description(payload) == expected


def _collector(*, client: httpx.AsyncClient) -> WorkdayCollector:
    return WorkdayCollector(
        client=client,
        company_name="LSEG Romania",
        tenant="lseg",
        site="Careers",
        base_url="https://lseg.wd3.myworkdayjobs.com/Careers",
        max_pages=3,
    )


async def test_workday_collector_fetch_returns_standardized_jobs() -> None:
    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        assert request.method == "POST"
        assert (
            str(request.url)
            == "https://lseg.wd3.myworkdayjobs.com/wday/cxs/lseg/Careers/jobs"
        )
        assert request.read() == b'{"limit":20,"offset":0,"searchText":""}'

        return httpx.Response(
            status_code=200,
            json={
                "total": 2,
                "jobPostings": [
                    _posting(),
                    _posting(
                        title="Lead Data Engineer",
                        externalPath="/job/Bucharest/Lead-Data-Engineer_R0129999",
                        postedOn="Posted Today",
                        bulletFields=["R0129999"],
                    ),
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    fixed_now = datetime(2026, 8, 16, 10, 0, tzinfo=timezone.utc)
    collector._utc_now = staticmethod(lambda: fixed_now)  # type: ignore[method-assign]

    result = await collector.fetch()

    assert request_count == 1
    assert len(result) == 2
    assert all(isinstance(job, RawJobCapture) for job in result)

    first = result[0]
    assert first.source.name == "workday"
    assert first.source.type == SourceType.CAREER_PAGE
    assert first.source.provider_job_id == "R0123456"
    assert first.title == "Software Engineer"
    assert first.company_name == "LSEG Romania"
    assert first.description == "Build resilient backend services."
    assert first.location == "Bucharest, Romania"
    assert str(first.job_url) == (
        "https://lseg.wd3.myworkdayjobs.com/Careers"
        "/job/Bucharest/Software-Engineer_R0123456"
    )
    assert first.date_posted == datetime(2026, 8, 14, 10, 0, tzinfo=timezone.utc)

    second = result[1]
    assert second.source.provider_job_id == "R0129999"
    assert second.date_posted == fixed_now

    await client.aclose()


async def test_workday_collector_supports_pagination() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content.decode("utf-8"))
        offset = int(payload["offset"])
        if offset == 0:
            return httpx.Response(
                status_code=200,
                json={"total": 3, "jobPostings": [_posting(), _posting(title="A")]},
            )
        return httpx.Response(
            status_code=200,
            json={"total": 3, "jobPostings": [_posting(title="B")]},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = WorkdayCollector(
        client=client,
        company_name="NXP Semiconductors Romania",
        tenant="nxp",
        site="careers",
        base_url="https://nxp.wd3.myworkdayjobs.com/careers",
        page_size=2,
        max_pages=5,
    )

    result = await collector.fetch()

    assert len(result) == 3
    assert [job.title for job in result] == ["Software Engineer", "A", "B"]

    await client.aclose()


async def test_workday_collector_handles_missing_optional_fields() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "total": 1,
                "jobPostings": [
                    {
                        "title": "Technical Support Engineer",
                        "externalPath": (
                            "/job/Bucharest/Technical-Support-Engineer_JR112541"
                        ),
                    }
                ],
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = WorkdayCollector(
        client=client,
        company_name="PTC Romania",
        tenant="ptc",
        site="PTC",
        base_url="https://ptc.wd1.myworkdayjobs.com/PTC",
    )

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].description is None
    assert result[0].location is None
    assert result[0].date_posted is None
    assert result[0].source.provider_job_id == "JR112541"

    await client.aclose()


async def test_workday_collector_returns_empty_list_for_empty_results() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"total": 0, "jobPostings": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert result == []

    await client.aclose()


async def test_workday_collector_raises_request_error_on_http_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, json={"error": "server"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    with pytest.raises(CollectionRequestError):
        await collector.fetch_raw_data()

    await client.aclose()


async def test_workday_collector_raises_for_malformed_response_shape() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"jobPostings": {"bad": "shape"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()
