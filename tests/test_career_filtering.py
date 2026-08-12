from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from app.services.collection.models import RawJobCapture, RawJobSource, SourceType
from app.services.intelligence import CareerProfileConfig, CareerProfileFilteringEngine


def _source() -> RawJobSource:
    return RawJobSource(
        name="test-source",
        type=SourceType.PUBLIC_API,
        collected_at=datetime.now(timezone.utc),
    )


def _engine() -> CareerProfileFilteringEngine:
    return CareerProfileFilteringEngine(
        profiles=[
            CareerProfileConfig(
                name="Software Engineering",
                matching_keywords=(
                    "python",
                    "backend",
                    "developer",
                    "fastapi",
                    "software engineer",
                    "devops",
                    "qa",
                    "technical support",
                    "system administration",
                ),
                profile_id=uuid4(),
            ),
            CareerProfileConfig(
                name="Biomedical Engineering",
                matching_keywords=(
                    "clinical",
                    "medical device",
                    "fda",
                    "validation engineer",
                ),
                profile_id=uuid4(),
            ),
            CareerProfileConfig(
                name="Biochemistry",
                matching_keywords=(
                    "biochemistry",
                    "assay",
                    "pcr",
                    "laboratory",
                ),
                profile_id=uuid4(),
            ),
            CareerProfileConfig(
                name="Interdisciplinary / Hybrid Careers",
                matching_keywords=(
                    "interdisciplinary",
                    "hybrid",
                    "cross-functional",
                ),
                profile_id=uuid4(),
            ),
        ]
    )


def test_software_engineer_case_matches_only_software_engineering() -> None:
    engine = _engine()
    job = RawJobCapture(
        source=_source(),
        title="Python Backend Developer",
        company_name="Example Labs",
        job_url="https://jobs.example.com/1",
        description="FastAPI development for platform services",
        tags=["python", "backend"],
    )

    matches = engine.match(job)

    assert [match.profile_name for match in matches] == ["Software Engineering"]


def test_biomedical_case_matches_only_biomedical_engineering() -> None:
    engine = _engine()
    job = RawJobCapture(
        source=_source(),
        title="Clinical Validation Engineer",
        company_name="MedDevice Inc",
        job_url="https://jobs.example.com/2",
        description="FDA medical device testing and validation",
    )

    matches = engine.match(job)

    assert [match.profile_name for match in matches] == ["Biomedical Engineering"]


def test_biochemistry_case_matches_only_biochemistry() -> None:
    engine = _engine()
    job = RawJobCapture(
        source=_source(),
        title="Assay Scientist",
        company_name="Bio Labs",
        job_url="https://jobs.example.com/3",
        description="PCR laboratory biochemistry assays",
    )

    matches = engine.match(job)

    assert [match.profile_name for match in matches] == ["Biochemistry"]


def test_hybrid_case_matches_software_and_biochemistry() -> None:
    engine = _engine()
    job = RawJobCapture(
        source=_source(),
        title="Bioinformatics Software Engineer",
        company_name="Genome Systems",
        job_url="https://jobs.example.com/4",
        description="Python pipelines for genomic biochemistry analysis",
    )

    matches = engine.match(job)

    assert {match.profile_name for match in matches} == {
        "Software Engineering",
        "Biochemistry",
    }


def test_out_of_scope_case_matches_zero_profiles() -> None:
    engine = _engine()
    job = RawJobCapture(
        source=_source(),
        title="Store Associate",
        company_name="Retail Co",
        job_url="https://jobs.example.com/5",
        description="Sales and cash register duties",
    )

    matches = engine.match(job)

    assert matches == []
