"""Career profile persistence model."""

from __future__ import annotations

from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from .base import IDMixin, TimestampMixin


class CareerProfile(IDMixin, TimestampMixin, table=True):
    """Career category used to classify jobs and recommendations."""

    __tablename__ = "career_profile"

    name: str = Field(sa_column_kwargs={"unique": True}, nullable=False, sa_type=Text)
    description: str | None = Field(default=None, nullable=True, sa_type=Text)
    matching_keywords: list[str] = Field(
        default_factory=list,
        nullable=False,
        sa_type=JSONB,
    )
