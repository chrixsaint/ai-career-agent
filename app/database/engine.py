"""Async database engine configuration."""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings


def _get_database_url() -> str:
    """Resolve and validate the PostgreSQL async connection URL."""
    settings = get_settings()
    database_url = settings.database_url

    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is required for database engine initialization."
        )

    if not database_url.startswith("postgresql+asyncpg://"):
        raise RuntimeError(
            "DATABASE_URL must use the postgresql+asyncpg:// scheme for async access."
        )

    return database_url


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Return the singleton AsyncEngine instance for the application."""
    return create_async_engine(
        _get_database_url(),
        pool_pre_ping=True,
    )
