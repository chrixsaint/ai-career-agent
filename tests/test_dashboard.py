from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    MetaData,
    Numeric,
    String,
    Table,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.database.session import get_session
from app.main import app


@pytest.fixture
async def dashboard_session_factory() -> AsyncGenerator[
    async_sessionmaker[AsyncSession], None
]:
    """Create a per-test in-memory schema mirroring dashboard tables."""
    metadata = MetaData()

    Table(
        "job",
        metadata,
        Column("id", String, primary_key=True),
        Column("status", String, nullable=False),
    )
    Table(
        "career_profile",
        metadata,
        Column("id", String, primary_key=True),
        Column("name", String, nullable=False),
    )
    Table(
        "job_recommendation",
        metadata,
        Column("job_id", String, ForeignKey("job.id"), primary_key=True),
        Column("score", Numeric(10, 4)),
        Column("date_generated", DateTime),
    )
    Table(
        "career_profile_job_link",
        metadata,
        Column("job_id", String, ForeignKey("job.id"), primary_key=True),
        Column(
            "profile_id",
            String,
            ForeignKey("career_profile.id"),
            primary_key=True,
        ),
    )

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    yield factory
    await engine.dispose()


@pytest.mark.anyio
async def test_dashboard_endpoint_success(
    dashboard_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """The dashboard summary endpoint should return deterministic aggregate metrics."""
    profile_one_id = str(uuid4())
    profile_two_id = str(uuid4())
    job_one_id = str(uuid4())
    job_two_id = str(uuid4())
    job_three_id = str(uuid4())
    job_four_id = str(uuid4())

    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        async with dashboard_session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    try:
        async with dashboard_session_factory() as session:
            for row in [
                {"id": job_one_id, "status": "discovered"},
                {"id": job_two_id, "status": "saved"},
                {"id": job_three_id, "status": "applied"},
                {"id": job_four_id, "status": "discovered"},
            ]:
                await session.execute(
                    text("INSERT INTO job (id, status) VALUES (:id, :status)"),
                    row,
                )

            for row in [
                {"id": profile_one_id, "name": "Backend Engineer"},
                {"id": profile_two_id, "name": "Data Analyst"},
            ]:
                await session.execute(
                    text("INSERT INTO career_profile (id, name) VALUES (:id, :name)"),
                    row,
                )

            for row in [
                {
                    "job_id": job_one_id,
                    "score": 0.8,
                    "date_generated": datetime.utcnow(),
                },
                {
                    "job_id": job_two_id,
                    "score": 0.9,
                    "date_generated": datetime.utcnow(),
                },
                {
                    "job_id": job_three_id,
                    "score": 0.7,
                    "date_generated": datetime.utcnow(),
                },
                {
                    "job_id": job_four_id,
                    "score": 0.6,
                    "date_generated": datetime.utcnow(),
                },
            ]:
                await session.execute(
                    text(
                        "INSERT INTO job_recommendation "
                        "(job_id, score, date_generated) "
                        "VALUES (:job_id, :score, :date_generated)"
                    ),
                    row,
                )

            for row in [
                {"job_id": job_one_id, "profile_id": profile_one_id},
                {"job_id": job_two_id, "profile_id": profile_one_id},
                {"job_id": job_three_id, "profile_id": profile_two_id},
                {"job_id": job_four_id, "profile_id": profile_one_id},
            ]:
                await session.execute(
                    text(
                        "INSERT INTO career_profile_job_link (job_id, profile_id) "
                        "VALUES (:job_id, :profile_id)"
                    ),
                    row,
                )
            await session.commit()

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/dashboard/summary")

        assert response.status_code == 200
        assert response.json() == {
            "total_discovered_jobs": 2,
            "total_recommendations": 4,
            "recommendations_by_status": [
                {"status": "applied", "count": 1},
                {"status": "discovered", "count": 2},
                {"status": "saved", "count": 1},
            ],
            "recommendations_by_profile": [
                {
                    "profile_id": profile_one_id,
                    "profile_name": "Backend Engineer",
                    "recommendations_count": 3,
                    "average_relevance_score": 0.7666666666666667,
                },
                {
                    "profile_id": profile_two_id,
                    "profile_name": "Data Analyst",
                    "recommendations_count": 1,
                    "average_relevance_score": 0.7,
                },
            ],
        }
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_dashboard_empty_state(
    dashboard_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Empty datasets should return zero counts and safe empty collections."""

    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        async with dashboard_session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/api/v1/dashboard/summary")

        assert response.status_code == 200
        assert response.json() == {
            "total_discovered_jobs": 0,
            "total_recommendations": 0,
            "recommendations_by_status": [],
            "recommendations_by_profile": [],
        }
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_swagger_documentation_registration(
    dashboard_session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """The dashboard summary route must be exposed in the OpenAPI contract."""

    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        async with dashboard_session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.get("/openapi.json")

        assert response.status_code == 200
        payload = response.json()
        assert "/api/v1/dashboard/summary" in payload["paths"]
        assert payload["paths"]["/api/v1/dashboard/summary"]["get"]["tags"] == [
            "dashboard"
        ]
    finally:
        app.dependency_overrides.clear()
