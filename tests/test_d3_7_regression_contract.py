from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.services.assistance.document_content import (
    CoverLetterDocumentContent,
    CoverLetterParagraphContent,
    CoverLetterRecipientContent,
    ResumeBulletContent,
    ResumeDocumentContent,
    ResumeEducationContent,
    ResumeExperienceContent,
    ResumeHeaderContent,
    ResumeProjectContent,
    ResumeSkillGroupContent,
)
from app.services.assistance.document_generation_plan import (
    build_document_generation_plan,
)
from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.document_validator import (
    validate_cover_letter_document,
    validate_rendered_docx,
    validate_resume_document,
)
from app.services.assistance.job_analysis import (
    CompanyResearch,
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)

REFERENCE_RESUME_SECTION_ORDER = [
    "PROFESSIONAL SUMMARY",
    "TECHNICAL SKILLS",
    "PROFESSIONAL EXPERIENCE",
    "PROJECTS",
    "EDUCATION",
    "LANGUAGES",
]


def _job_snapshot(
    *,
    company: str = "Example Health",
    role: str = "Backend Engineer",
    requirements: JobRequirements | None = None,
) -> JobSnapshot:
    return JobSnapshot(
        id="job-d3-7",
        company=company,
        job_title=role,
        source="test",
        job_url="https://example.com/jobs/d3-7",
        original_url="https://example.com/jobs/d3-7",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test job description.",
        requirements=requirements or JobRequirements(),
    )


def _backend_job() -> JobSnapshot:
    return _job_snapshot(
        company="Example Health",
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


def _biomedical_job() -> JobSnapshot:
    return _job_snapshot(
        company="Example Health",
        role="Biomedical Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )


def _logistics_job() -> JobSnapshot:
    return _job_snapshot(
        company="Example Health",
        role="Logistics Coordinator",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="logistics operations",
                    priority=RequirementPriority.REQUIRED,
                ),
            ]
        ),
    )


def _valid_resume_content() -> ResumeDocumentContent:
    return ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            location="Remote",
            github_url="https://github.com/jane",
        ),
        professional_summary=(
            "Python and FastAPI backend work delivered in a practical service "
            "environment."
        ),
        technical_skills=[
            ResumeSkillGroupContent(
                label="TECHNICAL SKILLS",
                items=["Python", "FastAPI", "PostgreSQL", "pytest"],
                evidence_ids=["ev_skill_python", "ev_skill_fastapi"],
            )
        ],
        professional_experience=[
            ResumeExperienceContent(
                organization="ALX Africa",
                title="Software Engineering Learner / Project-based Software Training",
                location="Remote",
                start_date="2023",
                end_date="2024",
                bullets=[
                    ResumeBulletContent(
                        text="Built project-based software and API workflows.",
                        evidence_ids=["ev_exp_alx"],
                    )
                ],
                evidence_ids=["ev_exp_alx"],
            )
        ],
        projects=[
            ResumeProjectContent(
                name="AI Career Agent",
                description="Local job discovery workflow for application tracking.",
                bullets=[
                    ResumeBulletContent(
                        text="Built task orchestration and matching workflows.",
                        evidence_ids=["ev_proj_ai_career_agent"],
                    )
                ],
                technologies=["Python", "FastAPI"],
                evidence_ids=["ev_proj_ai_career_agent"],
            )
        ],
        education=[
            ResumeEducationContent(
                institution="Example University",
                degree="B.Sc.",
                field_of_study="Computer Science",
                start_date="2018",
                end_date="2022",
                evidence_ids=["ev_edu_bsc"],
            )
        ],
        certifications=[],
        languages=[],
    )


def _valid_cover_letter() -> CoverLetterDocumentContent:
    return CoverLetterDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            email="jane@example.com",
            location="Remote",
        ),
        date="17 August 2026",
        company="Example Health",
        recipient=CoverLetterRecipientContent(
            name="Hiring Team",
            role="Hiring Manager",
            company="Example Health",
        ),
        job_title="Backend Engineer",
        salutation="Dear Hiring Manager,",
        opening_paragraph=CoverLetterParagraphContent(
            text="I am writing to express my interest in the Backend Engineer role.",
            evidence_ids=["ev_skill_python"],
        ),
        value_paragraphs=[
            CoverLetterParagraphContent(
                text=(
                    "My recent work has focused on Python-based backend systems "
                    "and API workflows."
                ),
                evidence_ids=["ev_skill_fastapi"],
            )
        ],
        company_connection_paragraph=CoverLetterParagraphContent(
            text=(
                "I am especially interested in your work improving access to "
                "healthcare through practical digital services."
            ),
            evidence_ids=["ev_skill_fastapi"],
            source_references=["official company website"],
        ),
        closing_paragraph=CoverLetterParagraphContent(
            text="Thank you for your consideration.",
            evidence_ids=[],
        ),
        signature="Jane Doe",
    )


