"""Job source persistence model."""

from enum import Enum

import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, Relationship

from .base import IDMixin, TimestampMixin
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
    type: SourceType = Field(
        sa_column=sa.Column(
            postgresql.ENUM(SourceType, name="source_type", create_type=False),
            nullable=False,
        )
    )
    base_url: str | None = Field(default=None, nullable=True, sa_type=Text)
    collection_config: dict | None = Field(
        default=None,
        sa_type=JSONB,
        nullable=True,
    )

    jobs: list[Job] = Relationship(
        back_populates="source",
        sa_relationship_kwargs={
            "lazy": "selectin",
            "uselist": True,
        },
    )
