"""Ingestion orchestration for provider-normalized job captures."""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.models import Company, Job, JobSource, JobStatus
from app.services.collection.exceptions import CollectionError
from app.services.collection.factory import CollectorFactory
from app.services.collection.job_retention import (
    delete_jobs_older_than_retention_window,
)
from app.services.collection.models import RawJobCapture
from app.services.processing.duplicate_detection import DuplicateDetectionService

logger = logging.getLogger(__name__)

_TRIVIAL_JOB_DESCRIPTIONS = {
    "we help the world run better",
    "join our team",
    "work with us",
    "career opportunity",
}


def is_substantive_job_description(description: str | None) -> bool:
    """Return whether a job description contains meaningful vacancy content."""
    if not description or not description.strip():
        return False

    normalized = " ".join(description.split()).strip()
    if normalized.casefold() in _TRIVIAL_JOB_DESCRIPTIONS:
        return False

    words = normalized.split()
    sentences = [part for part in re.split(r"[.!?]+", normalized) if part.strip()]
    content_signals = (
        "responsibil",
        "requirement",
        "qualif",
        "experience",
        "skill",
        "technology",
        "duties",
        "support",
        "develop",
        "build",
    )
    has_content_signal = any(
        signal in normalized.casefold() for signal in content_signals
    )
    return len(words) >= 5 and (len(sentences) >= 2 or has_content_signal)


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
        sa.select(Job).where(Job.fingerprint == fingerprint)
    )
    if existing is not None:
        if not is_substantive_job_description(
            existing.description
        ) and is_substantive_job_description(job.description):
            existing.description = job.description.strip()
            await session.flush()
            return True
        return False

    record = Job(
        fingerprint=fingerprint,
        title=job.title,
        title_translated=None,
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
    session: AsyncSession,
    source_ids: list[UUID] | None = None,
) -> dict[str, int]:
    """Fetch normalized jobs from configured sources and persist them."""
    factory = CollectorFactory()
    duplicate_detector = DuplicateDetectionService()
    manage_transaction = not session.in_transaction()

    fetched = 0
    inserted = 0
    source_failures = 0
    expired_deleted = 0

    async def _process_sources() -> None:
        nonlocal fetched
        nonlocal inserted
        nonlocal source_failures
        nonlocal expired_deleted

        source_stmt = sa.select(JobSource)
        if source_ids:
            source_stmt = source_stmt.where(JobSource.id.in_(source_ids))
        source_stmt = source_stmt.order_by(JobSource.created_at.asc())

        configured_sources = list((await session.execute(source_stmt)).scalars().all())

        for source in configured_sources:
            try:
                collectors = factory.build_collectors(source)
            except CollectionError as exc:
                source_failures += 1
                logger.warning(
                    "Skipping source configuration name=%s id=%s (%s)",
                    source.name,
                    source.id,
                    exc,
                )
                continue

            for collector in collectors:
                try:
                    fetched_jobs = await collector.fetch()
                except CollectionError as exc:
                    source_failures += 1
                    logger.warning(
                        "Collector fetch failed for source name=%s id=%s (%s)",
                        source.name,
                        source.id,
                        exc,
                    )
                    continue

                fetched += len(fetched_jobs)
                deduped_jobs = duplicate_detector.filter_duplicates(fetched_jobs)

                for raw_job in deduped_jobs:
                    try:
                        company = await _resolve_company(session, raw_job.company_name)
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

        retention_report = await delete_jobs_older_than_retention_window(session)
        expired_deleted = retention_report.deleted

    if manage_transaction:
        async with session.begin():
            await _process_sources()
    else:
        await _process_sources()

    skipped = fetched - inserted
    return {
        "fetched": fetched,
        "inserted": inserted,
        "skipped": skipped,
        "source_failures": source_failures,
        "expired_deleted": expired_deleted,
    }
