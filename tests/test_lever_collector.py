from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import EmploymentType, RawJobCapture, SourceType
from app.services.collection.providers.lever import LeverCollector

pytestmark = pytest.mark.anyio


def _payload(*, workplace_type: str = "remote") -> list[dict[str, object]]:
    return [
        {
            "id": "post-1",
            "text": "Senior Backend Engineer",
            "categories": {
                "location": "Remote US",
                "commitment": "Full Time",
                "team": "Engineering",
                "department": "Platform",
            },
            "description": "<p>HTML Description</p>",
            "descriptionPlain": "Plain Description",
            "hostedUrl": "https://jobs.lever.co/acme/post-1",
            "applyUrl": "https://jobs.lever.co/acme/post-1/apply",
            "workplaceType": workplace_type,
            "salaryRange": {"min": 100000, "max": 150000, "currency": "USD"},
            "lists": [
                {"text": "Benefits", "content": "Health"},
                {"text": "Requirements", "content": "Python"},
            ],
        }
    ]


@pytest.mark.parametrize(
    ("workplace_type", "expected"),
    [
        ("remote", True),
        ("on-site", False),
        ("hybrid", False),
        ("unspecified", None),
    ],
)
async def test_lever_collector_maps_workplace_type_to_remote_status(
    workplace_type: str,
    expected: bool | None,
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json=_payload(workplace_type=workplace_type),
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].remote_status is expected
    await client.aclose()


async def test_lever_collector_preserves_primary_description_and_hosted_url() -> None:
    created_at_ms = 1_723_852_800_000

    def handler(_: httpx.Request) -> httpx.Response:
        payload = _payload()
        payload[0]["createdAt"] = created_at_ms
        return httpx.Response(status_code=200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    result = await collector.fetch()

    assert len(result) == 1
    assert isinstance(result[0], RawJobCapture)
    assert result[0].source.name == "lever"
    assert result[0].source.type == SourceType.PUBLIC_API
    assert result[0].source.provider_job_id == "post-1"
    assert str(result[0].job_url) == "https://jobs.lever.co/acme/post-1"
    assert result[0].description is not None
    assert result[0].description.startswith("Plain Description")
    assert "Benefits: Health" in result[0].description
    assert "Requirements: Python" in result[0].description
    assert result[0].employment_type == EmploymentType.FULL_TIME
    assert result[0].date_posted == datetime.fromtimestamp(
        created_at_ms / 1000,
        tz=timezone.utc,
    )
    assert result[0].date_posted is not None
    assert result[0].date_posted.tzinfo is not None
    await client.aclose()


async def test_lever_collector_sets_date_posted_none_when_created_at_missing() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=_payload())

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].date_posted is None
    await client.aclose()


async def test_lever_collector_sets_date_posted_none_for_invalid_created_at() -> None:
    payload = _payload()
    payload[0]["createdAt"] = "invalid-timestamp"

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].date_posted is None
    await client.aclose()


async def test_lever_collector_uses_site_name_for_company_when_no_company_field() -> (
    None
):
    payload = _payload()
    payload[0]["hostedUrl"] = "https://jobs.lever.co/"

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].company_name == "acme"
    await client.aclose()


async def test_lever_collector_raises_for_malformed_response_shape() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"jobs": []})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()


async def test_lever_collector_raises_request_error_on_http_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, json={"error": "server"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = LeverCollector(client=client, site_name="acme")

    with pytest.raises(CollectionRequestError):
        await collector.fetch_raw_data()

    await client.aclose()
