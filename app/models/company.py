"""Company persistence model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Text
from sqlalchemy.orm import relationship
from sqlmodel import Field, Relationship

from .base import IDMixin, TimestampMixin

if TYPE_CHECKING:
    from .job import Job


class Company(IDMixin, TimestampMixin, table=True):
    """Organization offering jobs."""

    __tablename__ = "company"

    name: str = Field(nullable=False, sa_type=Text)
    industry: str | None = Field(default=None, nullable=True, sa_type=Text)
    website: str | None = Field(default=None, nullable=True, sa_type=Text)
    headquarters: str | None = Field(default=None, nullable=True, sa_type=Text)
    careers_url: str | None = Field(default=None, nullable=True, sa_type=Text)

    jobs: list[Job] = Relationship(
        sa_relationship=relationship(
            "Job",
            back_populates="company",
            lazy="selectin",
        )
    )
