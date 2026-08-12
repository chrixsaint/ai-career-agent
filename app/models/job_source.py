"""Job source persistence model."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from sqlmodel import Field, Relationship

from .base import IDMixin, TimestampMixin

if TYPE_CHECKING:
    from .job import Job


class SourceType(str, Enum):
    """Supported categories for job collection sources."""

    public_api = "public_api"
    career_page = "career_page"
    web_scraper = "web_scraper"


class JobSource(IDMixin, TimestampMixin, table=True):
    """Source from which jobs are collected."""

    __tablename__ = "job_source"

    name: str = Field(sa_column_kwargs={"unique": True}, nullable=False, sa_type=Text)
    type: SourceType = Field(nullable=False)
    base_url: str | None = Field(default=None, nullable=True, sa_type=Text)
    collection_config: dict | None = Field(
        default=None,
        sa_type=JSONB,
        nullable=True,
    )

    jobs: list[Job] = Relationship(
        sa_relationship=relationship(
            "Job",
            back_populates="source",
            lazy="selectin",
        )
    )