def test_reference_resume_structure_order_is_locked(tmp_path: Path) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume_path = result["resume_path"]
    document = Document(resume_path)
    headings = [
        paragraph.text.strip().upper()
        for paragraph in document.paragraphs
        if paragraph.text.strip().upper()
        in {heading.upper() for heading in REFERENCE_RESUME_SECTION_ORDER}
    ]
    assert headings == [heading.upper() for heading in REFERENCE_RESUME_SECTION_ORDER]


def test_resume_header_and_contact_information_remain_stable(tmp_path: Path) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    document = Document(result["resume_path"])
    paragraphs = [
        paragraph for paragraph in document.paragraphs if paragraph.text.strip()
    ]
    assert paragraphs[0].text.strip().upper().startswith("CHRISTIAN OCHENEHI PETER")
    assert paragraphs[0].alignment == WD_ALIGN_PARAGRAPH.CENTER
    assert "Bucharest" in paragraphs[2].text or "Bucharest" in paragraphs[1].text
    assert (
        "christianochenehipeter@gmail.com"
        in "\n".join(paragraph.text for paragraph in paragraphs).lower()
    )


def test_experience_format_regression_keeps_dates_and_evidence(tmp_path: Path) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume_text = result["resume_text"]
    assert "ALX Africa" in resume_text
    assert "Sep 2023" in resume_text
    assert "Aug 2024" in resume_text
    assert "ALX Software Engineering Programme — Back-end Specialization" in (
        resume_text
    )
    assert "Present" not in resume_text
    assert not any(
        issue.check_id == "resume.duplicate_entries"
        for issue in result["validation"].issues
    )
    content = generator._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    assert all(item.evidence_ids for item in content.professional_experience)


def test_education_format_regression_keeps_degree_dates_and_institution() -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    content = DocumentGenerator()._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert content.education
    education = content.education[0]
    assert education.degree
    assert education.field_of_study
    assert education.institution
    assert education.start_date
    assert education.end_date


def test_backend_skill_tailoring_uses_verified_backend_evidence_only() -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    content = DocumentGenerator()._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    skill_group = content.technical_skills[0]
    assert skill_group.items
    assert all(skill_group.evidence_ids)
    assert "Docker" not in skill_group.items
    assert any(
        item in {"Python", "FastAPI", "PostgreSQL"} for item in skill_group.items
    )


def test_non_backend_resumes_do_not_leak_backend_content(tmp_path: Path) -> None:
    for role, job in [
        ("Biomedical Engineer", _biomedical_job()),
        ("Logistics Coordinator", _logistics_job()),
    ]:
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
        generator = DocumentGenerator(output_root=tmp_path)
        result = generator.generate_application_documents(
            job_snapshot=job,
            master_profile=MASTER_CANDIDATE_PROFILE,
            tailoring_strategy=strategy,
            document_plan=plan,
        )
        resume_text = result["resume_text"].lower()
        assert "fastapi" not in resume_text
        assert "backend" not in resume_text or role.lower() in resume_text


def test_backend_project_tailoring_selects_ai_career_agent_and_not_irrelevant_items(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert "AI Career Agent" in result["resume_text"]
    assert "Akim Police Clinic" not in result["resume_text"]


def test_cover_letter_structure_order_and_company_research_regression(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)

    no_company = generator._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=None,
    )
    assert no_company.company_connection_paragraph is None

    verified_company = CompanyResearch(
        company_name="Example Health",
        description="Healthcare automation platform",
        mission="Improve access to healthcare.",
        values=["quality", "access"],
        products_services=["workflow platform"],
        relevant_technology=["Python", "API platforms"],
        research_sources=["official company website"],
    )
    with_company = generator._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=verified_company,
    )
    assert with_company.company_connection_paragraph is not None
    assert with_company.company_connection_paragraph.source_references
    assert with_company.company_connection_paragraph.evidence_ids

    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=verified_company,
    )
    letter = result["cover_letter_text"]
    assert "Dear Hiring Team" in letter or "Dear Hiring Manager" in letter
    assert "The Backend Engineer role calls for" in letter
    assert "official company website" not in letter.lower()
    assert "No public company research" not in letter


