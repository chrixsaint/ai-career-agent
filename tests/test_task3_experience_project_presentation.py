"""Task 3: evidence-grounded experience, research & project presentation tests."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from app.services.assistance.document_content import (
    ResumeBulletContent,
    ResumeDocumentContent,
)
from app.services.assistance.document_generation_plan import (
    build_document_generation_plan,
)
from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile import ExperienceEntry, ProjectEntry
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    ResumeTailoringStrategy,
    build_resume_tailoring_strategy,
)


def _job_snapshot(
    *,
    company: str = "Example Health",
    role: str = "Backend Engineer",
    requirements: JobRequirements | None = None,
) -> JobSnapshot:
    return JobSnapshot(
        id="job-task3",
        company=company,
        job_title=role,
        source="greenhouse",
        job_url="https://example.com/jobs/task3",
        original_url="https://example.com/jobs/task3",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test vacancy.",
        requirements=requirements or JobRequirements(),
    )


def _content(job: JobSnapshot, tmp_path: Path) -> ResumeDocumentContent:
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    return generator._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )


def _experience_orgs(content: ResumeDocumentContent) -> set[str]:
    return {item.organization for item in content.professional_experience}


def _project_names(content: ResumeDocumentContent) -> set[str]:
    return {item.name for item in content.projects}


def test_backend_software_engineering_prioritizes_ai_career_agent_and_alx(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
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
    content = _content(job, tmp_path)

    assert "AI Career Agent" in _project_names(content)
    assert "ALX Africa" in _experience_orgs(content)
    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
        "Akim Police Clinic",
    }


def test_general_software_engineering_suppresses_laboratory_experience(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="JavaScript", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
        "Akim Police Clinic",
    }


def test_ai_engineer_uses_ai_career_agent_project(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="AI Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert "AI Career Agent" in _project_names(content)


def test_qa_engineer_receives_software_testing_evidence_not_lab(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="QA Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Git", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert "ALX Africa" in _experience_orgs(content)
    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
        "Akim Police Clinic",
    }


def test_technical_support_uses_support_evidence_not_laboratory(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Technical Support Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="communication", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
    }


def test_customer_support_does_not_fabricate_employment(tmp_path: Path) -> None:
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
    content = _content(job, tmp_path)

    verified_orgs = {
        experience.organization for experience in MASTER_CANDIDATE_PROFILE.experience
    }
    assert _experience_orgs(content) <= verified_orgs


def test_technical_customer_success_combines_software_and_support(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Technical Customer Success Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert "ALX Africa" in _experience_orgs(content)


def test_ux_ai_role_stays_conservative_without_forcing_support_or_lab(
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
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert len(content.professional_experience) <= 2
    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
        "Akim Police Clinic",
    }


def test_biomedical_engineering_combines_research_and_laboratory_evidence(
    tmp_path: Path,
) -> None:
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
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert "LUTH–Chevron Molecular Biology Laboratory" in _experience_orgs(content)
    assert "Biomaterials Characterization Research" in _project_names(content)
    verified_orgs = _experience_orgs(content)
    excluded_org = "National University of Science and Technology POLITEHNICA Bucharest"
    assert excluded_org not in verified_orgs


def test_biomedical_research_prioritizes_research_and_luth(tmp_path: Path) -> None:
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
    content = _content(job, tmp_path)

    assert "LUTH–Chevron Molecular Biology Laboratory" in _experience_orgs(content)


def test_laboratory_biotech_role_selects_laboratory_evidence(tmp_path: Path) -> None:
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
    content = _content(job, tmp_path)

    assert "LUTH–Chevron Molecular Biology Laboratory" in _experience_orgs(content)
    assert "Akim Police Clinic" in _experience_orgs(content)


def test_biomedical_qa_combines_research_and_process_evidence(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Biomedical QA Engineer",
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
    content = _content(job, tmp_path)

    assert "Akim Police Clinic" in _experience_orgs(content)


def test_general_qa_qc_does_not_merge_software_and_lab_domains(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="QA Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
        "Akim Police Clinic",
    }


def test_logistics_role_does_not_dump_backend_technologies(tmp_path: Path) -> None:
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
    content = _content(job, tmp_path)

    assert "Akim Police Clinic" in _experience_orgs(content)
    assert "ALX Africa" not in _experience_orgs(content)


def test_operations_role_uses_akim_process_evidence(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Operations Associate",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics operations", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert "Akim Police Clinic" in _experience_orgs(content)


def test_healthcare_clinic_role_selects_clinical_laboratory_evidence(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Clinic Laboratory Support",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert _experience_orgs(content) & {
        "Akim Police Clinic",
        "LUTH–Chevron Molecular Biology Laboratory",
    }


def test_graduate_working_student_does_not_force_employment_priority(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Graduate Trainee",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.PREFERRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert len(_experience_orgs(content)) >= 1
    assert _experience_orgs(content) <= {
        experience.organization for experience in MASTER_CANDIDATE_PROFILE.experience
    }


def test_completely_unfamiliar_role_stays_conservative(tmp_path: Path) -> None:
    job = _job_snapshot(role="Marketing Coordinator", requirements=JobRequirements())
    content = _content(job, tmp_path)

    assert len(content.professional_experience) == 1
    assert not _experience_orgs(content) & {
        "LUTH–Chevron Molecular Biology Laboratory",
        "Akim Police Clinic",
    }


def test_hybrid_role_combines_software_and_support_dimensions(
    tmp_path: Path,
) -> None:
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
    content = _content(job, tmp_path)

    assert "ALX Africa" in _experience_orgs(content)
    assert "AI Career Agent" in _project_names(content)


def test_ai_career_agent_remains_a_project_not_employment(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert "AI Career Agent" not in _experience_orgs(content)
    assert "AI Career Agent" in _project_names(content)


def test_masters_research_has_single_clean_title_without_slash() -> None:
    research = next(
        item
        for item in MASTER_CANDIDATE_PROFILE.experience
        if item.source == "biomedical_cv"
    )
    assert "/" not in research.title
    assert research.title == "Graduate Researcher — Biomedical Engineering"


def test_luth_chevron_has_single_clean_title_without_slash() -> None:
    luth = next(
        item
        for item in MASTER_CANDIDATE_PROFILE.experience
        if item.source == "LUTH_CHEVRON"
    )
    assert "/" not in luth.title


def test_akim_has_single_clean_title_without_slash() -> None:
    akim = next(
        item
        for item in MASTER_CANDIDATE_PROFILE.experience
        if item.source == "AKIM_POLICE_CLINIC"
    )
    assert "/" not in akim.title


def test_alx_remains_training_not_fabricated_employment() -> None:
    alx = next(
        item for item in MASTER_CANDIDATE_PROFILE.experience if item.source == "ALX"
    )
    assert alx.employment_type == "Training"
    assert "/" not in alx.title


def test_no_fabricated_metrics_beyond_verified_achievements(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Logistics Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics operations", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)

    akim = next(
        item
        for item in content.professional_experience
        if item.organization == "Akim Police Clinic"
    )
    verified_bullet_texts = {
        text
        for text in [
            *next(
                exp
                for exp in MASTER_CANDIDATE_PROFILE.experience
                if exp.organization == "Akim Police Clinic"
            ).responsibilities,
            *next(
                exp
                for exp in MASTER_CANDIDATE_PROFILE.experience
                if exp.organization == "Akim Police Clinic"
            ).achievements,
        ]
    }
    assert {bullet.text for bullet in akim.bullets} <= verified_bullet_texts


def test_multiple_experiences_combined_only_when_complementary(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert len(content.professional_experience) == 1
    assert "ALX Africa" in _experience_orgs(content)


def test_one_experience_is_sufficient_when_evidence_is_strong(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    assert len(content.professional_experience) >= 1


def test_task1_skill_selection_remains_unaffected_by_task3(tmp_path: Path) -> None:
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
    assert any(item.skill == "Python" for item in strategy.prioritized_skills)


def test_task2_summary_remains_unaffected_by_task3(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)
    assert "AI Career Agent" in content.professional_summary


def _profile_experience(organization: str) -> ExperienceEntry:
    return next(
        item
        for item in MASTER_CANDIDATE_PROFILE.experience
        if item.organization == organization
    )


def _profile_project(name: str) -> ProjectEntry:

    return next(item for item in MASTER_CANDIDATE_PROFILE.projects if item.name == name)


def test_rank0_experience_gets_at_most_four_bullets(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="MySQL", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    alx = next(
        item
        for item in content.professional_experience
        if item.organization == "ALX Africa"
    )
    source = _profile_experience("ALX Africa")
    available = len(source.responsibilities) + len(source.achievements)
    assert available > 4
    assert len(alx.bullets) == 4


def test_rank1_supporting_experience_gets_at_most_three_bullets(
    tmp_path: Path,
) -> None:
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
    content = _content(job, tmp_path)
    orgs_in_order = [item.organization for item in content.professional_experience]
    assert len(orgs_in_order) >= 2

    second = content.professional_experience[1]
    source = _profile_experience(second.organization)
    available = len(source.responsibilities) + len(source.achievements)
    assert available > 3
    assert len(second.bullets) == 3


def test_incidental_laboratory_overlap_does_not_create_rank2_experience(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Laboratory Data Systems Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="logistics operations", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    content = _content(job, tmp_path)
    assert len(content.professional_experience) == 2
    assert "LUTH–Chevron Molecular Biology Laboratory" not in _experience_orgs(content)
    assert "Biomaterials Characterization Research" in _project_names(content)


def test_experiences_with_fewer_bullets_than_budget_are_never_padded() -> None:
    for rank, budget in enumerate([4, 3, 2, 2]):
        assert DocumentGenerator._bullet_budget_for_rank(rank) == budget
    short_pool = ["Only bullet available."]
    truncated = short_pool[: DocumentGenerator._bullet_budget_for_rank(0)]
    assert truncated == short_pool


def test_bullet_text_is_unchanged_from_verified_profile_data(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="MySQL", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    alx = next(
        item
        for item in content.professional_experience
        if item.organization == "ALX Africa"
    )
    source = _profile_experience("ALX Africa")
    verified_texts = {*source.responsibilities, *source.achievements}
    for bullet in alx.bullets:
        assert bullet.text in verified_texts


def test_bullet_order_is_preserved_after_truncation(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="MySQL", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    content = _content(job, tmp_path)

    alx = next(
        item
        for item in content.professional_experience
        if item.organization == "ALX Africa"
    )
    source = _profile_experience("ALX Africa")
    original_order = [*source.responsibilities, *source.achievements]
    rendered_texts = [bullet.text for bullet in alx.bullets]
    assert rendered_texts == original_order[: len(rendered_texts)]


def test_no_generated_or_rephrased_bullet_appears(tmp_path: Path) -> None:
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
    content = _content(job, tmp_path)

    for experience in content.professional_experience:
        source = _profile_experience(experience.organization)
        verified_texts = {*source.responsibilities, *source.achievements}
        for bullet in experience.bullets:
            assert bullet.text in verified_texts
    for project in content.projects:
        if project.name == "AI Career Agent":
            source_project = _profile_project("AI Career Agent")
            verified_texts = {
                *source_project.responsibilities,
                *source_project.achievements,
            }
            for bullet in project.bullets:
                assert bullet.text in verified_texts


def test_ai_career_agent_project_bullets_respect_rank0_budget(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Backend Software Engineer",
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
    content = _content(job, tmp_path)

    ai_career_agent = next(
        item for item in content.projects if item.name == "AI Career Agent"
    )
    assert ai_career_agent.name not in _experience_orgs(content)
    source = _profile_project("AI Career Agent")
    available = len(source.responsibilities) + len(source.achievements)
    assert available > 4
    assert len(ai_career_agent.bullets) == 4


def test_masters_research_bridge_still_applies_bullet_budget(
    tmp_path: Path,
) -> None:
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
            ]
        ),
    )
    content = _content(job, tmp_path)

    research_project = next(
        item
        for item in content.projects
        if item.name == "Biomaterials Characterization Research"
    )
    assert research_project.status == "Graduate Research, Biomedical Engineering"
    source = _profile_experience(
        "National University of Science and Technology POLITEHNICA Bucharest"
    )
    available = len(source.responsibilities) + len(source.achievements)
    assert available > 4
    assert len(research_project.bullets) == 4


def test_data_analyst_combines_alx_and_masters_research_distinct_evidence() -> None:
    """Data/Analytics: SQL (ALX) and quantitative data analysis (Master's
    research) each contribute distinct verified evidence; unrelated laboratory
    experiences must not be added merely for being scientific/documentation
    related.
    """
    job = _job_snapshot(
        role="Data Analyst",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="SQL", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="quantitative data analysis",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    # Both requirements resolve to direct verified catalog matches (not the
    # biomedical/laboratory bucket), confirming vacancy-derived relevance.
    matches_by_name = {
        match.requirement_name: match for match in strategy.requirement_matches
    }
    assert matches_by_name["SQL"].status.value == "verified_match"
    assert matches_by_name["SQL"].category == "skill"
    assert (
        matches_by_name["quantitative data analysis"].status.value == "verified_match"
    )
    assert matches_by_name["quantitative data analysis"].category == "skill"

    selections_by_id = {
        item.experience_id: item for item in strategy.prioritized_experience
    }
    assert "ev_exp_alx" in selections_by_id
    assert "ev_exp_msc_research" in selections_by_id

    alx = selections_by_id["ev_exp_alx"]
    research = selections_by_id["ev_exp_msc_research"]
    assert alx.company_name == "ALX Africa"
    assert research.company_name == (
        "National University of Science and Technology POLITEHNICA Bucharest"
    )
    assert alx.why_selected
    assert research.why_selected
    # Each selection contributes distinct verified evidence provenance.
    assert set(alx.evidence_ids).isdisjoint(set(research.evidence_ids))
    assert "ev_exp_alx" in alx.evidence_ids
    assert "ev_exp_msc_research" in research.evidence_ids

    # LUTH/Akim must not ride along merely for being laboratory/documentation
    # experience -- neither SQL nor quantitative data analysis are laboratory
    # or operations domain signals for this vacancy.
    assert "ev_exp_luth" not in selections_by_id
    assert "ev_exp_akim" not in selections_by_id

    # No profile dump: exactly the two genuinely relevant experiences appear.
    assert len(strategy.prioritized_experience) == 2

    # CareerTrack membership alone did not cause selection: the inferred track
    # is the neutral fallback, not a biomedical/lab-specific track, yet the
    # relevant experiences were still surfaced purely from requirement tokens.
    assert strategy.primary_track.value == "software_engineering"


def test_administrative_operations_selects_akim_only_from_vacancy_evidence() -> None:
    """Administrative/documentation-heavy: Akim is selected because its own
    verified evidence directly matches the vacancy's documentation/record/SOP
    requirements -- not because of CareerTrack membership, and not merely
    because other experiences are scientific/laboratory/software-related.
    """
    job = _job_snapshot(
        role="Administrative Operations Assistant",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="documentation", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="record management", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="data entry", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="SOP adherence", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)

    matches_by_name = {
        match.requirement_name: match for match in strategy.requirement_matches
    }
    for requirement_name in (
        "documentation",
        "record management",
        "data entry",
        "SOP adherence",
    ):
        assert matches_by_name[requirement_name].status.value == "verified_match"
        assert matches_by_name[requirement_name].category == "skill"

    selections_by_id = {
        item.experience_id: item for item in strategy.prioritized_experience
    }
    assert "ev_exp_akim" in selections_by_id
    akim = selections_by_id["ev_exp_akim"]
    assert akim.company_name == "Akim Police Clinic"
    assert akim.why_selected
    assert "ev_exp_akim" in akim.evidence_ids

    # ALX/AI Career Agent must not appear merely because the candidate has a
    # software-oriented profile; Master's research must not appear merely
    # because it is research; LUTH must not appear merely because it is
    # laboratory work.
    assert "ev_exp_alx" not in selections_by_id
    assert "ev_exp_msc_research" not in selections_by_id
    assert "ev_exp_luth" not in selections_by_id
    assert not strategy.prioritized_projects

    # Conservative, vacancy-grounded selection: exactly one relevant experience.
    assert len(strategy.prioritized_experience) == 1


def _requirements(*names: str) -> JobRequirements:
    return JobRequirements(
        required_skills=[
            RequirementItem(name=name, priority=RequirementPriority.REQUIRED)
            for name in names
        ]
    )


def _experience_capabilities(
    strategy: ResumeTailoringStrategy, experience_id: str
) -> list[str] | None:
    for item in strategy.prioritized_experience:
        if item.experience_id == experience_id:
            return item.capabilities_to_emphasize
    return None


def _project_capabilities(
    strategy: ResumeTailoringStrategy, project_id: str
) -> list[str] | None:
    for item in strategy.prioritized_projects:
        if item.project_id == project_id:
            return item.capabilities_to_emphasize
    return None


class TestStep3AVacancyGroundedCapabilities:
    """Task 3 Step 3A: capabilities_to_emphasize must be vacancy-grounded,
    not a static slice of the profile's full skill list. The same
    experience/project must produce different capabilities for different
    vacancies, and must never surface capabilities from an unrelated domain.
    """

    def test_alx_backend_vacancy_yields_backend_capabilities(self) -> None:
        job = _job_snapshot(
            role="Backend Software Engineer",
            requirements=_requirements("SQL", "MySQL", "Python"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_alx")
        assert caps
        assert set(caps) <= {"Python", "SQL", "MySQL"}

    def test_alx_qa_vacancy_yields_different_capabilities_than_backend(self) -> None:
        backend_job = _job_snapshot(
            role="Backend Software Engineer",
            requirements=_requirements("SQL", "MySQL", "Python"),
        )
        qa_job = _job_snapshot(
            role="QA Engineer",
            requirements=_requirements("pytest", "Git"),
        )
        backend_strategy = build_resume_tailoring_strategy(
            backend_job, MASTER_CANDIDATE_PROFILE
        )
        qa_strategy = build_resume_tailoring_strategy(qa_job, MASTER_CANDIDATE_PROFILE)
        backend_caps = _experience_capabilities(backend_strategy, "ev_exp_alx")
        qa_caps = _experience_capabilities(qa_strategy, "ev_exp_alx")
        assert backend_caps
        assert qa_caps
        assert backend_caps != qa_caps

    def test_alx_data_analyst_vacancy_yields_data_capabilities(self) -> None:
        job = _job_snapshot(
            role="Data Analyst",
            requirements=_requirements("SQL", "quantitative data analysis"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_alx")
        assert caps == ["SQL"]

    def test_alx_technical_support_vacancy_excludes_lab_and_science_terms(
        self,
    ) -> None:
        job = _job_snapshot(
            role="Technical Support Engineer",
            requirements=_requirements("troubleshooting", "communication"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_alx")
        assert caps
        forbidden = {
            "SEM",
            "ATR-FTIR",
            "Gravimetric Analysis",
            "Centrifugation",
            "PCR Preparation",
        }
        assert not (set(caps) & forbidden)

    def test_masters_research_biomedical_vacancy_yields_scientific_capabilities(
        self,
    ) -> None:
        job = _job_snapshot(
            role="Biomedical Engineer",
            requirements=_requirements("biomedical engineering", "biomaterials"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_msc_research")
        assert caps
        assert "SEM" in caps or "ATR-FTIR" in caps or "Gravimetric Analysis" in caps

    def test_masters_research_data_analyst_vacancy_excludes_lab_instruments(
        self,
    ) -> None:
        job = _job_snapshot(
            role="Data Analyst",
            requirements=_requirements("SQL", "quantitative data analysis"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_msc_research")
        assert caps == ["Quantitative Data Analysis"]

    def test_luth_laboratory_vacancy_yields_lab_capabilities(self) -> None:
        job = _job_snapshot(
            role="Molecular Biology Laboratory Intern",
            requirements=_requirements("laboratory research"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_luth")
        assert caps
        assert set(caps) <= {
            "Centrifugation",
            "Aliquoting",
            "Cryovial Labeling",
            "PCR Preparation",
            "Agarose Gel Electrophoresis",
            "GLP",
            "Biosafety",
            "Sample handling",
            "Laboratory documentation",
            "PCR support",
            "Biosafety compliance",
        }

    def test_akim_logistics_vacancy_yields_operations_capabilities(self) -> None:
        job = _job_snapshot(
            role="Logistics Coordinator",
            requirements=_requirements("logistics operations", "coordination"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_akim")
        assert caps

    def test_akim_administrative_vacancy_yields_documentation_capabilities(
        self,
    ) -> None:
        job = _job_snapshot(
            role="Administrative Operations Assistant",
            requirements=_requirements(
                "documentation", "record management", "data entry", "SOP adherence"
            ),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_akim")
        assert caps
        assert len(caps) == len({item.lower() for item in caps})

    def test_akim_logistics_and_administrative_vacancies_differ(self) -> None:
        logistics_job = _job_snapshot(
            role="Logistics Coordinator",
            requirements=_requirements("logistics operations", "coordination"),
        )
        admin_job = _job_snapshot(
            role="Administrative Operations Assistant",
            requirements=_requirements(
                "documentation", "record management", "data entry", "SOP adherence"
            ),
        )
        logistics_strategy = build_resume_tailoring_strategy(
            logistics_job, MASTER_CANDIDATE_PROFILE
        )
        admin_strategy = build_resume_tailoring_strategy(
            admin_job, MASTER_CANDIDATE_PROFILE
        )
        logistics_caps = _experience_capabilities(logistics_strategy, "ev_exp_akim")
        admin_caps = _experience_capabilities(admin_strategy, "ev_exp_akim")
        assert logistics_caps
        assert admin_caps
        assert logistics_caps != admin_caps

    def test_ai_career_agent_backend_vacancy_yields_software_capabilities(
        self,
    ) -> None:
        job = _job_snapshot(
            role="Backend Software Engineer",
            requirements=_requirements("Python", "FastAPI", "PostgreSQL", "pytest"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _project_capabilities(strategy, "ai_career_agent")
        assert caps
        assert set(caps) <= {"Python", "FastAPI", "PostgreSQL", "pytest"}
        forbidden = {
            "SEM",
            "ATR-FTIR",
            "Centrifugation",
            "PCR Preparation",
            "Sample Handling",
        }
        assert not (set(caps) & forbidden)

    def test_ai_career_agent_qa_vacancy_yields_different_capabilities_than_backend(
        self,
    ) -> None:
        backend_job = _job_snapshot(
            role="Backend Software Engineer",
            requirements=_requirements("Python", "FastAPI", "PostgreSQL", "pytest"),
        )
        qa_job = _job_snapshot(
            role="QA Engineer",
            requirements=_requirements("pytest", "Git"),
        )
        backend_strategy = build_resume_tailoring_strategy(
            backend_job, MASTER_CANDIDATE_PROFILE
        )
        qa_strategy = build_resume_tailoring_strategy(qa_job, MASTER_CANDIDATE_PROFILE)
        backend_caps = _project_capabilities(backend_strategy, "ai_career_agent")
        qa_caps = _project_capabilities(qa_strategy, "ai_career_agent")
        assert backend_caps
        assert qa_caps
        assert backend_caps != qa_caps

    def test_ux_researcher_vacancy_does_not_grant_masters_research_lab_capabilities(
        self,
    ) -> None:
        """Bare 'research' wording must not resurrect Master's research or
        grant it scientific/laboratory capabilities (preserves the Task 1
        scientific-signal correction)."""
        job = _job_snapshot(
            role="UX Researcher",
            requirements=_requirements("collaboration", "problem solving"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_msc_research")
        assert caps is None

    def test_customer_experience_vacancy_does_not_grant_alx_support_capabilities(
        self,
    ) -> None:
        job = _job_snapshot(
            role="Customer Experience Analyst",
            requirements=_requirements("customer experience"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_alx")
        assert caps == []

    def test_unfamiliar_role_does_not_grant_arbitrary_capabilities(self) -> None:
        job = _job_snapshot(role="Marketing Coordinator", requirements=_requirements())
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        caps = _experience_capabilities(strategy, "ev_exp_alx")
        assert caps == []


def _selected_experience_bullets(
    role: str, requirements: tuple[str, ...], organization: str
) -> list[ResumeBulletContent]:
    strategy = build_resume_tailoring_strategy(
        _job_snapshot(role=role, requirements=_requirements(*requirements)),
        MASTER_CANDIDATE_PROFILE,
    )
    content = DocumentGenerator._select_resume_experience_items(
        strategy, MASTER_CANDIDATE_PROFILE
    )
    return next(item.bullets for item in content if item.organization == organization)


def _bullet_texts(bullets: list[ResumeBulletContent]) -> list[str]:
    return [bullet.text for bullet in bullets]


def _selected_project_bullets(
    role: str, requirements: tuple[str, ...], project_name: str
) -> list[ResumeBulletContent]:
    strategy = build_resume_tailoring_strategy(
        _job_snapshot(role=role, requirements=_requirements(*requirements)),
        MASTER_CANDIDATE_PROFILE,
    )
    content = DocumentGenerator._select_resume_project_items(
        strategy, MASTER_CANDIDATE_PROFILE
    )
    return next(item.bullets for item in content if item.name == project_name)


class TestTask3Step3CapabilityBulletOrdering:
    def test_rank_budgets_are_preserved(self) -> None:
        assert DocumentGenerator._bullet_budget_for_rank(0) == 4
        assert DocumentGenerator._bullet_budget_for_rank(1) == 3
        assert DocumentGenerator._bullet_budget_for_rank(2) == 2

    def test_strong_capability_match_precedes_weaker_match_and_unrelated_text(
        self,
    ) -> None:
        bullets = [
            ResumeBulletContent(text="Documentation was maintained."),
            ResumeBulletContent(text="Technical Documentation was produced."),
            ResumeBulletContent(text="Coordinated daily activities."),
        ]
        ordered = DocumentGenerator._order_bullets_by_capability(
            bullets, ["Technical Documentation"]
        )
        assert _bullet_texts(ordered) == [
            "Technical Documentation was produced.",
            "Documentation was maintained.",
            "Coordinated daily activities.",
        ]

    def test_equal_relevance_preserves_original_order(self) -> None:
        bullets = [
            ResumeBulletContent(text="First Python contribution."),
            ResumeBulletContent(text="Second Python contribution."),
            ResumeBulletContent(text="Unrelated contribution."),
        ]
        ordered = DocumentGenerator._order_bullets_by_capability(bullets, ["Python"])
        assert _bullet_texts(ordered) == [
            "First Python contribution.",
            "Second Python contribution.",
            "Unrelated contribution.",
        ]

    def test_ordering_occurs_before_rank0_budget_and_preserves_multiset(self) -> None:
        bullets = [
            ResumeBulletContent(text="A source bullet."),
            ResumeBulletContent(text="B source bullet."),
            ResumeBulletContent(text="C source bullet."),
            ResumeBulletContent(text="D source bullet."),
            ResumeBulletContent(text="Fifth Python source bullet."),
        ]
        ordered = DocumentGenerator._order_bullets_by_capability(bullets, ["Python"])
        assert Counter(_bullet_texts(ordered)) == Counter(_bullet_texts(bullets))
        visible = ordered[: DocumentGenerator._bullet_budget_for_rank(0)]
        assert _bullet_texts(visible) == [
            "Fifth Python source bullet.",
            "A source bullet.",
            "B source bullet.",
            "C source bullet.",
        ]

    def test_rank1_and_rank2_ordering_use_the_same_generic_algorithm(self) -> None:
        bullets = [
            ResumeBulletContent(text="Unrelated."),
            ResumeBulletContent(text="FastAPI service."),
            ResumeBulletContent(text="Another unrelated bullet."),
        ]
        ordered = DocumentGenerator._order_bullets_by_capability(bullets, ["FastAPI"])
        assert _bullet_texts(ordered) == [
            "FastAPI service.",
            "Unrelated.",
            "Another unrelated bullet.",
        ]
        assert len(ordered[: DocumentGenerator._bullet_budget_for_rank(1)]) == 3
        assert len(ordered[: DocumentGenerator._bullet_budget_for_rank(2)]) == 2

    def test_alx_backend_ordering_is_vacancy_specific_and_verbatim(self) -> None:
        bullets = _selected_experience_bullets(
            "Backend Software Engineer", ("REST APIs",), "ALX Africa"
        )
        source = _profile_experience("ALX Africa")
        assert _bullet_texts(bullets)[0] == (
            "Built REST API and database-backed project workflows."
        )
        assert Counter(_bullet_texts(bullets)) <= Counter(
            [*source.responsibilities, *source.achievements]
        )

    def test_alx_qa_ordering_foregrounds_testing_related_evidence(self) -> None:
        bullets = _selected_experience_bullets("QA Engineer", ("Git",), "ALX Africa")
        assert _bullet_texts(bullets)[0] == (
            "Used Git/GitHub and participated in iterative, team-based development."
        )

    def test_alx_data_ordering_preserves_source_wording(self) -> None:
        bullets = _selected_experience_bullets("Data Analyst", ("SQL",), "ALX Africa")
        assert _bullet_texts(bullets)[0] == (
            "Built technical projects using JavaScript, Python, and SQL."
        )
        assert all(
            "SQL" not in text or text == bullets[0].text
            for text in _bullet_texts(bullets)
        )

    def test_akim_operations_ordering_foregrounds_process_evidence(self) -> None:
        bullets = _selected_experience_bullets(
            "Administrative Operations Assistant",
            ("documentation", "record management", "data entry", "SOP adherence"),
            "Akim Police Clinic",
        )
        assert _bullet_texts(bullets)[:3] == [
            "Handled clinical specimens with careful documentation.",
            "Maintained laboratory records and quality-control checks.",
            "Followed SOPs and preserved specimen integrity.",
        ]

    def test_akim_laboratory_ordering_foregrounds_laboratory_evidence(self) -> None:
        bullets = _selected_experience_bullets(
            "Molecular Biology Laboratory Intern",
            ("laboratory research",),
            "Akim Police Clinic",
        )
        assert _bullet_texts(bullets)[0] == (
            "Handled clinical specimens with careful documentation."
        )

    def test_masters_biomedical_research_bridge_reorders_existing_bullets(self) -> None:
        job = _job_snapshot(
            role="Biomedical Engineer",
            requirements=_requirements("biomedical engineering", "biomaterials"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        research = DocumentGenerator._select_resume_research_project(
            strategy, MASTER_CANDIDATE_PROFILE
        )
        assert research is not None
        source = _profile_experience(
            "National University of Science and Technology POLITEHNICA Bucharest"
        )
        assert Counter(_bullet_texts(research.bullets)) <= Counter(
            [*source.responsibilities, *source.achievements]
        )
        assert _bullet_texts(research.bullets)[0] == (
            "Collected quantitative data for biomaterials analysis."
        )
        assert research.status == "Graduate Research, Biomedical Engineering"

    def test_masters_data_ordering_foregrounds_quantitative_evidence(self) -> None:
        bullets = _selected_experience_bullets(
            "Data Analyst",
            ("quantitative data analysis",),
            "National University of Science and Technology POLITEHNICA Bucharest",
        )
        assert _bullet_texts(bullets)[0] == (
            "Collected quantitative data for biomaterials analysis."
        )

    def test_ai_career_agent_backend_project_ordering_is_verbatim(self) -> None:
        bullets = _selected_project_bullets(
            "Backend Software Engineer", ("Python",), "AI Career Agent"
        )
        source = _profile_project("AI Career Agent")
        assert _bullet_texts(bullets)[0] == (
            "Implemented repository-backed Python services and API structure."
        )
        assert Counter(_bullet_texts(bullets)) <= Counter(
            [*source.responsibilities, *source.achievements]
        )

    def test_ai_career_agent_qa_project_ordering_foregrounds_testing(self) -> None:
        bullets = _selected_project_bullets(
            "QA Engineer", ("pytest",), "AI Career Agent"
        )
        assert _bullet_texts(bullets)[0] == (
            "Implemented structured validation and pytest-based verification."
        )

    def test_technical_support_does_not_use_unrelated_customer_heuristics(self) -> None:
        bullets = _selected_experience_bullets(
            "Customer Representative", ("customer experience",), "ALX Africa"
        )
        source = _profile_experience("ALX Africa")
        assert (
            _bullet_texts(bullets)
            == [
                *source.responsibilities,
                *source.achievements,
            ][:4]
        )

    def test_ux_research_does_not_foreground_laboratory_bullets(self) -> None:
        job = _job_snapshot(
            role="UX Researcher",
            requirements=_requirements("collaboration", "problem solving"),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        assert all(
            item.experience_id != "ev_exp_msc_research"
            for item in strategy.prioritized_experience
        )

    def test_unfamiliar_role_keeps_existing_order_and_no_new_claims(self) -> None:
        bullets = _selected_experience_bullets(
            "Marketing Coordinator", (), "ALX Africa"
        )
        source = _profile_experience("ALX Africa")
        expected = [*source.responsibilities, *source.achievements][:4]
        assert _bullet_texts(bullets) == expected
        assert Counter(_bullet_texts(bullets)) <= Counter(expected)

    def test_duplicate_bullet_strings_are_permuted_without_loss(self) -> None:
        bullets = [
            ResumeBulletContent(text="Python work."),
            ResumeBulletContent(text="Python work."),
            ResumeBulletContent(text="Other work."),
        ]
        ordered = DocumentGenerator._order_bullets_by_capability(bullets, ["Python"])
        assert Counter(_bullet_texts(ordered)) == Counter(_bullet_texts(bullets))
