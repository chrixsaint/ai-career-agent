from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Company, Job, JobSource, JobStatus
from app.models.job_source import SourceType
from app.services.collection.job_retention import (
    delete_jobs_older_than_retention_window,
)

pytestmark = pytest.mark.anyio


async def _seed_source(
    session: AsyncSession,
    *,
    name: str,
    source_type: SourceType,
) -> JobSource:
    source = JobSource(name=name, type=source_type)
    session.add(source)
    await session.flush()
    return source


async def _seed_company(session: AsyncSession, *, name: str) -> Company:
    company = Company(name=name)
    session.add(company)
    await session.flush()
    return company


async def _seed_job(
    session: AsyncSession,
    *,
    fingerprint: str,
    source_id: UUID,
    company_id: UUID,
    date_posted: datetime | None,
    title: str,
    location: str,
    salary: str,
) -> Job:
    job = Job(
        fingerprint=fingerprint,
        title=title,
        description=f"Description for {title}",
        location=location,
        remote_status=True,
        salary=salary,
        date_posted=date_posted,
        job_url=f"https://jobs.example.com/{fingerprint}",
        status=JobStatus.discovered,
        company_id=company_id,
        source_id=source_id,
    )
    session.add(job)
    await session.flush()
    return job


async def test_retention_deletes_only_jobs_older_than_14_days(
    session: AsyncSession,
) -> None:
    now_utc = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)

    company = await _seed_company(session, name="Retention Labs")
    greenhouse = await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
    )
    jooble = await _seed_source(
        session,
        name="jooble",
        source_type=SourceType.public_api,
    )

    today_job = await _seed_job(
        session,
        fingerprint="retain-today",
        source_id=greenhouse.id,
        company_id=company.id,
        date_posted=now_naive,
        title="Today Job",
        location="Bucharest",
        salary="$100k",
    )
    seven_day_job = await _seed_job(
        session,
        fingerprint="retain-seven",
        source_id=greenhouse.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=7),
        title="Seven Day Job",
        location="Romania",
        salary="$110k",
    )
    boundary_job = await _seed_job(
        session,
        fingerprint="retain-boundary",
        source_id=jooble.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=14),
        title="Boundary Job",
        location="Remote",
        salary="$120k",
    )
    old_job = await _seed_job(
        session,
        fingerprint="delete-fifteen",
        source_id=greenhouse.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=15),
        title="Fifteen Day Job",
        location="Cluj",
        salary="$130k",
    )
    ancient_job = await _seed_job(
        session,
        fingerprint="delete-ancient",
        source_id=jooble.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=120),
        title="Ancient Job",
        location="Iasi",
        salary="$140k",
    )
    unknown_date_job = await _seed_job(
        session,
        fingerprint="retain-null-date",
        source_id=jooble.id,
        company_id=company.id,
        date_posted=None,
        title="Unknown Date Job",
        location="Timisoara",
        salary="$150k",
    )

    await session.commit()

    report = await delete_jobs_older_than_retention_window(session, now_utc=now_utc)

    assert report.candidates == 2
    assert report.deleted == 2
    assert report.remaining_unknown_date == 1
    assert report.cutoff_utc == datetime(2026, 8, 1, 12, 0)

    remaining_fingerprints = set(
        (
            await session.execute(
                sa.select(Job.fingerprint).order_by(Job.fingerprint.asc())
            )
        )
        .scalars()
        .all()
    )

    assert "delete-fifteen" not in remaining_fingerprints
    assert "delete-ancient" not in remaining_fingerprints
    assert "retain-today" in remaining_fingerprints
    assert "retain-seven" in remaining_fingerprints
    assert "retain-boundary" in remaining_fingerprints
    assert "retain-null-date" in remaining_fingerprints

    refreshed_today = await session.get(Job, today_job.id)
    refreshed_seven = await session.get(Job, seven_day_job.id)
    refreshed_boundary = await session.get(Job, boundary_job.id)
    refreshed_unknown = await session.get(Job, unknown_date_job.id)
    refreshed_old = await session.get(Job, old_job.id)
    refreshed_ancient = await session.get(Job, ancient_job.id)

    assert refreshed_today is not None
    assert refreshed_today.title == "Today Job"
    assert refreshed_today.location == "Bucharest"
    assert refreshed_today.salary == "$100k"
    assert refreshed_today.date_posted == now_naive

    assert refreshed_seven is not None
    assert refreshed_seven.title == "Seven Day Job"
    assert refreshed_seven.date_posted == now_naive - timedelta(days=7)

    assert refreshed_boundary is not None
    assert refreshed_boundary.title == "Boundary Job"
    assert refreshed_boundary.date_posted == now_naive - timedelta(days=14)

    assert refreshed_unknown is not None
    assert refreshed_unknown.title == "Unknown Date Job"
    assert refreshed_unknown.date_posted is None

    assert refreshed_old is None
    assert refreshed_ancient is None


