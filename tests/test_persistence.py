"""Async integration tests for core persistence constraints."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError, ResourceClosedError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlmodel import SQLModel

from app.database.engine import get_engine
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


def _configure_test_database_url() -> None:
    """Ensure the async engine uses an asyncpg-compatible database URL."""
    database_url = os.getenv("DATABASE_URL", "")
    if database_url.startswith("postgresql://"):
        os.environ["DATABASE_URL"] = database_url.replace(
            "postgresql://", "postgresql+asyncpg://", 1
        )
    elif not database_url.startswith("postgresql+asyncpg://"):
        os.environ["DATABASE_URL"] = (
            "postgresql+asyncpg://chrixsaint:chrixsaint@localhost:5432/postgres"
        )


_configure_test_database_url()


@pytest.fixture(scope="module")
async def engine() -> AsyncGenerator[AsyncEngine, None]:
    """Create the test schema once and dispose the engine after the module."""
    get_engine.cache_clear()
    engine_instance = get_engine()
    async with engine_instance.begin() as connection:
        await connection.run_sync(SQLModel.metadata.drop_all)
        await connection.run_sync(SQLModel.metadata.create_all)
    try:
        yield engine_instance
    finally:
        await engine_instance.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """Provide a transaction-scoped session that rolls back after each test."""
    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as async_session:
        transaction = await async_session.begin()
        try:
            yield async_session
        finally:
            try:
                if transaction.is_active:
                    await transaction.rollback()
            except (ResourceClosedError, RuntimeError, AttributeError):
                pass
            await async_session.close()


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
