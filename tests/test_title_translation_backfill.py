from __future__ import annotations

from datetime import datetime
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Company, Job, JobSource, JobStatus
from app.models.job_source import SourceType
from app.services.translation import backfill as backfill_module
from app.services.translation.backfill import backfill_job_title_translations
from app.services.translation.base import TitleTranslationBackend
from app.services.translation.service import JobTitleTranslationService

pytestmark = pytest.mark.anyio


class _FakeBackend(TitleTranslationBackend):
    def __init__(self, mapping: dict[str, str | None]) -> None:
        self.mapping = mapping
        self.calls: list[str] = []

    def is_configured(self) -> bool:
        return True

    async def translate_to_english(self, title: str) -> str | None:
        self.calls.append(title)
        return self.mapping.get(title)


class _RaisingService:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def translate_title(self, title: str | None) -> str | None:
        if title is None:
            return None
        self.calls.append(title)
        if title == "Inginer defect":
            raise RuntimeError("boom")
        return "Software Engineer"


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


async def _seed_job(
    session: AsyncSession,
    *,
    fingerprint: str,
    title: str,
    source_id: UUID,
    company_id: UUID,
    title_translated: str | None = None,
) -> Job:
    job = Job(
        fingerprint=fingerprint,
        title=title,
        title_translated=title_translated,
        description="desc",
        location="Bucuresti",
        date_posted=datetime(2026, 8, 15, 12, 0),
        job_url=f"https://jobs.example.com/{fingerprint}",
        status=JobStatus.discovered,
        source_id=source_id,
        company_id=company_id,
    )
    session.add(job)
    await session.flush()
    return job


async def test_backfill_processes_only_null_title_translated_and_preserves_title(
    session: AsyncSession,
) -> None:
    company = Company(name="Example")
    session.add(company)
    await session.flush()

    anofm = await _seed_source(
        session,
        name="anofm",
        source_type=SourceType.public_api,
    )

    translated_job = await _seed_job(
        session,
        fingerprint="tr-1",
        title="Inginer software",
        source_id=anofm.id,
        company_id=company.id,
    )
    skipped_job = await _seed_job(
        session,
        fingerprint="tr-2",
        title="Senior Backend Engineer",
        source_id=anofm.id,
        company_id=company.id,
    )
    prefilled_job = await _seed_job(
        session,
        fingerprint="tr-3",
        title="Analist date",
        title_translated="Data Analyst",
        source_id=anofm.id,
        company_id=company.id,
    )
    await session.commit()

    backend = _FakeBackend(
        {
            "Inginer software": "Software Engineer",
            "Senior Backend Engineer": "Senior Backend Engineer",
        }
    )
    service = JobTitleTranslationService(backend=backend)

    report = await backfill_job_title_translations(
        session,
        source_name="anofm",
        translation_service=service,
    )

    assert report.processed == 2
    assert report.translated == 1
    assert report.skipped == 1
    assert report.failed == 0

    refreshed_translated = await session.get(Job, translated_job.id)
    refreshed_skipped = await session.get(Job, skipped_job.id)
    refreshed_prefilled = await session.get(Job, prefilled_job.id)

    assert refreshed_translated is not None
    assert refreshed_translated.title == "Inginer software"
    assert refreshed_translated.title_translated == "Software Engineer"

    assert refreshed_skipped is not None
    assert refreshed_skipped.title == "Senior Backend Engineer"
    assert refreshed_skipped.title_translated is None

    assert refreshed_prefilled is not None
    assert refreshed_prefilled.title == "Analist date"
    assert refreshed_prefilled.title_translated == "Data Analyst"