def test_evidence_regression_and_unknown_ids_fail_validator() -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator()
    content = generator._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    valid_result = validate_resume_document(content)
    assert valid_result.passed is True

    content.professional_experience[0].bullets[0].evidence_ids = ["unknown-id"]
    invalid_result = validate_resume_document(content)
    assert invalid_result.passed is False
    assert any(
        issue.check_id == "resume.evidence.unknown_id"
        for issue in invalid_result.issues
    )


def test_pmp_uncertainty_is_preserved_in_profile_and_not_transformed() -> None:
    pmp_cert = next(
        cert for cert in MASTER_CANDIDATE_PROFILE.certifications if "PMP" in cert.name
    )
    assert "formal pmp certification status is not verified yet" in (
        pmp_cert.description.lower()
    )
    assert "PMP Certified" not in pmp_cert.name

    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator().generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    assert "PMP Certified" not in result["resume_text"]


def test_unsupported_technology_in_job_is_rejected_by_validator() -> None:
    valid = _valid_resume_content()
    valid_result = validate_resume_document(valid)
    assert valid_result.passed is True

    invalid = deepcopy(valid)
    invalid.technical_skills[0].items = ["Docker"]
    invalid.technical_skills[0].evidence_ids = []
    invalid_result = validate_resume_document(invalid)
    assert invalid_result.passed is False
    assert any(
        issue.check_id == "resume.unsupported_requirement"
        for issue in invalid_result.issues
    )


def test_document_generator_writes_real_docx_files_and_allows_validator_to_read_them(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume_document = Document(result["resume_path"])
    cover_letter_document = Document(result["cover_letter_path"])
    resume_text = "\n".join(paragraph.text for paragraph in resume_document.paragraphs)
    cover_text = "\n".join(
        paragraph.text for paragraph in cover_letter_document.paragraphs
    )

    assert "SUMMARY" in resume_text
    assert "Dear Hiring Manager" in cover_text or "Dear Hiring Team" in cover_text
    assert "Thank you for your time and consideration." in cover_text

    resume_validation = validate_rendered_docx(
        result["resume_path"], document_type="resume"
    )
    cover_validation = validate_rendered_docx(
        result["cover_letter_path"], document_type="cover_letter"
    )
    assert resume_validation.passed is True
    assert cover_validation.passed is True


def test_real_generator_output_is_deterministic_and_does_not_mutate_inputs() -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    original_profile = deepcopy(MASTER_CANDIDATE_PROFILE)

    first = DocumentGenerator(
        output_root=Path("/tmp/d3-7-first")
    ).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    second = DocumentGenerator(
        output_root=Path("/tmp/d3-7-second")
    ).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert first["resume_text"] == second["resume_text"]
    assert first["cover_letter_text"] == second["cover_letter_text"]
    assert MASTER_CANDIDATE_PROFILE.model_dump() == original_profile.model_dump()


def test_master_profile_is_not_dumped_as_a_template() -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(
        output_root=Path("/tmp/d3-7-template")
    ).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume_text = result["resume_text"]
    assert "Akim Police Clinic" not in resume_text
    assert "LUTH–Chevron Molecular Biology Laboratory" not in resume_text
    assert "Biomedical Engineering" in resume_text or "research" in resume_text.lower()


def test_cover_letter_validates_and_rejects_company_research_leakage() -> None:
    content = _valid_cover_letter()
    assert validate_cover_letter_document(content).passed is True

    leaked = deepcopy(content)
    leaked.company_connection_paragraph = CoverLetterParagraphContent(
        text="No public company research was available for this local opportunity.",
        evidence_ids=["ev_skill_fastapi"],
        source_references=["local generation fallback"],
    )
    invalid = validate_cover_letter_document(leaked)
    assert invalid.passed is False
    assert any(
        issue.check_id == "cover_letter.company.research_status"
        for issue in invalid.issues
    )


def test_valid_generated_documents_pass_d3_6_gate() -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(
        output_root=Path("/tmp/d3-7-valid-gate")
    ).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert result["validation"].passed is True
    assert not result["validation"].issues


def test_invalid_generated_documents_fail_d3_6_gate() -> None:
    valid_content = _valid_resume_content()
    valid_content.technical_skills[0].items = ["Docker"]
    valid_content.technical_skills[0].evidence_ids = []
    invalid = validate_resume_document(valid_content)
    assert invalid.passed is False
    assert any(
        issue.check_id == "resume.unsupported_requirement" for issue in invalid.issues
    )
