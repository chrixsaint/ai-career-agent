"""Pydantic data contracts for the Job Collection normalization boundary."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class SourceType(str, Enum):
    """Supported source categories for provider-agnostic collection."""

    PUBLIC_API = "public_api"
    CAREER_PAGE = "career_page"
    WEB_SCRAPER = "web_scraper"


class EmploymentType(str, Enum):
    """Normalized job contract type."""

    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    OTHER = "other"


class ExperienceLevel(str, Enum):
    """Normalized experience seniority level."""

    ENTRY = "entry"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    EXECUTIVE = "executive"


class RawJobSource(BaseModel):
    """Provider metadata attached to each normalized job capture."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    name: str = Field(min_length=1)
    type: SourceType
    provider_job_id: str | None = None
    base_url: HttpUrl | None = None
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("collected_at")
    @classmethod
    def ensure_timezone_aware_collected_at(cls, value: datetime) -> datetime:
        """Require timezone-aware timestamps to preserve UTC-safe processing."""
        if value.tzinfo is None:
            raise ValueError("collected_at must be timezone-aware")
        return value


class RawJobCapture(BaseModel):
    """Provider-independent normalized payload used by downstream processing."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    source: RawJobSource
    title: str = Field(min_length=1)
    company_name: str = Field(min_length=1)
    job_url: HttpUrl
    location: str | None = None
    description: str | None = None
    employment_type: EmploymentType | None = None
    experience_level: ExperienceLevel | None = None
    remote_status: bool | None = None
    salary_text: str | None = None
    date_posted: datetime | None = None
    deadline: datetime | None = None
    tags: list[str] = Field(default_factory=list)
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("date_posted", "deadline")
    @classmethod
    def ensure_optional_datetimes_are_timezone_aware(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        """Require timezone-aware optional datetimes when provided."""
        if value is not None and value.tzinfo is None:
            raise ValueError("datetime values must be timezone-aware")
        return value
