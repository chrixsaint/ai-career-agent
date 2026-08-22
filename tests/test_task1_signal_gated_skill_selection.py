"""Task 1: signal-gated dynamic skills selection regression tests."""

from __future__ import annotations

from pathlib import Path

from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.evidence_relevance_filter import (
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
        id="job-task1",
        company=company,
        job_title=role,
        source="greenhouse",
        job_url="https://example.com/jobs/task1",
        original_url="https://example.com/jobs/task1",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test vacancy.",
        requirements=requirements or JobRequirements(),
    )


def _selected_names(job: JobSnapshot) -> set[str]:
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)
    return {item.skill for item in selection.selected_skills}


def test_known_software_role_surfaces_requested_and_adjacent_technologies() -> None:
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
    names = _selected_names(job)

    assert {"Python", "FastAPI", "PostgreSQL"}.issubset(names)
    assert len(names) > 3
    assert "SEM" not in names
    assert "Data Entry" not in names


def test_unfamiliar_role_with_zero_signal_stays_short_and_honest() -> None:
    job = _job_snapshot(role="Marketing Coordinator", requirements=JobRequirements())
    names = _selected_names(job)

    assert len(names) <= 1
    assert "Python" not in names
    assert "SEM" not in names
    assert "Data Entry" not in names


def test_ux_design_role_does_not_receive_backend_stack() -> None:
    job = _job_snapshot(
        role="Working Student - User Experience Design for AI at Customer "
        "Experience & Solutions",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="collaboration", priority=RequirementPriority.PREFERRED
                ),
                RequirementItem(
                    name="problem solving", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)
    names = {item.skill for item in selection.selected_skills}

    assert not names & {"Python", "FastAPI", "PostgreSQL", "SQL", "Git", "GitHub"}
    soft_names = {"Problem Solving", "Teamwork", "Technical Documentation"}
    assert len(names & soft_names) <= 1


def test_technical_support_role_surfaces_support_evidence_without_backend_stack() -> (
    None
):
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
    names = _selected_names(job)

    assert {"Problem Solving", "Technical Documentation"}.issubset(names)
    assert not names & {"FastAPI", "PostgreSQL", "React", "JavaScript"}


def test_customer_support_role_surfaces_transferable_evidence() -> None:
    job = _job_snapshot(
        role="Customer Support Specialist",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="customer support", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    names = _selected_names(job)

    assert "Problem Solving" in names
    assert not names & {"Python", "FastAPI", "PostgreSQL", "SEM", "Data Entry"}


def test_qa_role_surfaces_testing_evidence_without_unrequested_backend_stack() -> None:
    job = _job_snapshot(
        role="QA Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Git", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    names = _selected_names(job)

    assert {"pytest", "Git"}.issubset(names)
    assert not names & {"FastAPI", "PostgreSQL", "REST APIs"}


def test_logistics_role_surfaces_operations_evidence_without_lab_or_backend() -> None:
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
    names = _selected_names(job)

    assert {
        "Data Entry",
        "Record Management",
        "Quality Control",
        "SOP Adherence",
    }.issubset(names)
    assert not names & {"Sample Handling", "Laboratory Documentation"}
    assert not names & {"Python", "FastAPI", "PostgreSQL"}


def test_biomedical_role_surfaces_scientific_evidence_without_backend_dump() -> None:
    job = _job_snapshot(
        role="Biomedical Research Assistant",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    names = _selected_names(job)

    assert names & {
        "SEM",
        "ATR-FTIR",
        "Gravimetric Analysis",
        "Biomaterials",
        "PCR",
        "Sample Handling",
    }
    assert not names & {"Python", "FastAPI", "PostgreSQL", "Git", "pytest"}


def test_hybrid_role_keeps_both_software_and_support_evidence() -> None:
    job = _job_snapshot(
        role="Software and Technical Support Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    names = _selected_names(job)

    assert "Python" in names
    assert "Problem Solving" in names


def test_customer_experience_false_positive_does_not_trigger_support_mapping() -> None:
    job = _job_snapshot(
        role="Customer Experience Analyst",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="customer experience", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    names = _selected_names(job)

    assert not names & {
        "Problem Solving",
        "Technical Documentation",
        "Data Entry",
        "Record Management",
    }


def test_unknown_requirements_are_excluded_without_augmentation() -> None:
    job = _job_snapshot(
        role="Unfamiliar Specialist",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="unfamiliar proprietary tool",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert "unfamiliar proprietary tool" in selection.unknown_requirements
    assert not selection.selected_skills


def test_augmentation_never_dumps_full_profile_catalog() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    names = _selected_names(job)

    assert len(names) <= 6
    assert not names & {"SEM", "PCR", "Biomaterials", "Data Entry"}


def test_augmented_skills_never_invent_missing_evidence() -> None:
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
    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert "MongoDB" not in {item.skill for item in selection.selected_skills}
    assert all(item.evidence_ids for item in selection.selected_skills)


def test_soft_skills_never_dominate_technical_selection() -> None:
    job = _job_snapshot(
        role="Unfamiliar Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="problem solving", priority=RequirementPriority.PREFERRED
                ),
                RequirementItem(
                    name="collaboration", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    selection = select_candidate_evidence(job, MASTER_CANDIDATE_PROFILE, strategy)
    soft_names = {"Problem Solving", "Teamwork"}
    selected_soft = {
        item.skill for item in selection.selected_skills if item.skill in soft_names
    }

    assert len(selected_soft) <= 1


def test_end_to_end_unfamiliar_role_resume_no_longer_collapses_to_two_soft_skills(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Working Student - User Experience Design for AI at Customer "
        "Experience & Solutions",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="collaboration", priority=RequirementPriority.PREFERRED
                ),
                RequirementItem(
                    name="problem solving", priority=RequirementPriority.PREFERRED
                ),
                RequirementItem(name="Python", priority=RequirementPriority.PREFERRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    from app.services.assistance.document_generation_plan import (
        build_document_generation_plan,
    )

    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    skills_section = (
        result["resume_text"]
        .split("TECHNICAL SKILLS", 1)[1]
        .split("PROFESSIONAL EXPERIENCE", 1)[0]
    )

    assert "Python" in skills_section
    assert not ("Problem Solving" in skills_section and "Teamwork" in skills_section)
