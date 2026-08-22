from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document

from app.services.assistance.cover_letter_renderer import render_cover_letter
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
from app.services.assistance.job_analysis import (
    CompanyResearch,
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_renderer import render_resume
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
        id="job-docgen",
        company=company,
        job_title=role,
        source="test",
        job_url="https://example.com/jobs/docgen",
        original_url="https://example.com/jobs/docgen",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test job description.",
        requirements=requirements or JobRequirements(),
    )


def _rich_verified_resume_content() -> ResumeDocumentContent:
    experiences = [
        ResumeExperienceContent(
            organization=experience.organization,
            title=experience.title,
            location=experience.location,
            start_date=experience.start_date,
            end_date=experience.end_date,
            bullets=[
                ResumeBulletContent(text=text, evidence_ids=experience.evidence_ids)
                for text in [*experience.responsibilities, *experience.achievements]
            ],
            evidence_ids=experience.evidence_ids,
        )
        for experience in MASTER_CANDIDATE_PROFILE.experience
    ]
    projects = [
        ResumeProjectContent(
            name=project.name,
            status=project.status,
            description=project.description,
            bullets=[
                ResumeBulletContent(text=text, evidence_ids=project.evidence_ids)
                for text in [*project.responsibilities, *project.achievements]
            ],
            technologies=project.technologies,
            evidence_ids=project.evidence_ids,
        )
        for project in MASTER_CANDIDATE_PROFILE.projects
    ]
    education = [
        ResumeEducationContent(
            institution=item.institution,
            degree=item.degree,
            field_of_study=item.field_of_study,
            location=item.location,
            start_date=item.start_date,
            end_date=item.end_date,
            description=item.description,
            evidence_ids=item.evidence_ids,
        )
        for item in MASTER_CANDIDATE_PROFILE.education
    ]
    return ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name=MASTER_CANDIDATE_PROFILE.contact.full_name,
            target_title="Multidisciplinary Technical Candidate",
            email=MASTER_CANDIDATE_PROFILE.contact.email,
            location=MASTER_CANDIDATE_PROFILE.contact.city,
        ),
        professional_summary=MASTER_CANDIDATE_PROFILE.professional_summary,
        technical_skills=[
            ResumeSkillGroupContent(
                label="TECHNICAL SKILLS",
                items=[skill.name for skill in MASTER_CANDIDATE_PROFILE.skills[:16]],
                evidence_ids=[
                    evidence_id
                    for skill in MASTER_CANDIDATE_PROFILE.skills[:16]
                    for evidence_id in skill.evidence_ids
                ],
            )
        ],
        professional_experience=experiences,
        projects=projects,
        education=education,
        certifications=[],
        languages=[],
    )


def test_backend_resume_and_cover_letter_generation(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    company = CompanyResearch(
        company_name="Example Health",
        description="Healthcare automation platform",
        products_services=["care coordination platform", "patient analytics"],
        mission="Improve patient operations.",
        values=["quality", "access"],
        relevant_technology=["Python", "API platforms"],
        location_context="Remote-first",
    )

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=company,
    )

    assert result["resume_path"].exists()
    assert result["cover_letter_path"].exists()
    assert result["metadata_path"].exists()
    assert result["application_id"].startswith("A-")
    assert result["resume_text"].strip()
    assert result["cover_letter_text"].strip()


