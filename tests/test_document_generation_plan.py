from __future__ import annotations

from app.services.assistance.document_generation_plan import (
    ClaimPlan,
    DocumentType,
    KeywordPlan,
    build_document_generation_plan,
)
from app.services.assistance.job_analysis import (
    CompanyResearch,
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile import CareerTrack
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
        id="job-d2",
        company=company,
        job_title=role,
        source="greenhouse",
        job_url="https://example.com/jobs/d2",
        original_url="https://example.com/jobs/d2",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test job description.",
        requirements=requirements or JobRequirements(),
    )


def test_backend_resume_plan_builds_strategy_and_sections() -> None:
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
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.document_type == DocumentType.resume
    assert plan.resume_plan is not None
    assert plan.resume_plan.career_track == CareerTrack.BACKEND_SOFTWARE_ENGINEERING
    assert "Python" in plan.resume_plan.skills_to_emphasize
    assert any(
        section.section_name == "projects" for section in plan.resume_plan.sections
    )
    assert plan.resume_plan.claims


def test_biomedical_resume_plan_prioritizes_verified_evidence() -> None:
    job = _job_snapshot(
        role="Biomedical Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="biomaterials",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.resume_plan is not None
    assert plan.resume_plan.career_track == CareerTrack.BIOMEDICAL_ENGINEERING
    assert any(item.claim.startswith("Master's") for item in plan.resume_plan.claims)
    assert any(item.evidence_ids for item in plan.resume_plan.claims)


def test_customer_support_plan_uses_transferable_evidence_only() -> None:
    job = _job_snapshot(
        role="Customer Support Specialist",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="customer support",
                    priority=RequirementPriority.REQUIRED,
                ),
                RequirementItem(
                    name="troubleshooting",
                    priority=RequirementPriority.PREFERRED,
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.resume_plan is not None
    assert plan.resume_plan.career_track in {
        CareerTrack.CUSTOMER_SUPPORT,
        CareerTrack.TECHNICAL_SUPPORT,
    }
    assert "customer support" not in {
        skill.lower() for skill in plan.resume_plan.skills_to_emphasize
    }


def test_logistics_plan_keeps_transferable_operations_guidance() -> None:
    job = _job_snapshot(
        role="Logistics Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="documentation",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.resume_plan is not None
    assert plan.resume_plan.career_track == CareerTrack.LOGISTICS_OPERATIONS
    assert plan.resume_plan.claims


def test_graduate_plan_keeps_entry_level_positioning() -> None:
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
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.resume_plan is not None
    assert plan.resume_plan.career_track == CareerTrack.GRADUATE_INTERNSHIP
    assert plan.resume_plan.target_seniority in {
        "entry_level",
        "graduate",
        "internship",
    }


def test_cover_letter_plan_includes_company_research_when_available() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        company="Example Health",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    company = CompanyResearch(
        company_name="Example Health",
        description="Healthcare analytics platform",
        products_services=["patient analytics", "care workflows"],
        mission="Improve healthcare delivery.",
        values=["quality", "access"],
        relevant_technology=["Python", "API platforms"],
        location_context="Remote-first",
    )
    plan = build_document_generation_plan(
        job, MASTER_CANDIDATE_PROFILE, strategy, company
    )

    assert plan.cover_letter_plan is not None
    assert plan.cover_letter_plan.company_name == "Example Health"
    assert "patient analytics" in plan.cover_letter_plan.company_research_points
    assert plan.cover_letter_plan.evidence_ids


def test_claims_require_supporting_evidence() -> None:
    claim = ClaimPlan(
        claim="Approved skill claim",
        evidence_ids=["ev_skill_fastapi"],
        approved=True,
    )
    assert claim.approved is True
    assert claim.evidence_ids == ["ev_skill_fastapi"]

    try:
        ClaimPlan(claim="Bad claim", approved=True)
        raise AssertionError("ClaimPlan should reject approval without evidence")
    except ValueError:
        pass


def test_unsupported_technology_is_prohibited_in_plan() -> None:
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
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert any("unsupported technologies" in claim for claim in plan.prohibited_claims)
    assert any(
        "unsupported technologies" in claim
        for claim in plan.resume_plan.prohibited_claims
    )


def test_company_research_preservation_and_missing_company_research_is_safe() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    assert plan.company_research is None

    company = CompanyResearch(
        company_name="Example Health",
        products_services=["clinical dashboards"],
    )
    plan_with_company = build_document_generation_plan(
        job,
        MASTER_CANDIDATE_PROFILE,
        strategy,
        company,
    )
    assert plan_with_company.company_research is not None
    assert plan_with_company.company_research.company_name == "Example Health"


def test_keyword_plan_preserves_d1_strategy_and_approval_rules() -> None:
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
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.keyword_plan
    assert any(item.employer_term.lower() == "python" for item in plan.keyword_plan)
    assert any(item.evidence_ids for item in plan.keyword_plan)

    keyword = KeywordPlan(
        employer_term="FastAPI",
        normalized_term="fastapi",
        evidence_ids=["ev_skill_fastapi"],
        priority="high",
        recommended_usage="Use naturally in the summary.",
        approved=True,
    )
    assert keyword.approved is True


def test_profile_immutability_and_json_serialization_round_trip() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    original_profile = MASTER_CANDIDATE_PROFILE
    strategy = build_resume_tailoring_strategy(job, original_profile)
    plan = build_document_generation_plan(job, original_profile, strategy)

    payload = plan.model_dump(mode="json")
    assert payload["profile_version"] == original_profile.profile_version
    assert (
        plan.model_validate(payload).profile_version == original_profile.profile_version
    )
    assert original_profile.profile_version == MASTER_CANDIDATE_PROFILE.profile_version


def test_document_plan_version_metadata_is_present() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    assert plan.profile_version
    assert plan.strategy_version
    assert plan.generation_version == "d3.8"
    assert plan.generated_at is not None


def test_no_fabricated_claims_are_present() -> None:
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
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    for claim in plan.claims:
        if claim.approved:
            assert claim.evidence_ids

    assert not any(
        "customer support" in claim.claim.lower()
        for claim in plan.claims
        if claim.claim.lower() == "customer support"
    )
