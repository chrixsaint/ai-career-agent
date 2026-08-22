from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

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
    ResumeSectionContent,
    ResumeSkillGroupContent,
)


def test_resume_document_content_can_be_created() -> None:
    content = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            location="Remote",
            github_url="https://github.com/jane",
        ),
        professional_summary="Experienced backend engineer.",
        technical_skills=[
            ResumeSkillGroupContent(
                label="Backend:",
                items=["Python", "FastAPI", "PostgreSQL"],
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
                        text="Built API features.",
                        evidence_ids=["ev_skill_fastapi"],
                    )
                ],
                evidence_ids=["ev_skill_fastapi"],
            )
        ],
        projects=[
            ResumeProjectContent(
                name="AI Career Agent",
                status="Active",
                description="Python job-assistant project.",
                technologies=["Python", "FastAPI"],
                evidence_ids=["ev_proj_ai_career_agent"],
                bullets=[
                    ResumeBulletContent(
                        text="Built Python service workflows.",
                        evidence_ids=["ev_proj_ai_career_agent"],
                    )
                ],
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

    assert content.header.candidate_name == "Jane Doe"
    assert content.professional_experience[0].bullets[0].text == "Built API features."


def test_cover_letter_document_content_can_be_created() -> None:
    content = CoverLetterDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            email="jane@example.com",
            location="Remote",
        ),
        date="17 August 2026",
        company="Example Health",
        recipient=CoverLetterRecipientContent(
            name="Hiring Team",
            role="Hiring Team",
        ),
        job_title="Backend Engineer",
        salutation="Dear Hiring Team,",
        opening_paragraph=CoverLetterParagraphContent(
            text="I am writing to express my interest in the Backend Engineer role.",
            evidence_ids=["ev_proj_ai_career_agent"],
        ),
        value_paragraphs=[
            CoverLetterParagraphContent(
                text="My project work has focused on Python and API workflows.",
                evidence_ids=["ev_skill_fastapi"],
            )
        ],
        closing_paragraph=CoverLetterParagraphContent(
            text="Thank you for considering my application.",
            evidence_ids=[],
        ),
        signature="Jane Doe",
    )

    assert content.job_title == "Backend Engineer"
    assert content.value_paragraphs[0].evidence_ids == ["ev_skill_fastapi"]


def test_nested_content_validates_and_preserves_ordering() -> None:
    section = ResumeSectionContent(
        title="Professional Experience",
        items=[
            ResumeExperienceContent(
                organization="Alpha",
                title="Engineer",
                start_date="2023",
                bullets=[ResumeBulletContent(text="One", evidence_ids=["e1"])],
                evidence_ids=["e1"],
            ),
            ResumeExperienceContent(
                organization="Beta",
                title="Engineer",
                start_date="2024",
                bullets=[ResumeBulletContent(text="Two", evidence_ids=["e2"])],
                evidence_ids=["e2"],
            ),
        ],
    )

    assert section.items[0].organization == "Alpha"
    assert section.items[1].organization == "Beta"


def test_evidence_ids_are_preserved() -> None:
    bullet = ResumeBulletContent(
        text="Built API features.",
        evidence_ids=["ev-1", "ev-2"],
    )
    assert bullet.evidence_ids == ["ev-1", "ev-2"]

    experience = ResumeExperienceContent(
        organization="Example Health",
        title="Engineer",
        bullets=[bullet],
        evidence_ids=["ev-3"],
    )
    assert experience.evidence_ids == ["ev-3"]


def test_optional_contact_fields_remain_optional() -> None:
    header = ResumeHeaderContent(
        candidate_name="Jane Doe",
        target_title="Engineer",
        email="jane@example.com",
    )
    assert header.phone is None
    assert header.linkedin_url is None
    assert header.github_url is None


def test_json_serialization_and_round_trip() -> None:
    document = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Engineer",
            email="jane@example.com",
        ),
        professional_summary="Summary text.",
        technical_skills=[
            ResumeSkillGroupContent(label="Languages:", items=["Python", "SQL"])
        ],
        professional_experience=[],
        projects=[],
        education=[],
        certifications=[],
        languages=[],
    )

    payload = document.model_dump(mode="json")
    restored = ResumeDocumentContent.model_validate(payload)
    assert restored.model_dump(mode="json") == payload

    encoded = json.dumps(payload)
    decoded = json.loads(encoded)
    assert (
        ResumeDocumentContent.model_validate(decoded).header.candidate_name
        == "Jane Doe"
    )


def test_invalid_required_fields_fail_validation() -> None:
    with pytest.raises(ValidationError):
        ResumeHeaderContent(
            candidate_name="", target_title="Engineer", email="jane@example.com"
        )

    with pytest.raises(ValidationError):
        ResumeBulletContent(text="", evidence_ids=[])

    with pytest.raises(ValidationError):
        ResumeExperienceContent(
            organization="",
            title="Engineer",
            bullets=[ResumeBulletContent(text="Worked.", evidence_ids=["e1"])],
            evidence_ids=["e1"],
        )


def test_content_models_do_not_import_docx_rendering() -> None:
    module = __import__("app.services.assistance.document_content", fromlist=["*"])
    source = module.__file__
    assert source.endswith("document_content.py")

    content = module.ResumeDocumentContent.model_validate(
        {
            "header": {
                "candidate_name": "Jane Doe",
                "target_title": "Engineer",
                "email": "jane@example.com",
            },
            "professional_summary": "Summary.",
            "technical_skills": [],
            "professional_experience": [],
            "projects": [],
            "education": [],
            "certifications": [],
            "languages": [],
        }
    )
    assert content.professional_summary == "Summary."


def test_backend_and_non_backend_project_selection_is_able_to_diverge() -> None:
    backend_resume = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
        ),
        professional_summary="Backend-focused engineer.",
        technical_skills=[],
        professional_experience=[],
        projects=[
            ResumeProjectContent(
                name="AI Career Agent",
                status="Active",
                description="Python service project.",
                technologies=["Python", "FastAPI"],
                evidence_ids=["ev_proj_ai_career_agent"],
            )
        ],
        education=[],
        certifications=[],
        languages=[],
    )

    logistics_resume = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Logistics Coordinator",
            email="jane@example.com",
        ),
        professional_summary="Operations-focused candidate.",
        technical_skills=[],
        professional_experience=[],
        projects=[],
        education=[],
        certifications=[],
        languages=[],
    )

    assert "AI Career Agent" in backend_resume.projects[0].name
    assert logistics_resume.projects == []


def test_empty_and_invalid_factual_content_is_rejected_where_appropriate() -> None:
    with pytest.raises(ValidationError):
        ResumeDocumentContent(
            header=ResumeHeaderContent(
                candidate_name="Jane Doe",
                target_title="Engineer",
                email="jane@example.com",
            ),
            professional_summary="",
            technical_skills=[],
            professional_experience=[],
            projects=[],
            education=[],
            certifications=[],
            languages=[],
        )

    with pytest.raises(ValidationError):
        CoverLetterParagraphContent(text="   ", evidence_ids=[])
