"""Maintenance operation for backfilling translated job titles."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, JobSource
from app.services.translation.service import JobTitleTranslationService

TRANSLATION_BATCH_SIZE = 25


@dataclass(frozen=True)
class TitleTranslationBackfillReport:
    """Counters emitted by title translation backfill runs."""

    processed: int
    translated: int
    skipped: int
    failed: int


async def backfill_job_title_translations(
    session: AsyncSession,
    *,
    source_name: str | None = None,
    limit: int | None = None,
    translation_service: JobTitleTranslationService | None = None,
) -> TitleTranslationBackfillReport:
    """Fill Job.title_translated for rows where it is currently NULL."""
    if limit is not None and limit <= 0:
        raise ValueError("limit must be >= 1")

    service = translation_service or JobTitleTranslationService()

    processed = 0
    translated = 0
    skipped = 0
    failed = 0
    remaining = limit
    cursor_created_at: datetime | None = None
    cursor_id: UUID | None = None

    manage_transaction = not session.in_transaction()

    async def _run() -> None:
        nonlocal processed
        nonlocal translated
        nonlocal skipped
        nonlocal failed

        nonlocal remaining
        nonlocal cursor_created_at
        nonlocal cursor_id

        while True:
            if remaining is not None and remaining <= 0:
                break

            batch_limit = TRANSLATION_BATCH_SIZE
            if remaining is not None:
                batch_limit = min(batch_limit, remaining)

            stmt = sa.select(Job).where(Job.title_translated.is_(None))

            if source_name and source_name.strip():
                stmt = stmt.join(JobSource, JobSource.id == Job.source_id)
                stmt = stmt.where(
                    sa.func.lower(JobSource.name) == source_name.strip().casefold()
                )

            if cursor_created_at is not None and cursor_id is not None:
                stmt = stmt.where(
                    sa.or_(
                        Job.created_at > cursor_created_at,
                        sa.and_(
                            Job.created_at == cursor_created_at,
                            Job.id > cursor_id,
                        ),
                    )
                )

            stmt = stmt.order_by(Job.created_at.asc(), Job.id.asc()).limit(batch_limit)
            jobs = list((await session.execute(stmt)).scalars().all())
            if not jobs:
                break

            for job in jobs:
                processed += 1

                if job.title is None or not job.title.strip():
                    skipped += 1
                    continue

                try:
                    candidate = await service.translate_title(job.title)
                except Exception:
                    failed += 1
                    continue

                if candidate is None:
                    skipped += 1
                    continue

                cleaned = candidate.strip()
                if not cleaned or cleaned == job.title:
                    skipped += 1
                    continue

                job.title_translated = cleaned
                translated += 1

            last_job = jobs[-1]
            cursor_created_at = last_job.created_at
            cursor_id = last_job.id

            if remaining is not None:
                remaining -= len(jobs)

            await session.flush()

    if manage_transaction:
        async with session.begin():
            await _run()
    else:
        await _run()

    return TitleTranslationBackfillReport(
        processed=processed,
        translated=translated,
        skipped=skipped,
        failed=failed,
    )
