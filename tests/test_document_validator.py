from __future__ import annotations

from pathlib import Path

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
from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.document_validator import (
    DocumentValidationIssue,
    DocumentValidationResult,
    ValidationSeverity,
    validate_cover_letter_document,
    validate_rendered_docx,
    validate_resume_document,
)
from app.services.assistance.job_analysis import (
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


def _resume_content() -> ResumeDocumentContent:
    return ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            location="Remote",
            github_url="https://github.com/jane",
        ),
        professional_summary="Experienced backend engineer with product and API work.",
        technical_skills=[
            ResumeSkillGroupContent(
                label="Technical Skills",
                items=["Python", "FastAPI", "PostgreSQL"],
                evidence_ids=["ev_skill_python", "ev_skill_fastapi"],
            )
        ],
        professional_experience=[
            ResumeExperienceContent(
                organization="Example Health",
                title="Backend Engineer",
                location="Remote",
                start_date="2024-01",
                end_date="2025-01",
                bullets=[
                    ResumeBulletContent(
                        text="Built API services for healthcare workflows.",
                        evidence_ids=["ev_skill_fastapi"],
                    )
                ],
                evidence_ids=["ev_skill_fastapi"],
            )
        ],
        projects=[
            ResumeProjectContent(
                name="AI Career Agent",
                description="Built a Python job matching workflow.",
                bullets=[
                    ResumeBulletContent(
                        text="Created Python-backed workflow for job matching.",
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


def _cover_letter_content() -> CoverLetterDocumentContent:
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
                    "My work on API-driven services has focused on Python and FastAPI."
                ),
                evidence_ids=["ev_skill_fastapi"],
            )
        ],
        company_connection_paragraph=CoverLetterParagraphContent(
            text=(
                "The work at Example Health on improving access to healthcare "
                "aligns with my experience in practical technical delivery."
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


def test_valid_resume_document_passes() -> None:
    result = validate_resume_document(_resume_content())
    assert result.passed is True
    assert result.issues == []


def test_valid_cover_letter_document_passes() -> None:
    result = validate_cover_letter_document(_cover_letter_content())
    assert result.passed is True
    assert result.issues == []


def test_missing_candidate_name_fails() -> None:
    content = _resume_content()
    content.header.candidate_name = ""
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "resume.header.candidate_name" for issue in result.issues
    )


def test_missing_summary_fails() -> None:
    content = _resume_content()
    content.professional_summary = ""
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(issue.check_id == "resume.summary.present" for issue in result.issues)


def test_wrong_resume_section_order_fails() -> None:
    content = _resume_content()
    content.projects = []
    content.professional_experience = []
    content.education = [
        ResumeEducationContent(
            institution="Example University",
            degree="B.Sc.",
            field_of_study="Computer Science",
            start_date="2018",
            end_date="2022",
            evidence_ids=["ev_edu_bsc"],
        )
    ]
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(issue.check_id == "resume.structure.sections" for issue in result.issues)


def test_duplicate_resume_entries_are_detected() -> None:
    content = _resume_content()
    content.professional_experience.append(content.professional_experience[0])
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(issue.check_id == "resume.duplicate_entries" for issue in result.issues)


def test_malformed_experience_dates_fail() -> None:
    content = _resume_content()
    content.professional_experience[0].start_date = "not-a-date"
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "resume.experience.date_format" for issue in result.issues
    )


def test_end_date_before_start_date_fails() -> None:
    content = _resume_content()
    content.professional_experience[0].start_date = "2025-01"
    content.professional_experience[0].end_date = "2024-12"
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "resume.experience.date_order" for issue in result.issues
    )


def test_unsupported_docker_claim_fails() -> None:
    content = _resume_content()
    content.technical_skills[0].items = ["Docker"]
    content.technical_skills[0].evidence_ids = []
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "resume.unsupported_requirement" for issue in result.issues
    )


def test_verified_fastapi_claim_passes_when_evidence_exists() -> None:
    content = _resume_content()
    result = validate_resume_document(content)
    assert (
        any(
            issue.check_id == "resume.unsupported_requirement"
            for issue in result.issues
        )
        is False
    )


