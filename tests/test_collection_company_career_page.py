from __future__ import annotations

import httpx
import pytest

from app.core.config import Settings
from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import RawJobCapture, SourceType
from app.services.collection.providers.greenhouse import GreenhouseCollector


@pytest.mark.anyio
async def test_greenhouse_collector_fetch_returns_raw_job_capture() -> None:
    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        assert request.method == "GET"
        assert str(request.url).startswith(
            "https://boards-api.greenhouse.io/v1/boards/stripe/jobs"
        )
        assert request.url.params.get("content") == "true"

        return httpx.Response(
            status_code=200,
            json={
                "jobs": [
                    {
                        "id": 1,
                        "title": "Software Engineer",
                        "company_name": "Stripe",
                        "absolute_url": "https://stripe.com/jobs/search?gh_jid=1",
                        "location": {"name": "London"},
                        "content": "<p>Build systems</p>",
                        "first_published": "2026-07-30T06:59:38-04:00",
                        "updated_at": "2026-08-06T12:10:12-04:00",
                        "departments": [{"name": "Engineering"}],
                        "offices": [{"name": "United Kingdom Locations"}],
                    },
                    {
                        "id": 2,
                        "title": "",
                        "company_name": "Stripe",
                        "absolute_url": "https://stripe.com/jobs/search?gh_jid=2",
                    },
                ],
                "meta": {"total": 2},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = GreenhouseCollector(
        settings=Settings(_env_file=None),
        client=client,
        board_token="stripe",
        include_content=True,
    )

    result = await collector.fetch()

    assert request_count == 1
    assert len(result) == 1
    assert isinstance(result[0], RawJobCapture)
    assert result[0].source.name == "greenhouse"
    assert result[0].source.type == SourceType.CAREER_PAGE
    assert result[0].title == "Software Engineer"
    assert result[0].company_name == "Stripe"
    assert str(result[0].job_url) == "https://stripe.com/jobs/search?gh_jid=1"
    assert result[0].location == "London"
    assert result[0].description == "<p>Build systems</p>"
    assert result[0].date_posted is not None
    assert result[0].date_posted.isoformat() == "2026-07-30T06:59:38-04:00"
    assert result[0].tags == ["Engineering", "United Kingdom Locations"]

    await client.aclose()


@pytest.mark.anyio
async def test_greenhouse_collector_fetch_without_content_omits_description() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("content") is None
        return httpx.Response(
            status_code=200,
            json={
                "jobs": [
                    {
                        "id": 10,
                        "title": "Analyst",
                        "company_name": "Stripe",
                        "absolute_url": "https://stripe.com/jobs/search?gh_jid=10",
                        "location": {"name": "Toronto"},
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = GreenhouseCollector(
        settings=Settings(_env_file=None),
        client=client,
        include_content=False,
    )

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].description is None

    await client.aclose()


@pytest.mark.anyio
async def test_greenhouse_collector_raises_for_malformed_response_shape() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"jobs": {"not": "a-list"}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = GreenhouseCollector(settings=Settings(_env_file=None), client=client)

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()


@pytest.mark.anyio
async def test_greenhouse_collector_raises_request_error_on_http_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, json={"error": "server"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = GreenhouseCollector(settings=Settings(_env_file=None), client=client)

    with pytest.raises(CollectionRequestError):
        await collector.fetch_raw_data()

    await client.aclose()


def test_greenhouse_provider_identity_and_endpoint_mapping() -> None:
    collector = GreenhouseCollector(
        settings=Settings(_env_file=None),
        board_token="stripe",
    )

    assert collector.source_name == "greenhouse"
    assert collector.source_type == SourceType.CAREER_PAGE.value
    assert (
        collector._build_endpoint()
        == "https://boards-api.greenhouse.io/v1/boards/stripe/jobs"
    )
