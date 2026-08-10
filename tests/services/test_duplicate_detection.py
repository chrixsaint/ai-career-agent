from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from app.services.collection.models import RawJobCapture, RawJobSource, SourceType
from app.services.processing.duplicate_detection import DuplicateDetectionService


def _build_job(
    *,
    title: str,
    company_name: str,
    location: str,
    job_url: str,
    source_name: str = "mock-source",
) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name=source_name,
            type=SourceType.PUBLIC_API,
            collected_at=datetime.now(timezone.utc),
        ),
        title=title,
        company_name=company_name,
        job_url=job_url,
        location=location,
    )


def test_duplicate_detection_retains_single_copy_of_identical_opportunity() -> None:
    service = DuplicateDetectionService()
    jobs = [
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/backend-engineer-1",
        ),
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/backend-engineer-2",
        ),
    ]

    result = service.filter_duplicates(jobs)

    assert len(result) == 1
    assert result[0].title == "Backend Engineer"


def test_duplicate_detection_retains_unique_opportunities() -> None:
    service = DuplicateDetectionService()
    jobs = [
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/backend-engineer",
        ),
        _build_job(
            title="Data Scientist",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/data-scientist",
        ),
    ]

    result = service.filter_duplicates(jobs)

    assert len(result) == 2
    assert [job.title for job in result] == ["Backend Engineer", "Data Scientist"]


def test_duplicate_detection_deduplicates_across_sources() -> None:
    service = DuplicateDetectionService()
    jobs = [
        _build_job(
            title="Platform Engineer",
            company_name="Example Labs",
            location="Berlin",
            job_url="https://jobs.example.com/source-a",
            source_name="greenhouse",
        ),
        _build_job(
            title="Platform Engineer",
            company_name="Example Labs",
            location="Berlin",
            job_url="https://jobs.example.com/source-b",
            source_name="jooble",
        ),
        _build_job(
            title="Research Engineer",
            company_name="Example Labs",
            location="Berlin",
            job_url="https://jobs.example.com/research",
        ),
    ]

    result = service.filter_duplicates(jobs)

    assert len(result) == 2
    assert [job.title for job in result] == ["Platform Engineer", "Research Engineer"]


def test_duplicate_detection_preserves_non_duplicates() -> None:
    service = DuplicateDetectionService()
    jobs = [
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/backend-engineer",
        ),
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Bucharest",
            job_url="https://jobs.example.com/backend-engineer-bucharest",
        ),
    ]

    result = service.filter_duplicates(jobs)

    assert len(result) == 2


def test_fingerprint_generation_uses_approved_contract() -> None:
    service = DuplicateDetectionService()
    job = _build_job(
        title="Backend Engineer",
        company_name="Example Labs",
        location="Remote",
        job_url="https://jobs.example.com/one",
    )

    expected = hashlib.sha256(b"backend engineer\x00example labs\x00remote").hexdigest()
    assert service.fingerprint(job) == expected


def test_fingerprint_is_case_insensitive_and_ignores_job_url() -> None:
    service = DuplicateDetectionService()
    upper_case_job = _build_job(
        title="BACKEND ENGINEER",
        company_name="EXAMPLE LABS",
        location="REMOTE",
        job_url="https://jobs.example.com/one",
    )
    lower_case_job = _build_job(
        title="backend engineer",
        company_name="example labs",
        location="remote",
        job_url="https://jobs.example.com/two",
    )

    assert service.fingerprint(upper_case_job) == service.fingerprint(lower_case_job)


def test_duplicate_detection_is_repeatable_for_identical_input() -> None:
    service = DuplicateDetectionService()
    jobs = [
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/backend-engineer",
        ),
        _build_job(
            title="Backend Engineer",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/backend-engineer-duplicate",
        ),
        _build_job(
            title="Data Scientist",
            company_name="Example Labs",
            location="Remote",
            job_url="https://jobs.example.com/data-scientist",
        ),
    ]

    first_pass = service.filter_duplicates(jobs)
    second_pass = service.filter_duplicates(list(jobs))

    assert [job.title for job in first_pass] == ["Backend Engineer", "Data Scientist"]
    assert [job.title for job in second_pass] == ["Backend Engineer", "Data Scientist"]