def test_resume_positioning_preserves_target_role_without_weak_identity_terms(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="SAP Romania",
        role="SAP iXp Intern- Support Engineer Fieldglass",
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    text = result["resume_text"].lower()
    assert "sap ixp intern- support engineer fieldglass" in text
    assert "aspiring" not in text
    assert "software engineering learner" not in text
    assert "trainee" not in text


def test_backend_resume_surfaces_ranked_evidence_without_laboratory_dump(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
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
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume = result["resume_text"]
    assert all(
        skill in resume
        for skill in [
            "Python",
            "FastAPI",
            "PostgreSQL",
            "SQL",
            "REST APIs",
            "Git",
            "GitHub",
            "SQLModel",
            "Alembic",
            "Pydantic",
        ]
    )
    assert "Produced 4 technical reports" not in resume
    content = generator._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    content_text = (
        "\n".join(
            bullet.text
            for experience in content.professional_experience
            for bullet in experience.bullets
        )
        + "\n"
        + "\n".join(
            bullet.text for project in content.projects for bullet in project.bullets
        )
    )
    assert "Built REST API and database-backed project workflows." in content_text
    # AI Career Agent is rank 0 (primary project): the deterministic bullet
    # budget caps it at 4 of its 5 available bullets (Task 3 Step 2), so the
    # last achievement is truncated rather than all 5 being rendered.
    assert (
        "Implemented repository-backed Python services and API structure."
        in content_text
    )
    assert result["metadata"]["evidence_ids"]


def test_backend_credential_selection_omits_irrelevant_training(tmp_path: Path) -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED)
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    content = DocumentGenerator(output_root=tmp_path)._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert not content.certifications
    assert not content.professional_training
    assert not content.safety_credentials


def test_credential_categories_follow_target_track(tmp_path: Path) -> None:
    scenarios = [
        (
            "Logistics Coordinator",
            [RequirementItem(name="logistics", priority=RequirementPriority.REQUIRED)],
            {
                "Soft Skills Training",
                "Project Management (PMP)",
                "Human Resource Management (HRM)",
            },
            set(),
        ),
        (
            "Biomedical Engineer",
            [
                RequirementItem(
                    name="biomedical engineering",
                    priority=RequirementPriority.REQUIRED,
                )
            ],
            set(),
            {"Health, Safety & Environment (HSE Levels 1 & 2)"},
        ),
    ]
    for role, requirements, training_names, safety_names in scenarios:
        job = _job_snapshot(
            role=role,
            requirements=JobRequirements(required_skills=requirements),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
        content = DocumentGenerator(
            output_root=tmp_path
        )._build_resume_document_content(
            job_snapshot=job,
            master_profile=MASTER_CANDIDATE_PROFILE,
            tailoring_strategy=strategy,
            document_plan=plan,
        )

        assert not content.certifications
        assert {item.name for item in content.professional_training} == training_names
        assert {item.name for item in content.safety_credentials} == safety_names
        assert all(
            item.evidence_ids
            for item in [
                *content.professional_training,
                *content.safety_credentials,
            ]
        )


def test_generated_resume_passes_one_or_two_page_policy(tmp_path: Path) -> None:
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
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert result["validation"].passed
    assert not any(
        issue.check_id == "resume.pagination.maximum"
        for issue in result["validation"].issues
    )


def test_rich_verified_resume_naturally_renders_to_two_pages(tmp_path: Path) -> None:
    output_path = tmp_path / "rich_resume.docx"
    render_resume(_rich_verified_resume_content(), output_path)
    pdf_directory = tmp_path / "pdf"
    pdf_directory.mkdir()
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(pdf_directory),
            str(output_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    info = subprocess.run(
        ["pdfinfo", str(pdf_directory / "rich_resume.pdf")],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "Pages:           2" in info
    assert DocumentGenerator._validate_resume_page_count(output_path) == []


def test_second_page_quality_rejects_orphan_heading_and_accepts_substance() -> None:
    assert not DocumentGenerator._has_substantive_second_page("EDUCATION\n")
    assert not DocumentGenerator._has_substantive_second_page("EDUCATION\nB.Sc.\n")
    assert DocumentGenerator._has_substantive_second_page(
        "EDUCATION\nB.Sc. in Biochemistry 2016 - 2021\n"
    )


def test_three_page_output_keeps_existing_maximum_error(
    tmp_path: Path, monkeypatch: object
) -> None:
    import app.services.assistance.document_generator as module

    output_path = tmp_path / "resume.docx"
    output_path.write_text("placeholder", encoding="utf-8")

    monkeypatch.setattr(module.shutil, "which", lambda name: f"/usr/bin/{name}")

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        if command[0] == "pdfinfo":
            return subprocess.CompletedProcess(command, 0, stdout="Pages: 3\n")
        return subprocess.CompletedProcess(command, 0, stdout="")

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    issues = DocumentGenerator._validate_resume_page_count(output_path)

    assert [issue.check_id for issue in issues] == ["resume.pagination.maximum"]


def test_pagination_tool_and_render_failures_remain_explicit(
    tmp_path: Path, monkeypatch: object
) -> None:
    import app.services.assistance.document_generator as module

    output_path = tmp_path / "resume.docx"
    output_path.write_text("placeholder", encoding="utf-8")
    monkeypatch.setattr(module.shutil, "which", lambda name: None)
    assert DocumentGenerator._validate_resume_page_count(output_path)[0].check_id == (
        "resume.pagination.tools"
    )

    monkeypatch.setattr(module.shutil, "which", lambda name: f"/usr/bin/{name}")

    def failing_run(
        command: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess:
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(module.subprocess, "run", failing_run)
    assert DocumentGenerator._validate_resume_page_count(output_path)[0].check_id == (
        "resume.pagination.render"
    )


def test_locked_resume_template_and_cover_letter_structure(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume_text = result["resume_text"]
    cover_letter_text = result["cover_letter_text"]

    assert "CHRISTIAN OCHENEHI PETER" in resume_text
    assert "Backend Engineer" in resume_text
    assert "PROFESSIONAL SUMMARY" in resume_text
    assert "TECHNICAL SKILLS" in resume_text
    assert "PROFESSIONAL EXPERIENCE" in resume_text
    assert "PROJECTS" in resume_text
    assert "EDUCATION" in resume_text
    assert "CERTIFICATIONS" in resume_text
    assert "LANGUAGES" in resume_text
    assert "christianochenehipeter@gmail.com" in resume_text
    assert "Company:" not in cover_letter_text
    assert (
        "Dear Hiring Team" in cover_letter_text
        or "Dear Hiring Manager" in cover_letter_text
    )
    assert "evidence-backed" not in cover_letter_text.lower()
    assert "candidate profile" not in cover_letter_text.lower()
    assert (
        "technical foundation makes this a credible fit"
        not in cover_letter_text.lower()
    )


def test_unsupported_technology_rejected_from_resume(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="Docker", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert "Docker" not in result["resume_text"]
    assert result["metadata"]["prohibited_claims"]


def test_company_specific_cover_letter_uses_verified_research(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    company = CompanyResearch(
        company_name="Example Health",
        description="healthcare workflow software",
        mission="Improve access to healthcare.",
        values=["quality", "equity"],
        products_services=["workflow platform"],
    )

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=company,
    )

    letter_text = result["cover_letter_text"]
    assert "Example Health" in letter_text
    assert (
        "Improve access to healthcare." in letter_text
        or "healthcare workflow software" in letter_text.lower()
        or "quality" in letter_text.lower()
    )
    assert "workflow platform" in letter_text or "healthcare" in letter_text.lower()


def test_local_vacancy_without_verified_company_research_omits_company_paragraph(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="TechNova Solutions",
        role="Junior Backend Developer",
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
    company = CompanyResearch(
        company_name="TechNova Solutions",
        description=(
            "No verified public company research was available for this local "
            "opportunity."
        ),
        research_sources=[],
    )

    generator = DocumentGenerator(output_root=tmp_path)
    content = generator._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=company,
    )
    assert content.company_connection_paragraph is None

    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=company,
    )
    letter = result["cover_letter_text"]
    assert "No verified public company research" not in letter
    assert "local generation fallback" not in letter.lower()
    assert "Requirements considered" not in letter
    assert "Junior Backend Developer" in letter
    assert "software and data workflows" not in letter.lower()
    assert "it shows building backend services and interfaces" in letter.lower()


def test_verified_company_fact_creates_company_specific_paragraph() -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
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
        mission="Improve access to healthcare.",
        relevant_technology=["Python", "API platforms"],
        research_sources=["official company website"],
    )

    content = DocumentGenerator()._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=build_document_generation_plan(
            job, MASTER_CANDIDATE_PROFILE, strategy
        ),
        company_research=company,
    )

    assert content.company_connection_paragraph is not None
    assert content.company_connection_paragraph.source_references
    assert content.company_connection_paragraph.evidence_ids
    assert (
        "official company website"
        in " ".join(content.company_connection_paragraph.source_references).lower()
    )


def test_company_name_only_does_not_create_company_specific_paragraph() -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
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
        research_sources=["company name only"],
    )

    content = DocumentGenerator()._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=build_document_generation_plan(
            job, MASTER_CANDIDATE_PROFILE, strategy
        ),
        company_research=company,
    )

    assert content.company_connection_paragraph is None


def test_fallback_local_research_does_not_create_company_specific_paragraph() -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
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
        description=(
            "No public company research was available for this local opportunity."
        ),
        research_sources=["local generation fallback"],
    )

    content = DocumentGenerator()._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=build_document_generation_plan(
            job, MASTER_CANDIDATE_PROFILE, strategy
        ),
        company_research=company,
    )

    assert content.company_connection_paragraph is None


