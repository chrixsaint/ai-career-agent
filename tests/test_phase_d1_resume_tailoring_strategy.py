from __future__ import annotations

from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile import CareerTrack
from app.services.assistance.profile_data import (
    MASTER_CANDIDATE_PROFILE,
    build_master_candidate_profile,
)
from app.services.assistance.resume_tailoring_strategy import (
    MatchStrength,
    build_resume_tailoring_strategy,
)


def _job_snapshot(
    *,
    company: str = "Example Health",
    role: str = "Backend Engineer",
    requirements: JobRequirements | None = None,
) -> JobSnapshot:
    return JobSnapshot(
        id="job-d1",
        company=company,
        job_title=role,
        source="greenhouse",
        job_url="https://example.com/jobs/d1",
        original_url="https://example.com/jobs/d1",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test job description.",
        requirements=requirements or JobRequirements(),
    )


def test_backend_strategy_uses_verified_matches_and_prioritizes_project() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="REST APIs", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="Git", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.BACKEND_SOFTWARE_ENGINEERING
    assert (
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING in strategy.secondary_tracks
        or strategy.primary_track == CareerTrack.BACKEND_SOFTWARE_ENGINEERING
    )
    assert any(item.skill.lower() == "python" for item in strategy.prioritized_skills)
    assert any(item.skill.lower() == "fastapi" for item in strategy.prioritized_skills)
    assert any(
        project.project_id == "ai_career_agent"
        for project in strategy.prioritized_projects
    )
    assert any(
        section.section_name == "projects"
        for section in strategy.resume_section_strategy.sections
    )


def test_backend_project_selection_uses_verified_ai_career_agent_evidence() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="Python",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="FastAPI",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    project = next(
        item
        for item in strategy.prioritized_projects
        if item.project_id == "ai_career_agent"
    )

    assert "ev_proj_ai_career_agent" in project.evidence_ids
    assert "Python" in project.technologies_to_emphasize
    assert "FastAPI" in project.technologies_to_emphasize


def test_docker_gap_remains_missing_and_is_not_added_to_skills() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Docker", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    docker_entries = [
        item
        for item in strategy.requirement_matches
        if item.requirement_name.lower() == "docker"
    ]
    assert docker_entries
    assert docker_entries[0].status is MatchStrength.missing
    assert not any(
        skill.skill.lower() == "docker" for skill in strategy.prioritized_skills
    )
    assert not any(
        skill.skill.lower() == "docker" for skill in strategy.secondary_skills
    )


def test_biomedical_role_prioritizes_research_and_education() -> None:
    job = _job_snapshot(
        role="Biomedical Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering", priority=RequirementPriority.REQUIRED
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
    assert any(
        item.experience_id == "ev_exp_msc_research"
        for item in strategy.prioritized_experience
    )
    assert any(
        item.company_name == "LUTH–Chevron Molecular Biology Laboratory"
        for item in strategy.prioritized_experience
    )
    luth = next(
        item
        for item in strategy.prioritized_experience
        if item.company_name == "LUTH–Chevron Molecular Biology Laboratory"
    )
    assert luth.experience_id == "ev_exp_luth"
    assert luth.evidence_ids == ["ev_exp_luth"]
    assert any(
        item.company_name == "Akim Police Clinic"
        for item in strategy.prioritized_experience
    )
    akim = next(
        item
        for item in strategy.prioritized_experience
        if item.company_name == "Akim Police Clinic"
    )
    assert akim.experience_id == "ev_exp_akim"
    assert akim.evidence_ids == ["ev_exp_akim", "ev_ach_15pct", "ev_ach_specimens"]


def test_biomedical_internship_preserves_biomedical_domain_track() -> None:
    job = _job_snapshot(
        role="Biomedical Engineering Intern",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="laboratory research",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.BIOMEDICAL_ENGINEERING
    assert any(
        item.experience_id == "ev_exp_msc_research"
        for item in strategy.prioritized_experience
    )


def test_laboratory_biotech_selects_research_luth_and_akim_deterministically() -> None:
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
    assert {item.experience_id for item in strategy.prioritized_experience} == {
        "ev_exp_msc_research",
        "ev_exp_luth",
        "ev_exp_akim",
    }


def test_customer_support_role_uses_transferable_evidence_without_fabrication() -> None:
    job = _job_snapshot(
        role="Customer Support Specialist",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="customer support", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.PREFERRED
                ),
                RequirementItem(
                    name="communication", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track in {
        CareerTrack.CUSTOMER_SUPPORT,
        CareerTrack.TECHNICAL_SUPPORT,
    }
    assert "customer support" not in {
        skill.skill.lower() for skill in strategy.prioritized_skills
    }
    assert not any(
        item.company_name.lower() == "customer support"
        for item in strategy.prioritized_experience
    )


def test_support_role_selects_actual_alx_training_evidence() -> None:
    job = _job_snapshot(
        role="SAP iXp Intern- Support Engineer Fieldglass",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="communication", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    alx = next(
        item
        for item in strategy.prioritized_experience
        if item.company_name == "ALX Africa"
    )
    assert alx.evidence_ids == [
        "ev_exp_alx",
        "ev_skill_mysql",
        "ev_cert_alx_software_engineering",
    ]
    assert alx.company_name != "Technical project work"


def test_biomedical_role_does_not_select_alx_as_experience() -> None:
    job = _job_snapshot(
        role="Biomedical Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                )
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert not any(
        item.company_name == "ALX Africa" for item in strategy.prioritized_experience
    )


def test_logistics_role_selects_logistics_operations_track() -> None:
    job = _job_snapshot(
        role="Logistics Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="coordination", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="documentation", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    assert strategy.primary_track == CareerTrack.LOGISTICS_OPERATIONS


def test_graduate_role_keeps_entry_level_positioning() -> None:
    job = _job_snapshot(
        role="Graduate Trainee",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.PREFERRED),
                RequirementItem(
                    name="teamwork", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    assert strategy.primary_track == CareerTrack.GRADUATE_INTERNSHIP
    assert strategy.summary_strategy.target_seniority in {
        "entry_level",
        "graduate",
        "internship",
    }


def test_unfamiliar_role_uses_neutral_fallback() -> None:
    job = _job_snapshot(
        role="Content Strategist",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="content strategy", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="stakeholder communication",
                    priority=RequirementPriority.PREFERRED,
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    assert strategy.primary_track == CareerTrack.SOFTWARE_ENGINEERING


def test_multitrack_job_keeps_primary_and_secondary_tracks_visible() -> None:
    job = _job_snapshot(
        role="Software + Technical Support Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="technical support", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    assert strategy.primary_track in {
        CareerTrack.BACKEND_SOFTWARE_ENGINEERING,
        CareerTrack.TECHNICAL_SUPPORT,
    }
    assert strategy.secondary_tracks


def test_strategy_is_json_serializable_and_master_profile_remains_unchanged() -> None:
    original_profile = build_master_candidate_profile()
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )

    strategy = build_resume_tailoring_strategy(job, original_profile)
    payload = strategy.model_dump(mode="json")

    assert payload["primary_track"] == "backend_software_engineering"
    assert (
        original_profile.profile_version
        == build_master_candidate_profile().profile_version
    )
    assert "Docker" not in {
        entry.requirement_name for entry in strategy.requirement_matches
    }
    assert strategy.model_validate(payload).primary_track == strategy.primary_track
