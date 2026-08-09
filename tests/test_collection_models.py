from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.services.collection.models import RawJobCapture, RawJobSource, SourceType


def test_raw_job_capture_accepts_valid_normalized_payload() -> None:
    source = RawJobSource(
        name="jooble",
        type=SourceType.PUBLIC_API,
        base_url="https://jooble.org",
        collected_at=datetime.now(timezone.utc),
    )

    job = RawJobCapture(
        source=source,
        title="Python Backend Engineer",
        company_name="Example Labs",
        job_url="https://jobs.example.com/roles/123",
        location="Bucharest, Romania",
    )

    assert job.source.name == "jooble"
    assert job.title == "Python Backend Engineer"
    assert job.raw_payload == {}
    assert job.tags == []


def test_raw_job_capture_rejects_extra_fields() -> None:
    source = RawJobSource(
        name="greenhouse",
        type=SourceType.CAREER_PAGE,
        collected_at=datetime.now(timezone.utc),
    )

    with pytest.raises(ValidationError):
        RawJobCapture(
            source=source,
            title="Platform Engineer",
            company_name="Example Inc",
            job_url="https://jobs.example.com/roles/456",
            extra_field="not-allowed",
        )


def test_raw_job_capture_requires_timezone_aware_datetimes() -> None:
    source = RawJobSource(
        name="remoteok",
        type=SourceType.PUBLIC_API,
        collected_at=datetime.now(timezone.utc),
    )

    with pytest.raises(ValidationError):
        RawJobCapture(
            source=source,
            title="Data Engineer",
            company_name="Example Corp",
            job_url="https://jobs.example.com/roles/789",
            date_posted=datetime(2026, 1, 1, 12, 0, 0),
        )


def test_raw_job_source_requires_valid_source_type_enum() -> None:
    with pytest.raises(ValidationError):
        RawJobSource(
            name="unknown",
            type="api",  # type: ignore[arg-type]
            collected_at=datetime.now(timezone.utc),
        )