async def test_retention_operation_is_idempotent(session: AsyncSession) -> None:
    now_utc = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)

    company = await _seed_company(session, name="Idempotent Labs")
    source = await _seed_source(
        session,
        name="lever",
        source_type=SourceType.public_api,
    )

    await _seed_job(
        session,
        fingerprint="idempotent-old",
        source_id=source.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=60),
        title="Old Role",
        location="Remote",
        salary="$80k",
    )
    await _seed_job(
        session,
        fingerprint="idempotent-null",
        source_id=source.id,
        company_id=company.id,
        date_posted=None,
        title="Unknown Role",
        location="Remote",
        salary="$90k",
    )
    await session.commit()

    first = await delete_jobs_older_than_retention_window(session, now_utc=now_utc)
    second = await delete_jobs_older_than_retention_window(session, now_utc=now_utc)

    assert first.candidates == 1
    assert first.deleted == 1
    assert first.remaining_unknown_date == 1

    assert second.candidates == 0
    assert second.deleted == 0
    assert second.remaining_unknown_date == 1

    remaining = (
        (
            await session.execute(
                sa.select(Job.fingerprint).order_by(Job.fingerprint.asc())
            )
        )
        .scalars()
        .all()
    )
    assert remaining == ["idempotent-null"]


async def test_retention_handles_mixed_naive_and_aware_dates(
    session: AsyncSession,
) -> None:
    now_utc = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)

    company = await _seed_company(session, name="Timezone Labs")
    source = await _seed_source(
        session,
        name="timezone-source",
        source_type=SourceType.public_api,
    )

    old_aware = await _seed_job(
        session,
        fingerprint="tz-aware-old",
        source_id=source.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=16),
        title="Aware Old",
        location="Remote",
        salary="$95k",
    )
    recent_naive = await _seed_job(
        session,
        fingerprint="tz-naive-recent",
        source_id=source.id,
        company_id=company.id,
        date_posted=now_naive - timedelta(days=1),
        title="Naive Recent",
        location="Remote",
        salary="$105k",
    )

    await session.commit()

    # Simulate a mixed in-memory state where the ORM identity map holds
    # timezone-aware data while persisted values remain naive in the DB schema.
    loaded_old = await session.get(Job, old_aware.id)
    assert loaded_old is not None
    loaded_old.date_posted = (now_utc - timedelta(days=16)).astimezone(timezone.utc)

    with session.no_autoflush:
        report = await delete_jobs_older_than_retention_window(
            session,
            now_utc=now_utc,
        )

    assert report.candidates == 1
    assert report.deleted == 1

    refreshed_old = await session.get(Job, old_aware.id)
    refreshed_recent = await session.get(Job, recent_naive.id)

    assert refreshed_old is None
    assert refreshed_recent is not None
    assert refreshed_recent.fingerprint == "tz-naive-recent"
