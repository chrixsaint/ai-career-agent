"""Ingestion orchestration for provider-normalized job captures."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.models import Company, Job, JobSource, JobStatus
from app.models.job_source import SourceType
from app.services.collection.models import RawJobCapture
from app.services.collection.providers.greenhouse import GreenhouseCollector
from app.services.processing.duplicate_detection import DuplicateDetectionService

logger = logging.getLogger(__name__)


def compute_fingerprint(title: str, company_name: str, location: str | None) -> str:
    """Compute a deterministic SHA-256 fingerprint for a job capture."""
    identity_string = "|".join(
        [
            title.strip().casefold(),
            company_name.strip().casefold(),
            (location or "").strip().casefold(),
        ]
    )
    return hashlib.sha256(identity_string.encode("utf-8")).hexdigest()


def _normalize_datetime(value: datetime | None) -> datetime | None:
    """Convert timezone-aware values to naive UTC for the current DB schema."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


async def _resolve_company(session: AsyncSession, company_name: str) -> Company:
    """Resolve or create a company row with case-insensitive matching."""
    normalized_name = company_name.strip()
    stmt = sa.select(Company).where(
        func.lower(Company.name) == normalized_name.casefold()
    )
    result = await session.execute(stmt)
    company = result.scalar_one_or_none()
    if company is not None:
        return company

    company = Company(name=normalized_name)
    session.add(company)
    await session.flush()
    return company


async def _resolve_source(session: AsyncSession, *, source_name: str) -> JobSource:
    """Resolve or create a source row by canonical name/type."""
    stmt = sa.select(JobSource).where(JobSource.name == source_name)
    result = await session.execute(stmt)
    source = result.scalar_one_or_none()
    if source is not None:
        return source

    source = JobSource(name=source_name, type=SourceType.career_page)
    session.add(source)
    await session.flush()
    return source


async def _persist_job(
    *,
    job: RawJobCapture,
    session: AsyncSession,
    company: Company,
    source: JobSource,
) -> bool:
    """Persist a single normalized job capture to the existing relational model."""
    fingerprint = compute_fingerprint(job.title, job.company_name, job.location)

    existing = await session.scalar(
        sa.select(Job.id).where(Job.fingerprint == fingerprint)
    )
    if existing is not None:
        return False

    record = Job(
        fingerprint=fingerprint,
        title=job.title,
        description=job.description,
        location=job.location,
        remote_status=job.remote_status,
        salary=job.salary_text,
        date_posted=_normalize_datetime(job.date_posted),
        deadline=_normalize_datetime(job.deadline),
        job_url=str(job.job_url),
        status=JobStatus.discovered,
        company_id=company.id,
        source_id=source.id,
    )

    try:
        async with session.begin_nested():
            session.add(record)
            await session.flush()
    except IntegrityError:
        logger.warning(
            "Duplicate or invalid job record skipped for %s @ %s",
            job.title,
            job.company_name,
        )
        return False

    return True


async def run_ingestion_pipeline(
    subdomain: str,
    session: AsyncSession,
) -> dict[str, int]:
    """Fetch normalized Greenhouse jobs and persist them to the SQLModel schema."""
    collector = GreenhouseCollector(board_token=subdomain)
    fetched_jobs = await collector.fetch()
    deduped_jobs = DuplicateDetectionService().filter_duplicates(fetched_jobs)

    inserted = 0

    async with session.begin():
        for raw_job in deduped_jobs:
            try:
                company = await _resolve_company(session, raw_job.company_name)
                source = await _resolve_source(
                    session,
                    source_name=collector.source_name,
                )
                persisted = await _persist_job(
                    job=raw_job,
                    session=session,
                    company=company,
                    source=source,
                )
                if persisted:
                    inserted += 1
            except (IntegrityError, ValueError, TypeError) as exc:
                logger.warning(
                    "Skipping invalid or duplicate job capture: %s @ %s (%s)",
                    raw_job.title,
                    raw_job.company_name,
                    exc,
                )
                continue

    skipped = len(fetched_jobs) - inserted
    return {"fetched": len(fetched_jobs), "inserted": inserted, "skipped": skipped}
