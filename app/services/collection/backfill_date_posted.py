"""Maintenance operation for historical Greenhouse date_posted backfill."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job, JobSource
from app.models.job_source import SourceType
from app.services.collection.exceptions import CollectionConfigurationError
from app.services.collection.factory import CollectorFactory
from app.services.collection.providers.greenhouse import GreenhouseCollector


@dataclass(frozen=True)
class GreenhouseDatePostedBackfillReport:
    """Counters emitted by the strict fill-only Greenhouse backfill operation."""

    candidates: int
    matched: int
    updated: int
    skipped_missing_api_record: int
    skipped_missing_first_published: int
    skipped_invalid_first_published: int
    skipped_unparsable_url: int


def extract_gh_jid(job_url: str) -> str | None:
    """Extract the Greenhouse job identifier from a job URL query parameter."""
    try:
        parsed = urlparse(job_url)
    except ValueError:
        return None

    values = parse_qs(parsed.query).get("gh_jid", [])
    if not values:
        return None

    gh_jid = values[0].strip()
    return gh_jid if gh_jid.isdigit() else None


def _normalize_datetime(value: datetime | None) -> datetime | None:
    """Normalize timezone-aware timestamps to naive UTC for persistence."""
    if value is None:
        return None
    if value.tzinfo is None:
        return None
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def _extract_gh_jid_from_raw_record(raw_record: dict[str, object]) -> str | None:
    absolute_url = raw_record.get("absolute_url")
    if isinstance(absolute_url, str):
        extracted = extract_gh_jid(absolute_url)
        if extracted is not None:
            return extracted

    record_id = raw_record.get("id")
    if isinstance(record_id, int):
        return str(record_id)
    if isinstance(record_id, str) and record_id.strip().isdigit():
        return record_id.strip()

    return None


async def backfill_greenhouse_date_posted(
    session: AsyncSession,
    source_ids: list[UUID] | None = None,
) -> GreenhouseDatePostedBackfillReport:
    """Fill missing Job.date_posted from Greenhouse first_published using gh_jid."""
    factory = CollectorFactory()

    source_stmt = sa.select(JobSource).where(
        JobSource.name == "greenhouse",
        JobSource.type == SourceType.career_page,
    )
    if source_ids:
        source_stmt = source_stmt.where(JobSource.id.in_(source_ids))

    greenhouse_sources = list((await session.execute(source_stmt)).scalars().all())

    candidates = 0
    matched = 0
    updated = 0
    skipped_missing_api_record = 0
    skipped_missing_first_published = 0
    skipped_invalid_first_published = 0
    skipped_unparsable_url = 0

    manage_transaction = not session.in_transaction()

    async def _run() -> None:
        nonlocal candidates
        nonlocal matched
        nonlocal updated
        nonlocal skipped_missing_api_record
        nonlocal skipped_missing_first_published
        nonlocal skipped_invalid_first_published
        nonlocal skipped_unparsable_url

        for source in greenhouse_sources:
            collectors = factory.build_collectors(source)
            greenhouse_collectors = [
                collector
                for collector in collectors
                if isinstance(collector, GreenhouseCollector)
            ]
            if not greenhouse_collectors:
                raise CollectionConfigurationError(
                    f"No greenhouse collectors resolved for source_id={source.id}"
                )

            raw_records_by_gh_jid: dict[str, dict[str, object]] = {}
            for collector in greenhouse_collectors:
                raw_records = await collector.fetch_raw_data()
                for raw_record in raw_records:
                    gh_jid = _extract_gh_jid_from_raw_record(raw_record)
                    if gh_jid is None:
                        continue
                    # Keep first seen; duplicates are not expected for one board token.
                    raw_records_by_gh_jid.setdefault(gh_jid, raw_record)

            job_stmt = (
                sa.select(Job)
                .where(Job.source_id == source.id)
                .where(Job.date_posted.is_(None))
                .order_by(Job.created_at.asc())
            )
            source_candidates = list((await session.execute(job_stmt)).scalars().all())

            for job in source_candidates:
                candidates += 1

                gh_jid = extract_gh_jid(job.job_url)
                if gh_jid is None:
                    skipped_unparsable_url += 1
                    continue

                raw_record = raw_records_by_gh_jid.get(gh_jid)
                if raw_record is None:
                    skipped_missing_api_record += 1
                    continue

                matched += 1

                first_published = raw_record.get("first_published")
                if not isinstance(first_published, str) or not first_published.strip():
                    skipped_missing_first_published += 1
                    continue

                parsed = GreenhouseCollector._parse_datetime(first_published)
                normalized = _normalize_datetime(parsed)
                if normalized is None:
                    skipped_invalid_first_published += 1
                    continue

                # Strict fill-only: only NULL rows are selected,
                # never overwrite non-NULL.
                job.date_posted = normalized
                updated += 1

        await session.flush()

    if manage_transaction:
        async with session.begin():
            await _run()
    else:
        await _run()

    return GreenhouseDatePostedBackfillReport(
        candidates=candidates,
        matched=matched,
        updated=updated,
        skipped_missing_api_record=skipped_missing_api_record,
        skipped_missing_first_published=skipped_missing_first_published,
        skipped_invalid_first_published=skipped_invalid_first_published,
        skipped_unparsable_url=skipped_unparsable_url,
    )
