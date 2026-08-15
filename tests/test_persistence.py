"""Async integration tests for core persistence constraints."""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Company,
    EmploymentType,
    ExperienceLevel,
    Job,
    JobSource,
    JobStatus,
)
from app.models.job_source import SourceType

pytestmark = pytest.mark.anyio


@pytest.mark.anyio
async def test_crud_persistence_flow(session: AsyncSession) -> None:
    """Verify standard CRUD operations of Company, JobSource, and Job."""
    company = Company(name="Test Company", industry="Tech")
    source = JobSource(name="Test Source", type=SourceType.public_api)
    session.add(company)
    session.add(source)
    await session.flush()

    job = Job(
        fingerprint="test-crud-fingerprint",
        title="Software Engineer",
        description="Write code.",
        location="Remote",
        remote_status=True,
        salary="100k",
        date_posted=sa.func.now(),
        job_url="https://example.com/test",
        status=JobStatus.discovered,
        employment_type=EmploymentType.full_time,
        experience_level=ExperienceLevel.entry,
        company_id=company.id,
        source_id=source.id,
    )
    session.add(job)
    await session.flush()

    stmt = sa.select(Job).where(Job.fingerprint == "test-crud-fingerprint")
    res = await session.execute(stmt)
    queried_job = res.scalar_one()
    assert queried_job.title == "Software Engineer"
    assert queried_job.company.name == "Test Company"
    assert queried_job.source.name == "Test Source"

    queried_job.title = "Senior Software Engineer"
    await session.flush()

    stmt = sa.select(Job).where(Job.id == queried_job.id)
    res = await session.execute(stmt)
    assert res.scalar_one().title == "Senior Software Engineer"

    await session.delete(queried_job)
    await session.flush()
    await session.delete(company)
    await session.delete(source)
    await session.flush()


@pytest.mark.anyio
async def test_duplicate_job_fingerprint_raises_integrity_error(
    session: AsyncSession,
) -> None:
    """Verify that duplicate fingerprints trigger database IntegrityError."""
    company = Company(name="Test Company")
    source = JobSource(name="Test Source", type=SourceType.public_api)
    session.add(company)
    session.add(source)
    await session.flush()

    first_job = Job(
        fingerprint="duplicate-fingerprint",
        title="Job 1",
        description="Desc",
        location="Remote",
        remote_status=True,
        salary="N/A",
        date_posted=sa.func.now(),
        job_url="https://example.com/1",
        status=JobStatus.discovered,
        company_id=company.id,
        source_id=source.id,
    )
    session.add(first_job)
    await session.flush()

    second_job = Job(
        fingerprint="duplicate-fingerprint",
        title="Job 2",
        description="Desc",
        location="Remote",
        remote_status=True,
        salary="N/A",
        date_posted=sa.func.now(),
        job_url="https://example.com/2",
        status=JobStatus.discovered,
        company_id=company.id,
        source_id=source.id,
    )
    session.add(second_job)

    with pytest.raises(IntegrityError) as exc_info:
        await session.flush()

    assert "fingerprint" in str(exc_info.value).lower()


@pytest.mark.anyio
async def test_company_deletion_with_attached_job_raises_restrict_error(
    session: AsyncSession,
) -> None:
    """Verify that Company deletion is blocked when jobs remain attached."""
    company = Company(name="Example Company")
    source = JobSource(
        name="Example Company Source",
        type=SourceType.public_api,
    )
    session.add(company)
    session.add(source)
    await session.flush()

    job = Job(
        fingerprint="restrict-company-fingerprint",
        title="Job",
        description="Desc",
        location="Remote",
        remote_status=True,
        salary="N/A",
        date_posted=sa.func.now(),
        job_url="https://example.com/3",
        status=JobStatus.discovered,
        company_id=company.id,
        source_id=source.id,
    )
    session.add(job)
    await session.flush()

    with pytest.raises(IntegrityError) as exc_info:
        await session.execute(
            sa.text("DELETE FROM company WHERE id = :company_id"),
            {"company_id": str(company.id)},
        )
        await session.flush()

    assert (
        "foreign key" in str(exc_info.value).lower()
        or "violate" in str(exc_info.value).lower()
    )


@pytest.mark.anyio
async def test_job_source_deletion_with_attached_job_raises_restrict_error(
    session: AsyncSession,
) -> None:
    """Verify that JobSource deletion is blocked when jobs remain attached."""
    company = Company(name="Example Company")
    source = JobSource(
        name="Example Source For Delete",
        type=SourceType.public_api,
    )
    session.add(company)
    session.add(source)
    await session.flush()

    job = Job(
        fingerprint="restrict-source-fingerprint",
        title="Job",
        description="Desc",
        location="Remote",
        remote_status=True,
        salary="N/A",
        date_posted=sa.func.now(),
        job_url="https://example.com/4",
        status=JobStatus.discovered,
        company_id=company.id,
        source_id=source.id,
    )
    session.add(job)
    await session.flush()

    with pytest.raises(IntegrityError) as exc_info:
        await session.execute(
            sa.text("DELETE FROM job_source WHERE id = :source_id"),
            {"source_id": str(source.id)},
        )
        await session.flush()

    assert (
        "foreign key" in str(exc_info.value).lower()
        or "violate" in str(exc_info.value).lower()
    )


@pytest.mark.anyio
async def test_job_title_translation_field_is_nullable_and_preserves_title(
    session: AsyncSession,
) -> None:
    company = Company(name="Translation Company")
    source = JobSource(name="Translation Source", type=SourceType.public_api)
    session.add(company)
    session.add(source)
    await session.flush()

    original_title = "Senior Backend Engineer"
    translated_title = "Inginer Backend Senior"

    job = Job(
        fingerprint="translation-field-fingerprint",
        title=original_title,
        title_translated=translated_title,
        description="Desc",
        location="Remote",
        remote_status=True,
        salary="N/A",
        date_posted=sa.func.now(),
        job_url="https://example.com/translation",
        status=JobStatus.discovered,
        company_id=company.id,
        source_id=source.id,
    )
    session.add(job)
    await session.flush()

    stored = await session.scalar(
        sa.select(Job).where(Job.fingerprint == "translation-field-fingerprint")
    )
    assert stored is not None
    assert stored.title == original_title
    assert stored.title_translated == translated_title

    stored.title_translated = None
    await session.flush()
    refreshed = await session.get(Job, stored.id)

    assert refreshed is not None
    assert refreshed.title == original_title
    assert refreshed.title_translated is None