def test_company_specific_paragraph_keeps_d4_provenance() -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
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
        mission="Improve access to healthcare.",
        relevant_technology=["Python"],
        research_sources=["official company website"],
    )

    content = DocumentGenerator()._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=build_document_generation_plan(
            job, MASTER_CANDIDATE_PROFILE, strategy
        ),
        company_research=company,
    )

    assert content.company_connection_paragraph is not None
    assert content.company_connection_paragraph.evidence_ids
    assert any(
        evidence_id in content.company_connection_paragraph.evidence_ids
        for evidence_id in [
            "ev_skill_python",
            "ev_skill_fastapi",
            "ev_proj_ai_career_agent",
        ]
    )


def test_cover_letter_content_omits_company_connection_when_research_missing(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    generator = DocumentGenerator(output_root=tmp_path)

    content = generator._build_cover_letter_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=None,
    )

    assert content.company_connection_paragraph is None


def test_cover_letter_docx_omits_unverified_company_research_copy(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    generator = DocumentGenerator(output_root=tmp_path)

    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
        company_research=None,
    )

    document = Document(result["cover_letter_path"])
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "Dear Hiring Manager" in extracted
    assert "Example Health" in extracted
    assert "No public company research" not in extracted
    assert "no verified public company research" not in extracted.lower()
    assert "I am especially interested in the work being done" not in extracted
    assert "I am interested in contributing" not in extracted


