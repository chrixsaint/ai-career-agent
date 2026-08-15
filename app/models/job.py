"""Job persistence model."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import relationship
from sqlmodel import Field, Relationship

from .base import IDMixin, TimestampMixin

if TYPE_CHECKING:
    from .company import Company
    from .job_source import JobSource


class JobStatus(str, Enum):
    """Possible lifecycle states for a job posting."""

    discovered = "discovered"
    saved = "saved"
    applied = "applied"
    rejected = "rejected"
    expired = "expired"


class EmploymentType(str, Enum):
    """Supported employment arrangements."""

    full_time = "full_time"
    part_time = "part_time"
    contract = "contract"
    internship = "internship"
    other = "other"


class ExperienceLevel(str, Enum):
    """Common experience levels for a job posting."""

    entry = "entry"
    mid = "mid"
    senior = "senior"
    lead = "lead"
    executive = "executive"


class Job(IDMixin, TimestampMixin, table=True):
    """Discovered job opportunity."""

    __tablename__ = "job"
    __table_args__ = (Index("ix_job_fingerprint", "fingerprint", unique=True),)

    fingerprint: str = Field(nullable=False, sa_type=Text)
    title: str | None = Field(default=None, nullable=True, sa_type=Text)
    title_translated: str | None = Field(default=None, nullable=True, sa_type=Text)
    description: str | None = Field(default=None, nullable=True, sa_type=Text)
    location: str | None = Field(default=None, nullable=True, sa_type=Text)
    remote_status: bool | None = Field(default=None, nullable=True)
    salary: str | None = Field(default=None, nullable=True, sa_type=Text)
    date_posted: datetime | None = Field(default=None, nullable=True)
    deadline: datetime | None = Field(default=None, nullable=True)
    job_url: str = Field(nullable=False, sa_type=Text)
    status: JobStatus = Field(
        default=JobStatus.discovered,
        sa_column=sa.Column(
            postgresql.ENUM(JobStatus, name="job_status", create_type=False),
            nullable=False,
            default=JobStatus.discovered,
        ),
    )
    employment_type: EmploymentType | None = Field(
        default=None,
        sa_column=sa.Column(
            postgresql.ENUM(
                EmploymentType,
                name="employment_type",
                create_type=False,
            ),
            nullable=True,
        ),
    )
    experience_level: ExperienceLevel | None = Field(
        default=None,
        sa_column=sa.Column(
            postgresql.ENUM(
                ExperienceLevel,
                name="experience_level",
                create_type=False,
            ),
            nullable=True,
        ),
    )
    company_id: UUID | None = Field(
        default=None,
        nullable=True,
        sa_column_args=[ForeignKey("company.id", ondelete="RESTRICT")],
    )
    source_id: UUID | None = Field(
        default=None,
        nullable=True,
        sa_column_args=[ForeignKey("job_source.id", ondelete="RESTRICT")],
    )

    company: Company | None = Relationship(
        sa_relationship=relationship(
            "Company",
            back_populates="jobs",
            lazy="selectin",
        )
    )
    source: JobSource | None = Relationship(
        sa_relationship=relationship(
            "JobSource",
            back_populates="jobs",
            lazy="selectin",
        )
    )
