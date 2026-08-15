from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx
import pytest

from app.core.config import Settings
from app.services.collection.exceptions import CollectionConfigurationError
from app.services.collection.models import RawJobCapture
from app.services.collection.providers.jooble import JoobleCollector


@pytest.mark.anyio
async def test_jooble_collector_fetch_returns_standardized_raw_job_capture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JOOBLE_API_KEY", "super-secret-api-key")
    monkeypatch.setenv("JOOBLE_API_URL", "https://jooble.test/api/")

    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        assert request.method == "POST"
        assert "/api/super-secret-api-key" in str(request.url)
        return httpx.Response(
            status_code=200,
            json={
                "jobs": [
                    {
                        "title": "Backend Engineer",
                        "company": "Example Labs",
                        "link": "https://jobs.example.com/backend-engineer",
                        "location": "Bucharest, Romania",
                        "snippet": "Build backend services.",
                        "updated": "2026-08-15T09:30:00+03:00",
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = JoobleCollector(settings=Settings(), client=client, keywords="python")

    result = await collector.fetch()

    assert request_count == 1
    assert len(result) == 1
    assert isinstance(result[0], RawJobCapture)
    assert result[0].title == "Backend Engineer"
    assert result[0].company_name == "Example Labs"
    assert result[0].date_posted == datetime(2026, 8, 15, 6, 30, tzinfo=timezone.utc)
    assert result[0].date_posted is not None
    assert result[0].date_posted.tzinfo is not None

    await client.aclose()


@pytest.mark.anyio
async def test_jooble_collector_sets_date_posted_none_when_updated_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JOOBLE_API_KEY", "super-secret-api-key")
    monkeypatch.setenv("JOOBLE_API_URL", "https://jooble.test/api/")

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "jobs": [
                    {
                        "title": "Backend Engineer",
                        "company": "Example Labs",
                        "link": "https://jobs.example.com/backend-engineer",
                        "location": "Bucharest, Romania",
                        "snippet": "Build backend services.",
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = JoobleCollector(settings=Settings(), client=client, keywords="python")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].date_posted is None

    await client.aclose()


@pytest.mark.anyio
async def test_jooble_collector_sets_date_posted_none_when_updated_invalid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JOOBLE_API_KEY", "super-secret-api-key")
    monkeypatch.setenv("JOOBLE_API_URL", "https://jooble.test/api/")

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            json={
                "jobs": [
                    {
                        "title": "Backend Engineer",
                        "company": "Example Labs",
                        "link": "https://jobs.example.com/backend-engineer",
                        "location": "Bucharest, Romania",
                        "snippet": "Build backend services.",
                        "updated": "not-a-date",
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = JoobleCollector(settings=Settings(), client=client, keywords="python")

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].date_posted is None

    await client.aclose()


@pytest.mark.anyio
async def test_jooble_collector_raises_when_api_key_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JOOBLE_API_KEY", raising=False)

    collector = JoobleCollector(settings=Settings(_env_file=None))

    with pytest.raises(CollectionConfigurationError):
        await collector.fetch_raw_data()


@pytest.mark.anyio
async def test_jooble_logs_do_not_expose_api_key(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("JOOBLE_API_KEY", "super-secret-api-key")
    monkeypatch.setenv("JOOBLE_API_URL", "https://jooble.test/api/")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, json={"jobs": []})

    caplog.set_level(logging.INFO)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = JoobleCollector(settings=Settings(), client=client, keywords="python")

    await collector.fetch_raw_data()

    all_messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "super-secret-api-key" not in all_messages
    assert "source=jooble" in all_messages
    assert "HTTP Request: POST" in all_messages
    assert "[REDACTED]" in all_messages

    await client.aclose()
