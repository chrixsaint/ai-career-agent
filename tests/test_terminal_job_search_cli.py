from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import StringIO

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli.jobs import run_jobs_command
from app.models import Company, Job, JobSource, JobStatus
from app.models.job_source import SourceType

pytestmark = pytest.mark.anyio


async def _seed_terminal_jobs(session: AsyncSession) -> None:
    company = Company(name="Example Labs", website="https://example.com")
    greenhouse = JobSource(
        name="greenhouse",
        type=SourceType.career_page,
        base_url="https://boards.greenhouse.io/example",
        collection_config={"board_tokens": ["example"], "include_content": True},
    )
    jooble = JobSource(
        name="jooble",
        type=SourceType.public_api,
        base_url="https://jooble.org/api/",
        collection_config={"keywords": "python", "location": ""},
    )
    session.add_all([company, greenhouse, jooble])
    await session.flush()

    now = datetime(2026, 8, 15, 12, 0)
    now_utc = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)
    session.add_all(
        [
            Job(
                fingerprint="cli-recent-1",
                title="Recent Python Role",
                description="Python backend systems",
                location="Remote US",
                remote_status=True,
                salary="$150k",
                date_posted=now - timedelta(days=1),
                job_url="https://example.com/jobs/recent-python",
                status=JobStatus.discovered,
                company_id=company.id,
                source_id=greenhouse.id,
                created_at=now_utc - timedelta(hours=2),
                updated_at=now_utc - timedelta(hours=2),
            ),
            Job(
                fingerprint="cli-recent-2",
                title="Recent Backend Role",
                description="Distributed backend platform",
                location="London, UK",
                remote_status=False,
                salary="$140k",
                date_posted=now - timedelta(days=3),
                job_url="https://example.com/jobs/recent-backend",
                status=JobStatus.discovered,
                company_id=company.id,
                source_id=greenhouse.id,
                created_at=now_utc - timedelta(hours=20),
                updated_at=now_utc - timedelta(hours=20),
            ),
            Job(
                fingerprint="cli-old-1",
                title="Old Backend Role",
                description="Legacy backend role",
                location="New York, NY",
                remote_status=False,
                salary="$120k",
                date_posted=now - timedelta(days=8),
                job_url="https://example.com/jobs/old-backend",
                status=JobStatus.discovered,
                company_id=company.id,
                source_id=greenhouse.id,
                created_at=now_utc - timedelta(days=3),
                updated_at=now_utc - timedelta(days=3),
            ),
            Job(
                fingerprint="cli-unknown-1",
                title="Unknown Date Role",
                description="Python support role",
                location="Remote",
                remote_status=True,
                salary="$110k",
                date_posted=None,
                job_url="https://jooble.org/jdp/unknown-date-role",
                status=JobStatus.discovered,
                company_id=company.id,
                source_id=jooble.id,
                created_at=now_utc - timedelta(hours=1),
                updated_at=now_utc - timedelta(hours=1),
            ),
        ]
    )
    await session.flush()


async def _run_cli(session: AsyncSession, **kwargs: object) -> str:
    stream = StringIO()
    now = datetime(2026, 8, 15, 12, 0, tzinfo=timezone.utc)

    await run_jobs_command(
        session=session,
        query=kwargs.get("query"),
        location=kwargs.get("location"),
        posted_within=kwargs.get("posted_within"),
        added_within=kwargs.get("added_within"),
        source=kwargs.get("source"),
        limit=int(kwargs.get("limit", 20)),
        sort=kwargs.get("sort") if "sort" in kwargs else None,
        now_utc=now,
        stream=stream,
    )
    return stream.getvalue()


async def test_posted_within_7d_filters_by_date_and_excludes_null(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, posted_within="7d", limit=20)

    assert "Recent Python Role" in output
    assert "Recent Backend Role" in output
    assert "Old Backend Role" not in output
    assert "Unknown Date Role" not in output


async def test_added_within_1d_filters_by_created_at_and_includes_null_date_posted(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, added_within="1d", limit=50)

    unknown_idx = output.index("Unknown Date Role")
    recent_python_idx = output.index("Recent Python Role")
    recent_backend_idx = output.index("Recent Backend Role")

    assert "Recent Python Role" in output
    assert "Recent Backend Role" in output
    assert "Unknown Date Role" in output
    assert "Old Backend Role" not in output
    assert unknown_idx < recent_python_idx < recent_backend_idx


async def test_added_within_can_be_combined_with_query(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, added_within="1d", query="python", limit=50)

    assert "Recent Python Role" in output
    assert "Unknown Date Role" in output
    assert "Recent Backend Role" not in output
    assert "Old Backend Role" not in output


async def test_added_within_can_be_combined_with_source(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, added_within="1d", source="jooble", limit=50)

    assert "Unknown Date Role" in output
    assert "Recent Python Role" not in output


