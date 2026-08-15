"""Maintenance operation for 14-day job freshness retention."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job


@dataclass(frozen=True)
class JobRetentionReport:
    """Counters emitted by the 14-day retention cleanup operation."""

    candidates: int
    deleted: int
    remaining_unknown_date: int
    cutoff_utc: datetime


def _normalize_utc_naive(value: datetime) -> datetime:
    """Normalize timestamps to naive UTC to match the current DB schema."""
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


async def delete_jobs_older_than_retention_window(
    session: AsyncSession,
    *,
    now_utc: datetime | None = None,
    retention_days: int = 14,
) -> JobRetentionReport:
    """Delete jobs with verified posting dates older than the retention cutoff."""
    reference_time = now_utc or datetime.now(timezone.utc)
    cutoff = _normalize_utc_naive(reference_time - timedelta(days=retention_days))

    manage_transaction = not session.in_transaction()

    candidates = 0
    deleted = 0
    remaining_unknown_date = 0

    async def _run() -> None:
        nonlocal candidates
        nonlocal deleted
        nonlocal remaining_unknown_date

        stale_clause = sa.and_(
            Job.date_posted.is_not(None),
            Job.date_posted < cutoff,
        )

        candidates_stmt = (
            sa.select(sa.func.count()).select_from(Job).where(stale_clause)
        )
        candidates = int((await session.execute(candidates_stmt)).scalar_one() or 0)

        delete_stmt = sa.delete(Job).where(stale_clause)
        delete_stmt = delete_stmt.execution_options(synchronize_session="fetch")
        result = await session.execute(delete_stmt)
        deleted = int(result.rowcount or 0)

        unknown_stmt = (
            sa.select(sa.func.count()).select_from(Job).where(Job.date_posted.is_(None))
        )
        remaining_unknown_date = int(
            (await session.execute(unknown_stmt)).scalar_one() or 0
        )

        await session.flush()

    if manage_transaction:
        async with session.begin():
            await _run()
    else:
        await _run()

    return JobRetentionReport(
        candidates=candidates,
        deleted=deleted,
        remaining_unknown_date=remaining_unknown_date,
        cutoff_utc=cutoff,
    )
