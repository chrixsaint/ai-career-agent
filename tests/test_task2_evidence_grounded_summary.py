"""Task 2: evidence-grounded professional summary regression tests."""

from __future__ import annotations

import re
from pathlib import Path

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
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)

_CONSERVATIVE_FALLBACK = "conservative, transferable foundation"
_YEARS_PATTERN = re.compile(r"\b\d+\+?\s*years?\b", re.IGNORECASE)
_FABRICATED_PROFICIENCY_TERMS = ["expert", "senior", "10 years", "5+ years"]
_UNSUPPORTED_TECHNOLOGIES = ["kubernetes", "docker", "aws", "react native"]


def _job_snapshot(
    *,
    company: str = "Example Health",
    role: str = "Backend Engineer",
    requirements: JobRequirements | None = None,
) -> JobSnapshot:
    return JobSnapshot(
        id="job-task2",
        company=company,
        job_title=role,
        source="greenhouse",
        job_url="https://example.com/jobs/task2",
        original_url="https://example.com/jobs/task2",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test vacancy.",
        requirements=requirements or JobRequirements(),
    )


def _summary(job: JobSnapshot) -> str:
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    return DocumentGenerator._build_summary(
        job, MASTER_CANDIDATE_PROFILE, strategy, plan
    )


def _assert_no_fabrication(summary: str) -> None:
    lowered = summary.lower()
    assert not _YEARS_PATTERN.search(summary)
    for term in _FABRICATED_PROFICIENCY_TERMS:
        assert term not in lowered
    for tech in _UNSUPPORTED_TECHNOLOGIES:
        assert tech not in lowered


def test_backend_engineer_summary_is_evidence_grounded() -> None:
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
            ]
        ),
    )
    summary = _summary(job)

    assert "Python" in summary
    assert "FastAPI" in summary
    assert "pytest" in summary.lower()
    assert "AI Career Agent" in summary
    assert "seeking junior backend roles" not in summary
    _assert_no_fabrication(summary)


def test_ai_engineer_summary_does_not_invent_ml_expertise() -> None:
    job = _job_snapshot(
        role="AI Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    summary = _summary(job)

    assert "Python" in summary
    assert "AI Career Agent" in summary
    assert "machine learning" not in summary.lower()
    assert "deep learning" not in summary.lower()
    _assert_no_fabrication(summary)


def test_qa_engineer_summary_uses_testing_evidence() -> None:
    job = _job_snapshot(
        role="QA Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Git", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    summary = _summary(job)

    assert "pytest" in summary.lower()
    _assert_no_fabrication(summary)


def test_technical_support_summary_uses_support_evidence_only() -> None:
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
    summary = _summary(job)

    assert "troubleshooting" in summary.lower()
    assert "software engineering experience" not in summary
    _assert_no_fabrication(summary)


def test_customer_support_summary_uses_transferable_evidence() -> None:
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
    summary = _summary(job)

    assert "troubleshooting" in summary.lower()
    assert "Python" not in summary
    _assert_no_fabrication(summary)


def test_technical_customer_success_combines_software_and_support_dimensions() -> None:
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
    summary = _summary(job)

    assert "AI Career Agent" in summary
    assert "troubleshooting" in summary.lower()
    _assert_no_fabrication(summary)


def test_biomedical_qa_summary_uses_scientific_evidence() -> None:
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
    summary = _summary(job)

    assert "biomaterials research" in summary.lower()
    assert "Python" not in summary
    _assert_no_fabrication(summary)


def test_logistics_operations_summary_uses_operations_evidence() -> None:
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
    summary = _summary(job)

    assert "reporting discrepancies" in summary.lower()
    assert "software engineering experience" not in summary
    _assert_no_fabrication(summary)


def test_biomedical_research_summary_uses_real_quantitative_achievement() -> None:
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
    summary = _summary(job)

    assert "7-fold" in summary
    assert "4 technical reports" in summary
    _assert_no_fabrication(summary)


def test_laboratory_role_summary_uses_scientific_evidence() -> None:
    job = _job_snapshot(
        role="Molecular Biology Laboratory Intern",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="laboratory research", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    summary = _summary(job)

    assert "biomaterials research" in summary.lower()
    _assert_no_fabrication(summary)


def test_ux_ai_role_stays_conservative_without_direct_signal() -> None:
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
    summary = _summary(job)

    assert _CONSERVATIVE_FALLBACK in summary
    assert "technical support" not in summary.lower()
    assert "support role" not in summary.lower()
    _assert_no_fabrication(summary)


def test_completely_unfamiliar_vacancy_stays_conservative() -> None:
    job = _job_snapshot(role="Marketing Coordinator", requirements=JobRequirements())
    summary = _summary(job)

    assert _CONSERVATIVE_FALLBACK in summary
    assert "Python" not in summary
    _assert_no_fabrication(summary)


def test_unsupported_technology_never_appears() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="Kubernetes", priority=RequirementPriority.REQUIRED
                ),
            ]
        ),
    )
    summary = _summary(job)

    assert "kubernetes" not in summary.lower()