async def test_added_within_plus_explicit_newest_uses_date_posted_ordering(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(
        session,
        added_within="1d",
        sort="newest",
        limit=50,
    )

    recent_python_idx = output.index("Recent Python Role")
    recent_backend_idx = output.index("Recent Backend Role")
    unknown_idx = output.index("Unknown Date Role")

    assert recent_python_idx < recent_backend_idx < unknown_idx


async def test_newest_first_sort_places_known_dates_first_and_null_last(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, sort="newest", limit=20)

    recent_python_idx = output.index("Recent Python Role")
    recent_backend_idx = output.index("Recent Backend Role")
    old_idx = output.index("Old Backend Role")
    unknown_idx = output.index("Unknown Date Role")

    assert recent_python_idx < recent_backend_idx < old_idx < unknown_idx


async def test_location_filter_is_case_insensitive(session: AsyncSession) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, location="remote", limit=20)

    assert "Recent Python Role" in output
    assert "Unknown Date Role" in output
    assert "Recent Backend Role" not in output


async def test_query_filter_works_for_terminal_search(session: AsyncSession) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, query="python", limit=20)

    assert "Recent Python Role" in output
    assert "Unknown Date Role" in output
    assert "Recent Backend Role" not in output


async def test_source_filter_limits_results(session: AsyncSession) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, source="jooble", limit=20)

    assert "Unknown Date Role" in output
    assert "Recent Python Role" not in output


async def test_limit_applies_at_query_layer(session: AsyncSession) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, limit=1)

    assert "Found 1 jobs" in output


async def test_null_date_displays_unknown_and_url_is_unchanged(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, source="jooble", limit=20)

    assert "Posted: unknown" in output
    assert "https://jooble.org/jdp/unknown-date-role" in output


async def test_search_does_not_mutate_database(session: AsyncSession) -> None:
    await _seed_terminal_jobs(session)

    before_count = int(
        await session.scalar(sa.select(sa.func.count()).select_from(Job)) or 0
    )
    job = await session.scalar(sa.select(Job).where(Job.fingerprint == "cli-recent-1"))
    assert job is not None
    before_updated_at = job.updated_at

    _ = await _run_cli(session, query="backend", posted_within="7d", limit=10)

    after_count = int(
        await session.scalar(sa.select(sa.func.count()).select_from(Job)) or 0
    )
    refreshed = await session.scalar(
        sa.select(Job).where(Job.fingerprint == "cli-recent-1")
    )

    assert refreshed is not None
    assert after_count == before_count
    assert refreshed.updated_at == before_updated_at


async def test_cli_displays_translation_line_when_title_translated_is_distinct(
    session: AsyncSession,
) -> None:
    company = Company(name="Translation Labs", website="https://example.com")
    source = JobSource(
        name="greenhouse",
        type=SourceType.career_page,
        base_url="https://boards.greenhouse.io/example",
        collection_config={"board_tokens": ["example"], "include_content": True},
    )
    session.add_all([company, source])
    await session.flush()

    session.add(
        Job(
            fingerprint="cli-title-original",
            title="LACATUS MECANIC",
            title_translated="Mechanical Locksmith",
            description="Platform engineering",
            location="Remote",
            remote_status=True,
            salary="$160k",
            date_posted=datetime(2026, 8, 15, 12, 0),
            job_url="https://example.com/jobs/translated-title",
            status=JobStatus.discovered,
            company_id=company.id,
            source_id=source.id,
        )
    )
    await session.flush()

    output = await _run_cli(session, limit=20)

    assert "1. LACATUS MECANIC" in output
    assert "English: Mechanical Locksmith" in output
    assert "Translation Labs" in output
    assert "Location: Remote" in output
    assert "Posted: Today" in output
    assert "Source: greenhouse" in output
    assert "https://example.com/jobs/translated-title" in output


async def test_cli_displays_only_original_title_when_translation_is_null(
    session: AsyncSession,
) -> None:
    await _seed_terminal_jobs(session)

    output = await _run_cli(session, source="greenhouse", limit=20)

    assert "Recent Python Role" in output
    assert "English:" not in output


async def test_cli_hides_translation_line_when_identical_to_original(
    session: AsyncSession,
) -> None:
    company = Company(name="Same Title Labs", website="https://example.com")
    source = JobSource(
        name="jooble",
        type=SourceType.public_api,
        base_url="https://jooble.org/api/",
        collection_config={"keywords": "python", "location": ""},
    )
    session.add_all([company, source])
    await session.flush()

    session.add(
        Job(
            fingerprint="cli-title-same",
            title="Backend Engineer",
            title_translated="Backend Engineer",
            description="Backend engineering",
            location="Bucharest",
            remote_status=True,
            salary="$140k",
            date_posted=datetime(2026, 8, 15, 12, 0),
            job_url="https://example.com/jobs/same-title",
            status=JobStatus.discovered,
            company_id=company.id,
            source_id=source.id,
        )
    )
    await session.flush()

    output = await _run_cli(session, source="jooble", limit=20)

    assert "Backend Engineer" in output
    assert "English:" not in output