def test_unknown_evidence_id_fails() -> None:
    content = _resume_content()
    content.professional_experience[0].bullets[0].evidence_ids = ["unknown-id"]
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "resume.evidence.unknown_id" for issue in result.issues
    )


def test_missing_evidence_provenance_on_factual_bullet_fails() -> None:
    content = _resume_content()
    content.professional_experience[0].bullets[0].evidence_ids = []
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(issue.check_id == "resume.evidence.missing" for issue in result.issues)


def test_fabricated_pmp_certification_fails() -> None:
    content = _resume_content()
    content.certifications = [
        {
            "name": "PMP Certified",
            "issuer": "PMI",
            "issue_date": "2024-01",
            "evidence_ids": [],
        }
    ]
    result = validate_resume_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "resume.certification.fabricated" for issue in result.issues
    )


def test_company_specific_paragraph_without_source_references_fails() -> None:
    content = _cover_letter_content()
    content.company_connection_paragraph = CoverLetterParagraphContent(
        text="Example Health is a strong mission-driven company.",
        evidence_ids=["ev_skill_fastapi"],
        source_references=[],
    )
    result = validate_cover_letter_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "cover_letter.company.source_references"
        for issue in result.issues
    )


def test_company_specific_paragraph_with_valid_sources_passes() -> None:
    result = validate_cover_letter_document(_cover_letter_content())
    assert result.passed is True


def test_fallback_company_research_text_fails_if_leaked() -> None:
    content = _cover_letter_content()
    content.company_connection_paragraph = CoverLetterParagraphContent(
        text="No public company research was available for this local opportunity.",
        evidence_ids=["ev_skill_fastapi"],
        source_references=["local generation fallback"],
    )
    result = validate_cover_letter_document(content)
    assert result.passed is False
    assert any(
        issue.check_id == "cover_letter.company.research_status"
        for issue in result.issues
    )


def test_cover_letter_without_company_research_passes() -> None:
    content = _cover_letter_content()
    content.company_connection_paragraph = None
    result = validate_cover_letter_document(content)
    assert result.passed is True


def test_generated_docx_missing_required_section_fails(tmp_path: Path) -> None:
    content = _resume_content()
    content.professional_experience = []
    output_path = tmp_path / "invalid.docx"
    render_resume(content, output_path)
    result = validate_rendered_docx(output_path, document_type="resume")
    assert result.passed is False
    assert any(
        issue.check_id == "resume.docx.section_missing" for issue in result.issues
    )


def test_generated_docx_with_correct_structure_passes(tmp_path: Path) -> None:
    output_path = tmp_path / "valid.docx"
    render_resume(_resume_content(), output_path)
    result = validate_rendered_docx(output_path, document_type="resume")
    assert result.passed is True


def test_validator_is_deterministic() -> None:
    first = validate_resume_document(_resume_content())
    second = validate_resume_document(_resume_content())
    assert first == second


def test_validator_does_not_mutate_input() -> None:
    content = _resume_content()
    snapshot = content.model_dump(mode="json")
    validate_resume_document(content)
    assert content.model_dump(mode="json") == snapshot


def test_generator_integration_exposes_validation_result(tmp_path: Path) -> None:
    job = JobSnapshot(
        id="job-1",
        company="Example Health",
        job_title="Backend Engineer",
        source="test",
        job_url="https://example.com/jobs/1",
        original_url="https://example.com/jobs/1",
        location="Remote",
        remote_status=True,
        employment_type="full_time",
        original_description="Test job description.",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    generator = DocumentGenerator(output_root=tmp_path)
    result = generator.generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
    )
    assert "validation" in result
    assert isinstance(result["validation"], DocumentValidationResult)
    assert result["validation"].passed is True


def test_document_validation_result_model_has_expected_fields() -> None:
    issue = DocumentValidationIssue(
        check_id="resume.summary.present",
        severity=ValidationSeverity.ERROR,
        document_type="resume",
        message="Missing summary.",
        section="professional_summary",
    )
    result = DocumentValidationResult(
        document_type="resume",
        passed=False,
        issues=[issue],
    )
    assert result.passed is False
    assert result.issues[0].check_id == "resume.summary.present"
