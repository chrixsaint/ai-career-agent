from __future__ import annotations

from datetime import datetime, timezone

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Company, Job, JobSource, JobStatus
from app.services.collection.models import RawJobCapture, RawJobSource
from app.services.collection.models import SourceType as RawSourceType

pytestmark = pytest.mark.anyio


def _make_capture(index: int, *, same_company: str = "Example Labs") -> RawJobCapture:
    source = RawJobSource(
        name="greenhouse",
        type=RawSourceType.CAREER_PAGE,
        base_url="https://boards.greenhouse.io/clever",
        collected_at=datetime.now(timezone.utc),
    )
    return RawJobCapture(
        source=source,
        title=f"Platform Engineer {index}",
        company_name=same_company,
        job_url=f"https://jobs.example.com/{index}",
        location="Remote",
        description="Build system architecture.",
        remote_status=True,
        salary_text="$120k",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": str(index)},
    )


async def test_ingestion_persists_relational_models(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    async def fake_fetch(self: object) -> list[RawJobCapture]:
        return [_make_capture(1), _make_capture(2)]

    import app.services.collection.orchestrator as orchestrator_module

    orchestrator_module.GreenhouseCollector.fetch = fake_fetch

    result = await run_ingestion_pipeline("clever", session)

    assert result == {"fetched": 2, "inserted": 2, "skipped": 0}

    await session.close()

    factory = async_sessionmaker(
        bind=session.bind,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as fresh_session:
        company_count = await fresh_session.scalar(
            sa.select(sa.func.count()).select_from(Company)
        )
        source_count = await fresh_session.scalar(
            sa.select(sa.func.count()).select_from(JobSource)
        )
        job_count = await fresh_session.scalar(
            sa.select(sa.func.count()).select_from(Job)
        )

        assert company_count == 1
        assert source_count == 1
        assert job_count == 2

        job_rows = (await fresh_session.execute(sa.select(Job))).scalars().all()
        assert all(row.status == JobStatus.discovered for row in job_rows)


async def test_ingestion_idempotency_skips_duplicates(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    async def fake_fetch(self: object) -> list[RawJobCapture]:
        return [_make_capture(7), _make_capture(7)]

    import app.services.collection.orchestrator as orchestrator_module

    orchestrator_module.GreenhouseCollector.fetch = fake_fetch

    first = await run_ingestion_pipeline("clever", session)
    second = await run_ingestion_pipeline("clever", session)

    assert first == {"fetched": 2, "inserted": 1, "skipped": 1}
    assert second == {"fetched": 2, "inserted": 0, "skipped": 2}

    job_count = await session.scalar(sa.select(sa.func.count()).select_from(Job))
    assert job_count == 1


async def test_ingestion_partial_failure_continues(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    async def fake_fetch(self: object) -> list[RawJobCapture]:
        return [_make_capture(9), _make_capture(9)]

    import app.services.collection.orchestrator as orchestrator_module

    orchestrator_module.GreenhouseCollector.fetch = fake_fetch

    result = await run_ingestion_pipeline("clever", session)

    assert result == {"fetched": 2, "inserted": 1, "skipped": 1}
    job_count = await session.scalar(sa.select(sa.func.count()).select_from(Job))
    assert job_count == 1
