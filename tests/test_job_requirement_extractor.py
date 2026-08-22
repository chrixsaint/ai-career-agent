from __future__ import annotations

from app.services.assistance.domain_classifier import (
    VacancyClassificationInput,
    VerifiedDomainEvidence,
    classify_vacancy,
)
from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementPriority,
    extract_job_requirements,
)
from app.services.assistance.master_registry import ApprovedMasterDomain
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)

SAP_DESCRIPTION = """
What you'll build
Key tasks include:
• Enable customers to implement and operate SAP solutions efficiently.
• Report errors and solve incidents with support engineers.
• Provide communication through phone, email, and expert chat.
• Handle escalated customer issues and analyze logs.
What you bring:
Strong problem-solving and communication skills.
Requirements: SQL, Java, JSON, XML, SOAP, HTML, HTTP, and security.
Studying Information Technology or Computer Science is required.
Good English communication is a must.
Experience with troubleshooting is preferred.
"""

SAP_CLOUD_DESCRIPTION = """
What you'll build
Lead the design and delivery of complex cloud-native product features.
Build secure, scalable microservices and full-stack solutions at enterprise scale.
Enable analytics, machine integration, and manufacturing execution workflows.
Improve system resilience, automation, and deployment pipelines.
Support production through on-call rotation and incident response.
What you bring
5+ years in advanced experience in full-stack and cloud-native development
with AWS, Azure.
Strong skills in API design, data modeling, testing, and debugging.
Proficiency in multiple languages such as Java, Python, Node.js, or Go.
Understanding of distributed systems and cloud security best practices.
Experience with CI/CD and automation.
"""


def test_empty_and_short_descriptions_are_safe() -> None:
    assert extract_job_requirements(None) == JobRequirements()
    assert extract_job_requirements("") == JobRequirements()
    result = extract_job_requirements("We help the world run better")
    assert result.technologies == []
    assert result.responsibilities == []


def test_extractor_preserves_technical_requirements_atomically() -> None:
    result = extract_job_requirements(SAP_DESCRIPTION)
    assert {item.name for item in result.technologies} >= {
        "SQL",
        "Java",
        "JSON",
        "XML",
        "SOAP",
        "HTML",
        "HTTP",
    }
    assert all(item.source == "job_description" for item in result.technologies)


def test_extractor_preserves_soft_education_language_and_experience_requirements() -> (
    None
):
    result = extract_job_requirements(SAP_DESCRIPTION)
    assert {item.name for item in result.required_skills} >= {
        "Communication",
        "Troubleshooting",
        "Problem Solving",
    }
    assert any(
        "Information Technology" in item.name for item in result.education_requirements
    )
    assert any("English" in item.name for item in result.language_requirements)
    assert any(
        "Experience with troubleshooting" in item.name
        for item in result.experience_requirements
    )
    assert any(
        item.priority is RequirementPriority.PREFERRED
        for item in result.experience_requirements
    )


def test_extractor_preserves_job_responsibilities_without_candidate_claims() -> None:
    result = extract_job_requirements(SAP_DESCRIPTION)
    names = {item.name for item in result.responsibilities}
    assert any("Enable customers" in name for name in names)
    assert any("Report errors" in name for name in names)
    assert any("escalated customer issues" in name for name in names)
    assert all(
        not item.evidence_ids if hasattr(item, "evidence_ids") else True
        for item in result.responsibilities
    )


def test_sap_requirements_flow_into_existing_tailoring_snapshot() -> None:
    requirements = extract_job_requirements(SAP_DESCRIPTION)
    snapshot = JobSnapshot(
        id="sap-job",
        company="SAP Romania",
        job_title="SAP iXp Intern- Support Engineer Fieldglass",
        source="sap_successfactors",
        job_url="https://jobs.sap.com/jobs/1427170533",
        original_description=SAP_DESCRIPTION,
        requirements=requirements,
    )

    strategy = build_resume_tailoring_strategy(snapshot, MASTER_CANDIDATE_PROFILE)
    requirement_names = {item.requirement_name for item in strategy.requirement_matches}
    assert {"SQL", "Java", "Troubleshooting", "Communication"}.issubset(
        requirement_names
    )
    assert "Java" in strategy.unknown_requirements
    assert strategy.primary_track.value in {
        "technical_support",
        "backend_software_engineering",
    }


def test_requirement_names_remain_atomic_after_html_whitespace_collapse() -> None:
    result = extract_job_requirements(
        "What you bring: Studying Information Technology or Computer Science. "
        "Good communication skills, including fluent English is a must. "
        "Experience with troubleshooting is preferred."
    )

    assert {item.name for item in result.education_requirements} == {
        "Studying Information Technology or Computer Science"
    }
    assert {item.name for item in result.language_requirements} == {"English"}
    assert {item.name for item in result.experience_requirements} == {
        "Experience with troubleshooting is preferred"
    }


def test_sap_cloud_description_preserves_substantive_evidence() -> None:
    result = extract_job_requirements(SAP_CLOUD_DESCRIPTION)
    responsibilities = " ".join(item.name for item in result.responsibilities).lower()
    technologies = {item.name for item in result.technologies}
    workflows = {item.name for item in result.workflows}
    context = {item.name for item in result.domain_context}
    deliverables = " ".join(item.name for item in result.deliverables).lower()

    assert "cloud-native" in responsibilities
    assert "microservices" in responsibilities
    assert "full-stack" in responsibilities
    assert {"Java", "Python", "Node.js", "AWS", "Azure"} <= technologies
    assert "testing and debugging" in workflows
    assert "CI/CD and deployment" in workflows
    assert "Digital Manufacturing" in context
    assert "features" in deliverables or "solutions" in deliverables
    assert any("5+ years" in item.name for item in result.experience_requirements)


def test_sap_extraction_provides_software_evidence_to_phase_1_5() -> None:
    result = extract_job_requirements(SAP_CLOUD_DESCRIPTION)
    classification = classify_vacancy(
        VacancyClassificationInput(
            title="Full Stack Cloud Native Developer",
            responsibilities=tuple(item.name for item in result.responsibilities),
            technical_requirements=tuple(item.name for item in result.technologies),
            workflows=tuple(item.name for item in result.workflows),
            domain_context=tuple(item.name for item in result.domain_context),
            deliverables=tuple(item.name for item in result.deliverables),
        ),
        {
            ApprovedMasterDomain.SOFTWARE_ENGINEERING: VerifiedDomainEvidence(
                evidence_ids=("ev_exp_alx", "ev_proj_ai_career_agent"),
                directly_verified=True,
            )
        },
    )
    assert classification.selected_domain == ApprovedMasterDomain.SOFTWARE_ENGINEERING


def test_extraction_does_not_contaminate_vacancy_with_candidate_skills() -> None:
    result = extract_job_requirements(
        "The role requires documentation and process analysis."
    )
    names = {item.name.casefold() for item in result.technologies}
    assert "postgresql" not in names
    assert "fastapi" not in names
    assert "python" not in names


def test_title_only_and_seniority_only_text_leave_substantive_fields_empty() -> None:
    result = extract_job_requirements("Junior Software Engineer")
    assert result.responsibilities == []
    assert result.workflows == []
    assert result.domain_context == []
    assert result.deliverables == []


def test_manually_constructed_requirements_remain_compatible() -> None:
    requirements = JobRequirements(
        required_skills=[{"name": "Python", "priority": "required"}]
    )
    assert requirements.required_skills[0].name == "Python"
