from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.job import JobStatus
from app.models.job_source import SourceType


class JobCompanyResponse(BaseModel):
    """Normalized company metadata for browse responses."""

    id: UUID = Field(..., description="Unique identifier of the company.")
    name: str = Field(..., description="Name of the company.")
    website: str | None = Field(None, description="Company website URL.")


class JobSourceResponse(BaseModel):
    """Normalized source metadata for browse responses."""

    id: UUID = Field(..., description="Unique identifier of the job source.")
    name: str = Field(..., description="Name of the job source.")
    type: SourceType = Field(..., description="Type of the job source.")


class JobBrowseItemResponse(BaseModel):
    """Compressed job browse payload with related company and source metadata."""

    id: UUID = Field(..., description="Unique identifier of the job.")
    created_at: datetime = Field(..., description="Record creation timestamp.")
    updated_at: datetime = Field(..., description="Record last modification timestamp.")
    title: str | None = Field(None, description="Title of the job opportunity.")
    description: str | None = Field(None, description="Detailed job description.")
    location: str | None = Field(None, description="Geographic location.")
    remote_status: bool | None = Field(None, description="Whether the role is remote.")
    salary: str | None = Field(None, description="Compensation details.")
    date_posted: datetime | None = Field(None, description="Timestamp of posting.")
    deadline: datetime | None = Field(
        None, description="Optional application deadline."
    )
    job_url: str = Field(..., description="Absolute URL to the original posting.")
    status: JobStatus = Field(..., description="Lifecycle status of the job.")
    company: JobCompanyResponse = Field(..., description="Related company metadata.")
    source: JobSourceResponse = Field(..., description="Source metadata.")


class JobBrowseResponse(BaseModel):
    """Paginated browse contract for job listings."""

    items: list[JobBrowseItemResponse] = Field(
        ..., description="Collection of jobs for the requested page."
    )
    total: int = Field(..., description="Total number of matching records.")
    page: int = Field(..., description="Current page number, 1-based.")
    page_size: int = Field(..., description="Items per page.")
    total_pages: int = Field(..., description="Total number of pages available.")