def test_backend_skills_section_is_dynamic_and_evidence_backed(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="MySQL", priority=RequirementPriority.PREFERRED),
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="SQLModel", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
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
    assert "MySQL" in skills_section
    assert "SQLModel" in skills_section
    assert "Alembic" in skills_section or "CLI development" in skills_section
    assert "Docker" not in skills_section
    assert "Testing and Debugging" not in skills_section


def test_experience_uses_separate_date_and_location_fields(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    experience_text = result["resume_text"]
    assert "ALX Africa" in experience_text
    assert "Sep 2023" in experience_text
    assert "Aug 2024" in experience_text
    rendered_resume = "\n".join(
        paragraph.text for paragraph in Document(result["resume_path"]).paragraphs
    )
    assert "Sep 2023 – Aug 2024" in rendered_resume
    assert "Sep 2023 - Aug 2024" not in rendered_resume
    assert "ALX Software Engineering Programme — Back-end Specialization" in (
        experience_text
    )
    assert "Present" not in experience_text
    assert "Remote / Project-based" in experience_text or "Remote" in experience_text
    assert (
        "ALX Africa\tSep 2023" in experience_text
        or "ALX Africa\nSep 2023" in experience_text
    )


def test_masters_resume_uses_canonical_degree_and_institution_lines(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    resume = result["resume_text"]
    canonical_title = (
        "M.Sc. in Biomedical Engineering (Smart Biomaterials and Applications)"
    )
    canonical_institution = (
        "National University of Science and Technology POLITEHNICA Bucharest "
        "(Faculty of Medical Engineering)"
    )
    assert canonical_title in resume
    assert canonical_institution in resume
    assert "Bucharest, Romania" in resume
    assert "Oct 2024 – Jun 2026" in resume
    assert "M.Sc. / Biomedical Engineering" not in resume
    assert "Applied Engineering Sciences" not in resume


def test_biomedical_research_renders_as_project_not_experience(
    tmp_path: Path,
) -> None:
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
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    content = generator._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    experience_names = {item.organization for item in content.professional_experience}
    project_names = {item.name for item in content.projects}
    research_project = next(
        item
        for item in content.projects
        if item.name == "Biomaterials Characterization Research"
    )
    assert (
        "National University of Science and Technology POLITEHNICA Bucharest"
        not in experience_names
    )
    assert "Biomaterials Characterization Research" in project_names
    assert "AI Career Agent" not in project_names
    assert "LUTH–Chevron Molecular Biology Laboratory" in experience_names
    assert "Akim Police Clinic" in experience_names
    assert all(bullet.evidence_ids for bullet in research_project.bullets)
    assert any(
        "biomaterial" in bullet.text.lower() for bullet in research_project.bullets
    )


def test_backend_keeps_ai_career_agent_project_and_excludes_masters_research(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED)
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    content = DocumentGenerator(output_root=tmp_path)._build_resume_document_content(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert any(item.name == "AI Career Agent" for item in content.projects)
    assert not any(
        item.name == "Master's Research Project" for item in content.projects
    )
    assert not any(
        item.organization
        == "National University of Science and Technology POLITEHNICA Bucharest"
        for item in content.professional_experience
    )


def test_biomedical_and_support_tracks_stay_track_specific(tmp_path: Path) -> None:
    for role, expected in [
        ("Biomedical Engineer", "Biomedical Engineering"),
        ("Technical Support Engineer", "technical support"),
        ("Logistics Coordinator", "logistics"),
    ]:
        job = _job_snapshot(company="Example Health", role=role)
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
        if expected == "Biomedical Engineering":
            assert "biomedical" in resume_text or "research" in resume_text
            assert "fastapi" not in resume_text or "python" in resume_text
        elif expected == "technical support":
            assert "support" in resume_text or "troubleshooting" in resume_text
            assert "fastapi" not in resume_text or "backend" not in resume_text
        else:
            assert (
                "logistics" in resume_text
                or "documentation" in resume_text
                or "coordination" in resume_text
            )
            assert "fastapi" not in resume_text


def test_metadata_and_application_snapshot_tracking(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Graduate Trainee",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.PREFERRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    metadata = json.loads(result["metadata_path"].read_text())
    assert metadata["application_id"] == result["application_id"]
    assert metadata["job_title"] == job.job_title
    assert metadata["company"] == job.company
    assert metadata["profile_version"] == MASTER_CANDIDATE_PROFILE.profile_version
    assert metadata["generation_version"] == "d3.8"
    assert result["application_snapshot"].application_id == result["application_id"]


def test_local_job_file_input_and_no_overwrite(tmp_path: Path) -> None:
    job_dir = tmp_path / "job_input"
    job_dir.mkdir()
    job_path = job_dir / "job.txt"
    job_path.write_text(
        (
            "Senior Backend Engineer\n"
            "Example Health\n"
            "We build healthcare products and APIs."
        ),
        encoding="utf-8",
    )

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_from_job_file(
        job_file=job_path,
        company="Example Health",
        job_title="Senior Backend Engineer",
    )

    assert result["resume_path"].exists()
    assert result["cover_letter_path"].exists()
    assert result["job_snapshot"].job_title == "Senior Backend Engineer"
    assert result["application_id"].startswith("A-")


def test_local_job_file_preserves_external_job_url(tmp_path: Path) -> None:
    job_path = tmp_path / "linkedin_job.txt"
    job_path.write_text(
        (
            "Role: Biomedical Engineer\n"
            "Company: Example Life Sciences\n"
            "Job URL: https://www.linkedin.com/jobs/view/example\n"
            "Location: Bucharest, Romania\n"
            "Description: Biomedical research and laboratory work."
        ),
        encoding="utf-8",
    )

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_from_job_file(job_file=job_path)
    snapshot = result["job_snapshot"]

    assert snapshot.job_url == "https://www.linkedin.com/jobs/view/example"
    assert snapshot.original_url == "https://www.linkedin.com/jobs/view/example"


def test_local_job_file_parses_company_and_metadata_fields(tmp_path: Path) -> None:
    job_dir = tmp_path / "job_input"
    job_dir.mkdir()
    job_path = job_dir / "local_job.txt"
    job_path.write_text(
        (
            "Role: Backend Engineer\n"
            "Company: TechNova Solutions\n"
            "Location: Bucharest, Romania\n"
            "Employment Type: Full-time\n"
            "Seniority: Junior / Entry Level\n"
            "Description: Build and maintain backend services."
        ),
        encoding="utf-8",
    )

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_from_job_file(job_file=job_path)
    snapshot = result["job_snapshot"]

    assert snapshot.company == "TechNova Solutions"
    assert snapshot.location == "Bucharest, Romania"
    assert snapshot.employment_type == "Full-time"
    assert snapshot.job_title == "Backend Engineer"
    assert "Company:" not in snapshot.company
    assert "Local opportunity." not in str(result["cover_letter_text"]).lower()


def test_summary_is_prose_not_keyword_fragments(tmp_path: Path) -> None:
    job = _job_snapshot(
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
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    summary = (
        result["resume_text"]
        .split("PROFESSIONAL SUMMARY", 1)[1]
        .split("TECHNICAL SKILLS", 1)[0]
    )
    assert "Python" in summary
    assert "FastAPI" in summary
    assert "pytest" in summary.lower()
    assert "AI Career Agent" in summary or "ALX" in summary
    assert "project-based software engineering training" in summary.lower()
    assert "employment" not in summary.lower()
    assert "|" not in summary
    assert len(summary.split(". ")) >= 2


def test_backend_summary_uses_verified_project_and_training_evidence(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="MySQL", priority=RequirementPriority.PREFERRED),
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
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
    assert "AI Career Agent" in resume_text
    assert "ALX" in resume_text or "software engineering" in resume_text.lower()
    assert "pytest" in resume_text.lower()
    assert "FastAPI" in resume_text


def test_cover_letter_excludes_internal_system_phrasing(tmp_path: Path) -> None:
    job = _job_snapshot(
        company="Example Health",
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
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )
    rendered_letter = "\n".join(
        paragraph.text for paragraph in Document(result["cover_letter_path"]).paragraphs
    )
    letter = f"{result['cover_letter_text']}\n{rendered_letter}".lower()
    forbidden = [
        "evidence-backed",
        "candidate profile",
        "candidate match",
        "matched requirement",
        "evidence id",
        "generation plan",
        "strategy version",
        "profile indicates",
        "according to the match",
        "credible fit based on the profile",
        "evidence selected",
        "evidence-based approach",
    ]
    for item in forbidden:
        assert item not in letter
    assert "With M.Sc. in Biomedical Engineering" in result["cover_letter_text"]


def test_role_specific_cover_letters_use_selected_evidence_and_single_recipient(
    tmp_path: Path,
) -> None:
    scenarios = [
        (
            "Technical Support Engineer",
            [
                RequirementItem(
                    name="technical support", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="communication", priority=RequirementPriority.PREFERRED
                ),
            ],
            "Problem Solving",
        ),
        (
            "Logistics Coordinator",
            [
                RequirementItem(
                    name="logistics operations", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="coordination", priority=RequirementPriority.REQUIRED
                ),
            ],
            "Record Management",
        ),
    ]

    for role, requirements, expected_capability in scenarios:
        job = _job_snapshot(
            company="Example Health",
            role=role,
            requirements=JobRequirements(required_skills=requirements),
        )
        strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
        plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
        result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
            job_snapshot=job,
            master_profile=MASTER_CANDIDATE_PROFILE,
            tailoring_strategy=strategy,
            document_plan=plan,
        )

        assert expected_capability in result["resume_text"]
        assert role in result["cover_letter_text"]
        assert "backend" not in result["cover_letter_text"].lower()

        document = Document(result["cover_letter_path"])
        rendered_text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        assert rendered_text.count("Hiring Manager") == 1


def test_sap_support_cover_letter_bridges_software_work_to_support(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="SAP Romania",
        role="SAP iXp Intern- Support Engineer Fieldglass",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name="troubleshooting", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(
                    name="communication", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="SQL", priority=RequirementPriority.PREFERRED),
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

    letter = result["cover_letter_text"]
    rendered = "\n".join(
        paragraph.text for paragraph in Document(result["cover_letter_path"]).paragraphs
    )
    combined = f"{letter}\n{rendered}"
    lowered = combined.lower()

    assert "it shows structured troubleshooting and issue investigation" in lowered
    assert "concrete basis for contributing" in lowered
    assert "engineering challenge" in lowered
    assert "sap and fieldglass" not in lowered
    assert "fieldglass experience" not in lowered
    assert "sap support experience" not in lowered
    assert "sap employment" not in lowered
    assert "configuration" not in lowered
    assert "evidence id" not in lowered
    assert "candidate profile" not in lowered
    assert "evidence selected" not in lowered
    assert "evidence-based" not in lowered
    assert rendered.count("Hiring Manager") == 1


def test_generic_support_cover_letter_has_no_vacancy_specific_product_name(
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
                    name="communication", priority=RequirementPriority.REQUIRED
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

    assert "fieldglass" not in result["cover_letter_text"].lower()


@pytest.mark.parametrize(
    "role",
    [
        (
            "Working Student - User Experience Design for AI at Customer "
            "Experience & Solutions"
        ),
        "UX Designer - Customer Experience",
        "Project Coordinator - Customer Stakeholders",
        "Marketing Specialist",
        "Finance Analyst",
    ],
)
def test_unrelated_roles_do_not_receive_support_positioning(
    tmp_path: Path,
    role: str,
) -> None:
    job = _job_snapshot(role=role)
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    letter = result["cover_letter_text"].lower()
    assert "technical support" not in letter
    assert "support role" not in letter


@pytest.mark.parametrize(
    "role, requirement",
    [
        ("Customer Support Specialist", "customer support"),
        ("Technical Support Engineer", "technical support"),
        ("Service Operations Engineer", "troubleshooting customer issues"),
    ],
)
def test_explicit_support_evidence_receives_support_positioning(
    role: str,
    requirement: str,
) -> None:
    job = _job_snapshot(
        role=role,
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(
                    name=requirement,
                    priority=RequirementPriority.REQUIRED,
                )
            ]
        ),
    )
    paragraphs = DocumentGenerator._build_role_relevance_paragraphs(
        job_snapshot=job,
        selection=SimpleNamespace(selected_skills=[]),
    )

    assert paragraphs is not None
    letter = " ".join(paragraphs[:3]).lower()
    assert "technical support" in letter
    assert "support role" in letter
    assert "fieldglass" not in letter


def test_explicit_support_responsibility_receives_support_positioning() -> None:
    job = _job_snapshot(
        role="Service Operations Engineer",
        requirements=JobRequirements(
            responsibilities=[
                RequirementItem(
                    name="Resolve customer issues and support users",
                    priority=RequirementPriority.REQUIRED,
                )
            ]
        ),
    )

    paragraphs = DocumentGenerator._build_role_relevance_paragraphs(
        job_snapshot=job,
        selection=SimpleNamespace(selected_skills=[]),
    )

    assert paragraphs is not None


def test_backend_track_keeps_skill_selection_beyond_fixed_three_items(
    tmp_path: Path,
) -> None:
    job = _job_snapshot(
        company="Example Health",
        role="Backend Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="MySQL", priority=RequirementPriority.PREFERRED),
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="SQLModel", priority=RequirementPriority.PREFERRED
                ),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    plan = build_document_generation_plan(job, MASTER_CANDIDATE_PROFILE, strategy)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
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
    assert "MySQL" in skills_section or "MySQL" in result["resume_text"]
    assert "SQLModel" in skills_section or "SQLModel" in result["resume_text"]
    assert "pytest" in skills_section.lower()
    assert "FastAPI" in skills_section
    assert "PostgreSQL" in skills_section
    assert "Django" not in skills_section
    assert "Testing and Debugging" not in skills_section


def test_document_generator_uses_d32_resume_renderer_for_resume_docx(
    tmp_path: Path, monkeypatch: object
) -> None:
    import app.services.assistance.document_generator as doc_generator_module

    job = _job_snapshot(
        company="Example Health",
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
    calls: list[tuple[ResumeDocumentContent, Path]] = []

    def fake_render(content: ResumeDocumentContent, output_path: str | Path) -> Path:
        calls.append((content, Path(output_path)))
        assert isinstance(content, ResumeDocumentContent)
        assert Path(output_path).name == "resume.docx"
        doc = Document()
        doc.add_paragraph(content.header.candidate_name)
        doc.add_paragraph(content.professional_summary)
        doc.save(output_path)
        return Path(output_path)

    monkeypatch.setattr(doc_generator_module, "render_resume", fake_render)

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert calls
    assert (
        calls[0][0].header.candidate_name == MASTER_CANDIDATE_PROFILE.contact.full_name
    )
    assert result["resume_path"].name == "resume.docx"
    assert result["resume_path"].exists()
    assert "resume.docx" in str(calls[0][1])


def test_resume_renderer_omits_content_missing_from_document_content(
    tmp_path: Path,
) -> None:
    content = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            location="Remote",
        ),
        professional_summary=(
            "Python and FastAPI service work delivered in a small team."
        ),
        technical_skills=[
            ResumeSkillGroupContent(
                label="TECHNICAL SKILLS",
                items=["Python", "FastAPI"],
            )
        ],
        professional_experience=[
            ResumeExperienceContent(
                organization="Example Health",
                title="Backend Engineer",
                location="Remote",
                start_date="2024",
                end_date="Present",
                bullets=[
                    ResumeBulletContent(
                        text="Delivered API services and backend workflows.",
                        evidence_ids=["ev-1"],
                    )
                ],
                evidence_ids=["ev-1"],
            )
        ],
        projects=[
            ResumeProjectContent(
                name="Workflow Tracker",
                description="Small internal service tracking workflow.",
                bullets=[
                    ResumeBulletContent(
                        text="Built a lightweight workflow tracker.",
                        evidence_ids=["ev-2"],
                    )
                ],
                evidence_ids=["ev-2"],
            )
        ],
        education=[
            ResumeEducationContent(
                institution="State University",
                degree="B.Sc.",
                field_of_study="Computer Science",
                start_date="2018",
                end_date="2022",
                evidence_ids=["ev-3"],
            )
        ],
        certifications=[],
        languages=[],
    )

    output_path = tmp_path / "resume_content_guard.docx"
    from app.services.assistance.resume_renderer import render_resume

    render_resume(content, output_path)
    document = Document(output_path)
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "Python" in extracted
    assert "FastAPI" in extracted
    assert "PostgreSQL" not in extracted
    assert "Docker" not in extracted
    assert "Unused skill" not in extracted


def test_cover_letter_renderer_renders_only_structured_content(
    tmp_path: Path,
) -> None:
    content = CoverLetterDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            phone="+1 555 111 2222",
            location="Remote",
        ),
        date="17 August 2026",
        company="Example Health",
        recipient=CoverLetterRecipientContent(
            name="Hiring Manager",
            role="Hiring Manager",
            company="Example Health",
        ),
        job_title="Backend Engineer",
        salutation="Dear Hiring Manager,",
        opening_paragraph=CoverLetterParagraphContent(
            text="I am writing to express my interest in the Backend Engineer role.",
            evidence_ids=["ev-open"],
        ),
        value_paragraphs=[
            CoverLetterParagraphContent(
                text="My recent work has focused on Python and API service delivery.",
                evidence_ids=["ev-value"],
            )
        ],
        company_connection_paragraph=CoverLetterParagraphContent(
            text=(
                "I am particularly interested in Example Health because of its "
                "healthcare delivery focus."
            ),
            evidence_ids=["ev-company"],
        ),
        closing_paragraph=CoverLetterParagraphContent(
            text="Thank you for your time and consideration.",
            evidence_ids=["ev-close"],
        ),
        signature="Jane Doe",
    )

    output_path = tmp_path / "cover_letter_content_guard.docx"
    render_cover_letter(content, output_path)
    document = Document(output_path)
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "Jane Doe" in extracted
    assert "17 August 2026" in extracted
    assert "Dear Hiring Manager," in extracted
    assert (
        "I am writing to express my interest in the Backend Engineer role." in extracted
    )
    assert "My recent work has focused on Python and API service delivery." in extracted
    assert "Example Health because of its healthcare delivery focus" in extracted
    assert "Thank you for your time and consideration." in extracted
    assert "MASTER_CANDIDATE_PROFILE" not in extracted
    assert "Professional summary" not in extracted
    assert "AI Career Agent" not in extracted or "AI Career Agent" not in extracted


def test_cover_letter_renderer_emits_canonical_contact_hyperlinks(
    tmp_path: Path,
) -> None:
    content = CoverLetterDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            linkedin_url="https://www.linkedin.com/in/christianopeter/",
            github_url="https://github.com/chrixsaint/",
        ),
        date="18 August 2026",
        company="Example Health",
        recipient=CoverLetterRecipientContent(name="Hiring Team"),
        job_title="Backend Engineer",
        salutation="Dear Hiring Manager,",
        opening_paragraph=CoverLetterParagraphContent(
            text="I am writing to apply for the Backend Engineer role.",
            evidence_ids=["ev-open"],
        ),
        value_paragraphs=[],
        closing_paragraph=CoverLetterParagraphContent(
            text="Thank you for your consideration.",
            evidence_ids=["ev-close"],
        ),
        signature="Jane Doe",
    )
    output_path = tmp_path / "cover_letter_links.docx"

    render_cover_letter(content, output_path)
    document = Document(output_path)
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)
    targets = {
        relationship.target_ref
        for relationship in document.part.rels.values()
        if relationship.reltype.endswith("/hyperlink")
    }

    assert "LinkedIn: linkedin.com/in/christianopeter" in extracted
    assert "GitHub: github.com/chrixsaint" in extracted
    assert "https://www.linkedin.com/in/christianopeter/" in targets
    assert "https://github.com/chrixsaint/" in targets


def test_document_generator_uses_cover_letter_renderer_for_cover_letter_docx(
    tmp_path: Path, monkeypatch: object
) -> None:
    import app.services.assistance.document_generator as doc_generator_module

    job = _job_snapshot(
        company="Example Health",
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
    calls: list[tuple[CoverLetterDocumentContent, Path]] = []

    def fake_render(
        content: CoverLetterDocumentContent, output_path: str | Path
    ) -> Path:
        calls.append((content, Path(output_path)))
        assert isinstance(content, CoverLetterDocumentContent)
        assert Path(output_path).name == "cover_letter.docx"
        doc = Document()
        doc.add_paragraph(content.salutation or "")
        doc.add_paragraph(content.opening_paragraph.text)
        doc.save(output_path)
        return Path(output_path)

    monkeypatch.setattr(doc_generator_module, "render_cover_letter", fake_render)

    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        document_plan=plan,
    )

    assert calls
    assert (
        calls[0][0].header.candidate_name == MASTER_CANDIDATE_PROFILE.contact.full_name
    )
    assert result["cover_letter_path"].name == "cover_letter.docx"
    assert result["cover_letter_path"].exists()
    assert "cover_letter.docx" in str(calls[0][1])
