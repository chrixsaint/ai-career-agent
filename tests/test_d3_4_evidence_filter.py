from __future__ import annotations

from app.services.assistance.evidence_relevance_filter import (
    RelevanceCategory,
    select_candidate_evidence,
)
from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)


def _job_snapshot(
    *,
    company: str = "Example Health",
    role: str = "Backend Engineer",
    requirements: JobRequirements | None = None,
) -> JobSnapshot:
    return JobSnapshot(
        id="job-d4",
        company=company,
        job_title=role,
        source="greenhouse",
        job_url="https://example.com/jobs/d4",
        original_url="https://example.com/jobs/d4",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test vacancy.",
        requirements=requirements or JobRequirements(),
    )


def test_backend_selection_prioritizes_verified_backend_evidence() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Docker", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    skill_names = {item.skill for item in selection.selected_skills}
    assert {"Python", "FastAPI", "PostgreSQL", "pytest"}.issubset(skill_names)
    assert "Docker" not in skill_names
    assert all(item.evidence_ids for item in selection.selected_skills)


def test_backend_selection_keeps_missing_requirements_out() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Docker", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert "Docker" not in {item.skill for item in selection.selected_skills}
    assert any(
        requirement.lower() == "docker"
        for requirement in selection.excluded_requirements
    )


def test_biomedical_selection_prioritizes_biomedical_evidence() -> None:
    job = _job_snapshot(
        role="Biomedical Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert any(
        item.degree.lower().startswith("m.sc") for item in selection.selected_education
    )
    assert any(
        item.education_id == "ev_edu_msc" for item in selection.selected_education
    )


def test_transferable_support_evidence_is_explicitly_transferable() -> None:
    job = _job_snapshot(
        role="Technical Support Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="technical support", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert any(
        item.relevance == RelevanceCategory.transferable
        for item in selection.selected_experiences
    )


def test_transferable_support_requirements_select_existing_capabilities() -> None:
    job = _job_snapshot(
        role="Technical Support Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="technical support", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="communication", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    selected = {item.skill: item for item in selection.selected_skills}
    assert "Problem Solving" in selected
    assert "Technical Documentation" in selected
    assert all(item.evidence_ids for item in selected.values())
    assert all(
        item.relevance == RelevanceCategory.transferable for item in selected.values()
    )


def test_transferable_operations_requirements_select_existing_capabilities() -> None:
    job = _job_snapshot(
        role="Logistics Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics operations", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="coordination", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    selected = {item.skill: item for item in selection.selected_skills}
    assert {
        "Data Entry",
        "Record Management",
        "Quality Control",
        "SOP Adherence",
    }.issubset(selected)
    assert all(item.evidence_ids for item in selected.values())
    assert all(
        item.relevance == RelevanceCategory.transferable for item in selected.values()
    )


def test_selection_is_deterministic() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    first = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)
    second = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert first.model_dump() == second.model_dump()


def test_selected_items_keep_evidence_provenance() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert any(
        item.skill == "FastAPI" and item.evidence_ids
        for item in selection.selected_skills
    )
    assert all(item.evidence_ids for item in selection.selected_experiences)
