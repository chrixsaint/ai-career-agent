from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, JobSource, JobStatus
from app.models.job_source import SourceType
from app.services.collection.backfill_date_posted import (
    backfill_greenhouse_date_posted,
    extract_gh_jid,
)
from app.services.collection.providers.greenhouse import GreenhouseCollector

pytestmark = pytest.mark.anyio


async def _seed_source(
    session: AsyncSession,
    *,
    name: str,
    source_type: SourceType,
    collection_config: dict | None,
) -> JobSource:
    source = JobSource(
        name=name,
        type=source_type,
        collection_config=collection_config,
    )
    session.add(source)
    await session.flush()
    return source


async def _seed_job(
    session: AsyncSession,
    *,
    source_id: UUID,
    fingerprint: str,
    job_url: str,
    date_posted: datetime | None,
) -> Job:
    job = Job(
        fingerprint=fingerprint,
        title="Backend Engineer",
        description="Build systems",
        location="Remote",
        job_url=job_url,
        status=JobStatus.discovered,
        source_id=source_id,
        date_posted=date_posted,
    )
    session.add(job)
    await session.flush()
    return job


def test_extract_gh_jid_valid_url() -> None:
    assert extract_gh_jid("https://stripe.com/jobs/search?gh_jid=7587814") == "7587814"


def test_extract_gh_jid_unparseable_url() -> None:
    assert extract_gh_jid("https://stripe.com/jobs/search") is None
    assert extract_gh_jid("https://stripe.com/jobs/search?gh_jid=abc") is None


async def test_backfill_updates_null_date_posted_from_matching_first_published(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
    )
    job = await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f1",
        job_url="https://stripe.com/jobs/search?gh_jid=1001",
        date_posted=None,
    )
    await session.commit()

    async def fake_fetch_raw_data(self: GreenhouseCollector) -> list[dict[str, Any]]:
        return [
            {
                "id": 1001,
                "absolute_url": "https://stripe.com/jobs/search?gh_jid=1001",
                "first_published": "2026-07-30T06:59:38-04:00",
            }
        ]

    monkeypatch.setattr(
        GreenhouseCollector,
        "fetch_raw_data",
        fake_fetch_raw_data,
    )

    report = await backfill_greenhouse_date_posted(session)

    assert report.candidates == 1
    assert report.matched == 1
    assert report.updated == 1
    assert report.skipped_missing_api_record == 0
    assert report.skipped_missing_first_published == 0
    assert report.skipped_invalid_first_published == 0
    assert report.skipped_unparsable_url == 0

    refreshed = await session.get(Job, job.id)
    assert refreshed is not None
    assert refreshed.date_posted == datetime(2026, 7, 30, 10, 59, 38)


async def test_backfill_never_overwrites_existing_non_null_date_posted(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
    )
    existing = datetime(2026, 1, 1, 12, 0, 0)
    job = await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f2",
        job_url="https://stripe.com/jobs/search?gh_jid=2002",
        date_posted=existing,
    )
    await session.commit()

    async def fake_fetch_raw_data(self: GreenhouseCollector) -> list[dict[str, Any]]:
        return [
            {
                "id": 2002,
                "absolute_url": "https://stripe.com/jobs/search?gh_jid=2002",
                "first_published": "2025-01-01T01:00:00-04:00",
            }
        ]

    monkeypatch.setattr(
        GreenhouseCollector,
        "fetch_raw_data",
        fake_fetch_raw_data,
    )

    report = await backfill_greenhouse_date_posted(session)

    assert report.candidates == 0
    assert report.updated == 0

    refreshed = await session.get(Job, job.id)
    assert refreshed is not None
    assert refreshed.date_posted == existing