def test_unsupported_achievement_never_appears_outside_its_domain() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    summary = _summary(job)

    assert "15%" not in summary
    assert "7-fold" not in summary


def test_unsupported_years_never_appear() -> None:
    for role, requirements in [
        (
            "Backend Engineer",
            JobRequirements(
                required_skills=[
                    RequirementItem(
                        name="Python", priority=RequirementPriority.REQUIRED
                    )
                ]
            ),
        ),
        ("Marketing Coordinator", JobRequirements()),
    ]:
        summary = _summary(_job_snapshot(role=role, requirements=requirements))
        assert not _YEARS_PATTERN.search(summary)


def test_fabricated_proficiency_never_appears() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    summary = _summary(job)
    _assert_no_fabrication(summary)


def test_summary_contains_evidence_sentences_not_just_skills() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    summary = _summary(job)

    assert "through the AI Career Agent project" in summary


def test_summary_does_not_reproduce_technical_skills_list_verbatim() -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    summary = _summary(job)

    assert "Python, FastAPI" not in summary
    assert summary.count(".") >= 2


def test_summary_does_not_default_to_historical_backend_track() -> None:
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
    summary = _summary(job)

    assert "software engineering" not in summary.lower()
    assert "Python" not in summary


def test_customer_experience_does_not_produce_customer_support_positioning() -> None:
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
    summary = _summary(job)

    assert _CONSERVATIVE_FALLBACK in summary
    assert "troubleshooting" not in summary.lower()


def test_summary_never_reproduces_old_problem_solving_teamwork_failure() -> None:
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
    summary = _summary(job)

    assert "Problem Solving, Teamwork" not in summary
    assert summary.strip().lower() != "problem solving, teamwork"


def test_quantitative_evidence_used_only_when_relevant() -> None:
    backend_job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED)
            ]
        ),
    )
    biomedical_job = _job_snapshot(
        role="Biomedical Research Assistant",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                )
            ]
        ),
    )
    logistics_job = _job_snapshot(
        role="Logistics Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics operations", priority=RequirementPriority.REQUIRED
                )
            ]
        ),
    )

    assert "7-fold" not in _summary(backend_job)
    assert "7-fold" in _summary(biomedical_job)
    assert "15%" not in _summary(biomedical_job)
    assert "15%" in _summary(logistics_job)


def test_hybrid_role_combines_multiple_relevant_dimensions() -> None:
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
    summary = _summary(job)

    assert "AI Career Agent" in summary
    assert "troubleshooting" in summary.lower()


def test_end_to_end_backend_resume_summary_is_evidence_grounded(
    tmp_path: Path,
) -> None:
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
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    summary_section = (
        result["resume_text"]
        .split("PROFESSIONAL SUMMARY", 1)[1]
        .split("TECHNICAL SKILLS", 1)[0]
    )

    assert "Python" in summary_section
    assert "AI Career Agent" in summary_section
    assert "seeking junior backend roles" not in summary_section
