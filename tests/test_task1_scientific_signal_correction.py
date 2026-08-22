"""Task 1 correction: scientific/laboratory signal-detection regression matrix.

Covers the false-positive, genuine-scientific, hybrid, and requirement-level
cases identified in the approved architectural review.
"""

from __future__ import annotations

import pytest

from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile import CareerTrack
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    MatchStrength,
    build_resume_tailoring_strategy,
)


def _job_snapshot(
    *,
    role: str,
    requirements: JobRequirements | None = None,
) -> JobSnapshot:
    return JobSnapshot(
        id="job-sig",
        company="Example Co",
        job_title=role,
        source="test",
        job_url="https://example.com/jobs/sig",
        original_url="https://example.com/jobs/sig",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test vacancy.",
        requirements=requirements or JobRequirements(),
    )


_NON_SCIENTIFIC_TRACKS = {
    CareerTrack.BIOMEDICAL_ENGINEERING,
    CareerTrack.LABORATORY_BIOTECH,
}


@pytest.mark.parametrize(
    "role",
    [
        "UX Researcher",
        "User Researcher - AI Product",
        "Market Research Analyst",
        "Customer Research Specialist",
        "Research Operations Coordinator",
        "Product Researcher",
        "Business Research Analyst",
        "Operations Research Analyst",
        "Consumer Researcher",
        "Design Researcher",
        "Social Research Analyst",
        "Research Analyst - Customer Insights",
    ],
)
def test_generic_research_titles_do_not_trigger_scientific_classification(
    role: str,
) -> None:
    job = _job_snapshot(role=role)
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track not in _NON_SCIENTIFIC_TRACKS


@pytest.mark.parametrize(
    "role",
    [
        "Biomedical Research Assistant",
        "Research Assistant - Biomaterials",
        "Molecular Biology Researcher",
        "Molecular Biology Laboratory Assistant",
        "Clinical Laboratory Technician",
        "Research Scientist - PCR / Molecular Biology",
        "Biomedical Engineer",
        "Clinical Research Coordinator",
        "Laboratory Data Analyst - Genomics",
        "Biomaterials Researcher",
        "Tissue Engineering Researcher",
        "Biomedical QA Engineer",
    ],
)
def test_genuine_scientific_titles_still_trigger_scientific_classification(
    role: str,
) -> None:
    job = _job_snapshot(role=role)
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track in _NON_SCIENTIFIC_TRACKS


def test_bare_research_requirement_item_does_not_produce_lab_evidence_match() -> None:
    job = _job_snapshot(
        role="UX Researcher",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="user research", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="qualitative research", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track not in _NON_SCIENTIFIC_TRACKS
    for match in strategy.requirement_matches:
        assert not (
            match.status == MatchStrength.strong_match
            and match.category == "experience"
        )


def test_clinical_research_requirement_item_still_produces_lab_evidence_match() -> None:
    job = _job_snapshot(
        role="Research Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="clinical research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert any(
        match.status == MatchStrength.strong_match and match.category == "experience"
        for match in strategy.requirement_matches
    )


def test_laboratory_software_support_does_not_trigger_laboratory_employment() -> None:
    job = _job_snapshot(
        role="Technical Support - Laboratory Software",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="laboratory software", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track not in _NON_SCIENTIFIC_TRACKS


def test_laboratory_assistant_title_remains_scientific() -> None:
    job = _job_snapshot(role="Laboratory Assistant")
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track in _NON_SCIENTIFIC_TRACKS


def test_ai_engineer_biomedical_imaging_receives_scientific_classification() -> None:
    job = _job_snapshot(
        role="AI Engineer - Biomedical Imaging",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical imaging", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.BIOMEDICAL_ENGINEERING


def test_ux_researcher_healthcare_application_stays_non_scientific() -> None:
    job = _job_snapshot(
        role="UX Researcher - Healthcare Application",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="user research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track not in _NON_SCIENTIFIC_TRACKS


def test_product_researcher_medical_device_company_stays_non_scientific() -> None:
    job = _job_snapshot(
        role="Product Researcher - Medical Device Company",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="product research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track not in _NON_SCIENTIFIC_TRACKS


def test_laboratory_data_analyst_genomics_is_scientific() -> None:
    job = _job_snapshot(
        role="Laboratory Data Analyst - Genomics",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="genomics", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="quantitative data analysis",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track in _NON_SCIENTIFIC_TRACKS


def test_biomedical_qa_engineer_is_scientific() -> None:
    job = _job_snapshot(
        role="Biomedical QA Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="quality control", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.BIOMEDICAL_ENGINEERING


def test_research_operations_coordinator_does_not_become_biomedical() -> None:
    job = _job_snapshot(
        role="Research Operations Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="research operations", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track not in _NON_SCIENTIFIC_TRACKS


def test_existing_biomedical_engineering_role_still_works() -> None:
    job = _job_snapshot(
        role="Biomedical Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="biomaterials", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.BIOMEDICAL_ENGINEERING


def test_existing_laboratory_biotech_role_still_works() -> None:
    job = _job_snapshot(
        role="Molecular Biology Laboratory Intern",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                )
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.LABORATORY_BIOTECH


def test_completely_unfamiliar_role_still_falls_to_neutral_fallback() -> None:
    job = _job_snapshot(role="Marketing Coordinator")
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.SOFTWARE_ENGINEERING