async def test_backfill_no_limit_processes_multiple_batches_until_exhausted(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(backfill_module, "TRANSLATION_BATCH_SIZE", 2)

    company = Company(name="Batch Company")
    session.add(company)
    await session.flush()

    anofm = await _seed_source(
        session,
        name="anofm",
        source_type=SourceType.public_api,
    )

    for index in range(5):
        await _seed_job(
            session,
            fingerprint=f"batch-{index}",
            title=f"Inginer software {index}",
            source_id=anofm.id,
            company_id=company.id,
        )
    await session.commit()

    mapping = {
        f"Inginer software {index}": f"Software Engineer {index}" for index in range(5)
    }
    backend = _FakeBackend(mapping)
    service = JobTitleTranslationService(backend=backend)

    report = await backfill_job_title_translations(
        session,
        source_name="anofm",
        translation_service=service,
    )

    assert report.processed == 5
    assert report.translated == 5
    assert report.skipped == 0
    assert report.failed == 0
    assert len(backend.calls) == 5

    remaining_null = await session.scalar(
        sa.select(sa.func.count())
        .select_from(Job)
        .where(Job.title_translated.is_(None))
    )
    assert remaining_null == 0


async def test_backfill_supports_source_filter_and_limit(session: AsyncSession) -> None:
    company = Company(name="Example")
    session.add(company)
    await session.flush()

    anofm = await _seed_source(
        session,
        name="anofm",
        source_type=SourceType.public_api,
    )
    jooble = await _seed_source(
        session,
        name="jooble",
        source_type=SourceType.public_api,
    )

    first = await _seed_job(
        session,
        fingerprint="limit-1",
        title="Inginer software",
        source_id=anofm.id,
        company_id=company.id,
    )
    second = await _seed_job(
        session,
        fingerprint="limit-2",
        title="Programator",
        source_id=anofm.id,
        company_id=company.id,
    )
    other_source = await _seed_job(
        session,
        fingerprint="limit-3",
        title="Dezvoltator",
        source_id=jooble.id,
        company_id=company.id,
    )
    await session.commit()

    backend = _FakeBackend(
        {
            "Inginer software": "Software Engineer",
            "Programator": "Programmer",
            "Dezvoltator": "Developer",
        }
    )
    service = JobTitleTranslationService(backend=backend)

    report = await backfill_job_title_translations(
        session,
        source_name="anofm",
        limit=1,
        translation_service=service,
    )

    assert report.processed == 1
    assert report.translated == 1
    assert report.skipped == 0
    assert report.failed == 0

    refreshed_first = await session.get(Job, first.id)
    refreshed_second = await session.get(Job, second.id)
    refreshed_other = await session.get(Job, other_source.id)

    assert refreshed_first is not None
    assert refreshed_first.title_translated == "Software Engineer"

    assert refreshed_second is not None
    assert refreshed_second.title_translated is None

    assert refreshed_other is not None
    assert refreshed_other.title_translated is None


async def test_backfill_limit_stops_after_requested_maximum(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(backfill_module, "TRANSLATION_BATCH_SIZE", 2)

    company = Company(name="Limit Company")
    session.add(company)
    await session.flush()

    anofm = await _seed_source(
        session,
        name="anofm",
        source_type=SourceType.public_api,
    )

    for index in range(5):
        await _seed_job(
            session,
            fingerprint=f"max-{index}",
            title=f"Programator {index}",
            source_id=anofm.id,
            company_id=company.id,
        )
    await session.commit()

    backend = _FakeBackend(
        {f"Programator {index}": f"Programmer {index}" for index in range(5)}
    )
    service = JobTitleTranslationService(backend=backend)

    report = await backfill_job_title_translations(
        session,
        source_name="anofm",
        limit=3,
        translation_service=service,
    )

    assert report.processed == 3
    assert report.translated == 3
    assert report.skipped == 0
    assert report.failed == 0
    assert len(backend.calls) == 3

    translated_count = await session.scalar(
        sa.select(sa.func.count())
        .select_from(Job)
        .where(Job.title_translated.is_not(None))
    )
    assert translated_count == 3

    still_pending = await session.scalar(
        sa.select(sa.func.count())
        .select_from(Job)
        .where(Job.title_translated.is_(None))
    )
    assert still_pending == 2


async def test_backfill_translation_failure_continues(session: AsyncSession) -> None:
    company = Company(name="Example")
    session.add(company)
    await session.flush()

    anofm = await _seed_source(
        session,
        name="anofm",
        source_type=SourceType.public_api,
    )

    failing = await _seed_job(
        session,
        fingerprint="fail-1",
        title="Inginer defect",
        source_id=anofm.id,
        company_id=company.id,
    )
    succeeding = await _seed_job(
        session,
        fingerprint="fail-2",
        title="Inginer software",
        source_id=anofm.id,
        company_id=company.id,
    )
    await session.commit()

    service = _RaisingService()

    report = await backfill_job_title_translations(
        session,
        source_name="anofm",
        translation_service=service,  # type: ignore[arg-type]
    )

    assert report.processed == 2
    assert report.translated == 1
    assert report.skipped == 0
    assert report.failed == 1

    refreshed_failing = await session.get(Job, failing.id)
    refreshed_succeeding = await session.get(Job, succeeding.id)

    assert refreshed_failing is not None
    assert refreshed_failing.title_translated is None
    assert refreshed_failing.title == "Inginer defect"

    assert refreshed_succeeding is not None
    assert refreshed_succeeding.title_translated == "Software Engineer"
    assert refreshed_succeeding.title == "Inginer software"


async def test_backfill_rejects_invalid_limit(session: AsyncSession) -> None:
    with pytest.raises(ValueError):
        await backfill_job_title_translations(session, limit=0)


async def test_backfill_disabled_translation_results_in_skipped(
    session: AsyncSession,
) -> None:
    company = Company(name="Example")
    session.add(company)
    await session.flush()

    anofm = await _seed_source(
        session,
        name="anofm",
        source_type=SourceType.public_api,
    )

    target = await _seed_job(
        session,
        fingerprint="noop-1",
        title="Inginer software",
        source_id=anofm.id,
        company_id=company.id,
    )
    await session.commit()

    backend = _FakeBackend({"Inginer software": None})
    service = JobTitleTranslationService(backend=backend)

    report = await backfill_job_title_translations(
        session,
        source_name="anofm",
        translation_service=service,
    )

    assert report.processed == 1
    assert report.translated == 0
    assert report.skipped == 1
    assert report.failed == 0

    refreshed = await session.get(Job, target.id)
    assert refreshed is not None
    assert refreshed.title == "Inginer software"
    assert refreshed.title_translated is None

    remaining_null = await session.scalar(
        sa.select(sa.func.count())
        .select_from(Job)
        .where(Job.title_translated.is_(None))
    )
    assert remaining_null == 1
