"""Career profile to job link persistence model."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import ForeignKey, Index, PrimaryKeyConstraint
from sqlmodel import Field, SQLModel


class CareerProfileJobLink(SQLModel, table=True):
    """Associates a job with one or more career profiles."""

    __tablename__ = "career_profile_job_link"
    __table_args__ = (
        PrimaryKeyConstraint("profile_id", "job_id"),
        Index("ix_career_profile_job_link_profile_id", "profile_id"),
        Index("ix_career_profile_job_link_job_id", "job_id"),
    )

    profile_id: UUID = Field(
        primary_key=True,
        nullable=False,
        sa_column_args=[ForeignKey("career_profile.id", ondelete="CASCADE")],
    )
    job_id: UUID = Field(
        primary_key=True,
        nullable=False,
        sa_column_args=[ForeignKey("job.id", ondelete="CASCADE")],
    )
