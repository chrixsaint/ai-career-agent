import os
from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlmodel import SQLModel

from app.database.session import get_session
from app.main import app

TEST_DATABASE_NAME = "ai_career_agent_test"
TEST_DATABASE_URL = (
    "postgresql+asyncpg://chrixsaint@/ai_career_agent_test?host=/var/run/postgresql"
)


def _require_test_database_url() -> str:
    """Require the test suite to target the dedicated PostgreSQL test database."""
    candidate = os.getenv("TEST_DATABASE_URL", TEST_DATABASE_URL).strip()
    if not candidate:
        raise RuntimeError(
            "TEST_DATABASE_URL is required and must target ai_career_agent_test; "
            "the development DATABASE_URL is not allowed for tests."
        )

    normalized = candidate
    if normalized.startswith("postgresql://"):
        normalized = normalized.replace("postgresql://", "postgresql+asyncpg://", 1)

    if "ai_career_agent_test" not in normalized:
        raise RuntimeError(
            "Test configuration must point to the dedicated PostgreSQL database "
            "ai_career_agent_test. Refusing to use the development database."
        )

    if not normalized.startswith("postgresql+asyncpg://"):
        raise RuntimeError("TEST_DATABASE_URL must use the asyncpg PostgreSQL driver.")

    return normalized


TEST_DATABASE_URL = _require_test_database_url()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL


@pytest.fixture
async def engine() -> AsyncGenerator[AsyncEngine, None]:
    """Create and dispose a dedicated async engine for the test database."""
    engine_instance = create_async_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    async with engine_instance.begin() as connection:
        await connection.run_sync(SQLModel.metadata.drop_all)
        await connection.run_sync(SQLModel.metadata.create_all)
    try:
        yield engine_instance
    finally:
        await engine_instance.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """Provide a fresh session bound to the isolated PostgreSQL test database."""
    async with engine.begin() as connection:
        await connection.run_sync(SQLModel.metadata.drop_all)
        await connection.run_sync(SQLModel.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as async_session:
        try:
            yield async_session
        finally:
            await async_session.rollback()
            await async_session.close()


@pytest.fixture
async def client(
    session: AsyncSession,
) -> AsyncGenerator[AsyncClient, None]:
    """Provide an AsyncClient bound to the isolated test session."""

    async def override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.clear()
