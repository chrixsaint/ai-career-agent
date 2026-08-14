"""Job recommendation persistence model."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, Text, UniqueConstraint
from sqlmodel import Field

from .base import IDMixin, TimestampMixin


class JobRecommendation(IDMixin, TimestampMixin, table=True):
    """Generated recommendation for a discovered job."""

    __tablename__ = "job_recommendation"
    __table_args__ = (
        UniqueConstraint(
            "job_id",
            "date_generated",
            name="uq_job_recommendation_job_date",
        ),
        Index("ix_job_recommendation_job_id", "job_id"),
        Index("ix_rec_score", "score"),
        Index("ix_job_recommendation_date_generated", "date_generated"),
    )

    job_id: UUID = Field(
        nullable=False,
        sa_column_args=[ForeignKey("job.id", ondelete="CASCADE")],
    )
    score: float = Field(nullable=False, sa_type=Numeric)
    position: int = Field(nullable=False)
    ai_explanation: str = Field(nullable=False, sa_type=Text)
    date_generated: datetime = Field(
        nullable=False,
        sa_type=DateTime(timezone=True),
    )