async def test_backfill_counter_paths_cover_unmatched_missing_invalid_and_unparseable(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
    )

    await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f3",
        job_url="https://stripe.com/jobs/search?gh_jid=3003",
        date_posted=None,
    )
    await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f4",
        job_url="https://stripe.com/jobs/search?gh_jid=4004",
        date_posted=None,
    )
    await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f5",
        job_url="https://stripe.com/jobs/search?gh_jid=5005",
        date_posted=None,
    )
    await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f6",
        job_url="https://stripe.com/jobs/search",
        date_posted=None,
    )
    await session.commit()

    async def fake_fetch_raw_data(self: GreenhouseCollector) -> list[dict[str, Any]]:
        return [
            {
                "id": 4004,
                "absolute_url": "https://stripe.com/jobs/search?gh_jid=4004",
                "first_published": "",
            },
            {
                "id": 5005,
                "absolute_url": "https://stripe.com/jobs/search?gh_jid=5005",
                "first_published": "not-a-date",
            },
        ]

    monkeypatch.setattr(
        GreenhouseCollector,
        "fetch_raw_data",
        fake_fetch_raw_data,
    )

    report = await backfill_greenhouse_date_posted(session)

    assert report.candidates == 4
    assert report.matched == 2
    assert report.updated == 0
    assert report.skipped_missing_api_record == 1
    assert report.skipped_missing_first_published == 1
    assert report.skipped_invalid_first_published == 1
    assert report.skipped_unparsable_url == 1


async def test_backfill_ignores_non_greenhouse_sources(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = await _seed_source(
        session,
        name="jooble",
        source_type=SourceType.public_api,
        collection_config={"keywords": "python", "location": "Romania"},
    )
    job = await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f7",
        job_url="https://jobs.example.com/jooble/7",
        date_posted=None,
    )
    await session.commit()

    async def fake_fetch_raw_data(self: GreenhouseCollector) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(
        GreenhouseCollector,
        "fetch_raw_data",
        fake_fetch_raw_data,
    )

    report = await backfill_greenhouse_date_posted(session)

    assert report.candidates == 0
    assert report.matched == 0
    assert report.updated == 0

    refreshed = await session.get(Job, job.id)
    assert refreshed is not None
    assert refreshed.date_posted is None


async def test_backfill_is_idempotent_on_second_execution(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
    )
    job = await _seed_job(
        session,
        source_id=source.id,
        fingerprint="f8",
        job_url="https://stripe.com/jobs/search?gh_jid=8008",
        date_posted=None,
    )
    await session.commit()

    async def fake_fetch_raw_data(self: GreenhouseCollector) -> list[dict[str, Any]]:
        return [
            {
                "id": 8008,
                "absolute_url": "https://stripe.com/jobs/search?gh_jid=8008",
                "first_published": "2026-08-14T08:30:00+00:00",
            }
        ]

    monkeypatch.setattr(
        GreenhouseCollector,
        "fetch_raw_data",
        fake_fetch_raw_data,
    )

    first = await backfill_greenhouse_date_posted(session)
    second = await backfill_greenhouse_date_posted(session)

    assert first.candidates == 1
    assert first.matched == 1
    assert first.updated == 1

    assert second.candidates == 0
    assert second.matched == 0
    assert second.updated == 0

    refreshed = await session.get(Job, job.id)
    assert refreshed is not None
    assert refreshed.date_posted == datetime(2026, 8, 14, 8, 30, 0)


async def test_backfill_with_source_ids_limits_scope(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    greenhouse = await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
    )
    ignored = await _seed_source(
        session,
        name="jooble",
        source_type=SourceType.public_api,
        collection_config={"keywords": "python", "location": "Romania"},
    )

    target_job = await _seed_job(
        session,
        source_id=greenhouse.id,
        fingerprint="f9",
        job_url="https://stripe.com/jobs/search?gh_jid=9009",
        date_posted=None,
    )
    ignored_job = await _seed_job(
        session,
        source_id=ignored.id,
        fingerprint="f10",
        job_url="https://jobs.example.com/jooble/9010",
        date_posted=None,
    )
    await session.commit()

    async def fake_fetch_raw_data(self: GreenhouseCollector) -> list[dict[str, Any]]:
        if self.board_token == "stripe":
            return [
                {
                    "id": 9009,
                    "absolute_url": "https://stripe.com/jobs/search?gh_jid=9009",
                    "first_published": "2026-08-14T08:30:00+00:00",
                }
            ]
        return []

    monkeypatch.setattr(
        GreenhouseCollector,
        "fetch_raw_data",
        fake_fetch_raw_data,
    )

    report = await backfill_greenhouse_date_posted(
        session,
        source_ids=[greenhouse.id],
    )

    assert report.candidates == 1
    assert report.matched == 1
    assert report.updated == 1

    refreshed_target = await session.get(Job, target_job.id)
    refreshed_ignored = await session.get(Job, ignored_job.id)
    assert refreshed_target is not None and refreshed_target.date_posted is not None
    assert refreshed_ignored is not None and refreshed_ignored.date_posted is None
