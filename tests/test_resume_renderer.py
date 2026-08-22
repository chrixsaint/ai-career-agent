from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT

from app.services.assistance.document_content import (
    ResumeBulletContent,
    ResumeDocumentContent,
    ResumeEducationContent,
    ResumeExperienceContent,
    ResumeHeaderContent,
    ResumeLanguageContent,
    ResumeProjectContent,
    ResumeSkillGroupContent,
)
from app.services.assistance.resume_renderer import render_resume


def _content() -> ResumeDocumentContent:
    return ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Backend Engineer",
            email="jane@example.com",
            phone="+1 555 123 4567",
            location="Remote",
            linkedin_url="https://www.linkedin.com/in/janedoe",
            github_url="https://github.com/janedoe",
        ),
        professional_summary=(
            "Experienced backend engineer with API and service delivery work."
        ),
        technical_skills=[
            ResumeSkillGroupContent(
                label="TECHNICAL SKILLS",
                items=["Python", "FastAPI", "PostgreSQL", "SQL"],
            )
        ],
        professional_experience=[
            ResumeExperienceContent(
                organization="Example Health",
                title="Backend Engineer",
                location="Remote",
                start_date="Jan 2024",
                end_date="Present",
                bullets=[
                    ResumeBulletContent(
                        text=(
                            "Built API services and data workflows for "
                            "healthcare operations."
                        ),
                        evidence_ids=["ev-1"],
                    ),
                    ResumeBulletContent(
                        text=(
                            "Validated reliability with project-based testing and "
                            "deployment support."
                        ),
                        evidence_ids=["ev-2"],
                    ),
                ],
                evidence_ids=["ev-3"],
            )
        ],
        projects=[
            ResumeProjectContent(
                name="AI Career Agent",
                status="Active",
                description="Local job discovery workflow for application tracking.",
                bullets=[
                    ResumeBulletContent(
                        text="Built automated job ingestion and matching workflows.",
                        evidence_ids=["ev-4"],
                    )
                ],
                technologies=["Python", "FastAPI"],
                evidence_ids=["ev-5"],
            )
        ],
        education=[
            ResumeEducationContent(
                institution="Example University",
                degree="B.Sc.",
                field_of_study="Computer Science",
                start_date="2018",
                end_date="2022",
                evidence_ids=["ev-6"],
            )
        ],
        certifications=[],
        languages=[],
    )


def test_resume_renderer_renders_candidate_and_sections(tmp_path: Path) -> None:
    output_path = tmp_path / "resume.docx"
    render_resume(_content(), output_path)

    document = Document(output_path)
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "JANE DOE" in extracted
    assert "BACKEND ENGINEER" in extracted
    assert "jane@example.com" in extracted
    assert "SUMMARY" in extracted
    assert "TECHNICAL SKILLS" in extracted
    assert "EXPERIENCE" in extracted
    assert "Example Health" in extracted
    assert "BACKEND ENGINEER" in extracted
    assert "Jan 2024" in extracted
    assert "Present" in extracted
    assert "AI Career Agent" in extracted
    assert "EDUCATION" in extracted
    assert "Example University" in extracted
    assert not document.tables


def test_resume_renderer_exposes_canonical_contact_links_as_visible_hyperlinks(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "resume_links.docx"
    content = _content().model_copy(
        update={
            "header": _content().header.model_copy(
                update={
                    "phone": "+40 732598205",
                    "linkedin_url": "https://www.linkedin.com/in/christianopeter/",
                    "github_url": "https://github.com/chrixsaint/",
                }
            )
        }
    )
    render_resume(content, output_path)

    document = Document(output_path)
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "+40 732598205" in extracted
    assert "christianochenehipeter@gmail.com" not in extracted
    assert "LinkedIn: linkedin.com/in/christianopeter" in extracted
    assert "GitHub: github.com/chrixsaint" in extracted

    targets = {
        relationship.target_ref: relationship.target_ref
        for relationship in document.part.rels.values()
        if relationship.reltype == RT.HYPERLINK
    }
    assert "https://www.linkedin.com/in/christianopeter/" in targets
    assert "https://github.com/chrixsaint/" in targets


def test_resume_renderer_uses_explicit_right_aligned_tab_stops(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "resume_tabs.docx"
    render_resume(_content(), output_path)

    document = Document(output_path)
    aligned = [
        paragraph
        for paragraph in document.paragraphs
        if "Example Health" in paragraph.text or "B.Sc." in paragraph.text
    ]

    assert aligned
    assert all(paragraph.paragraph_format.tab_stops for paragraph in aligned)
    assert all(
        round(tab.position.pt, 1) == 524.0
        for paragraph in aligned
        for tab in paragraph.paragraph_format.tab_stops
    )
    assert all(
        tab.alignment == WD_TAB_ALIGNMENT.RIGHT
        for paragraph in aligned
        for tab in paragraph.paragraph_format.tab_stops
    )


def test_resume_renderer_sets_safe_pagination_controls(tmp_path: Path) -> None:
    output_path = tmp_path / "resume_pagination_controls.docx"
    content = _content().model_copy(
        update={
            "languages": [
                ResumeLanguageContent(
                    language="English",
                    proficiency="Fluent",
                    evidence_ids=["ev-7"],
                ),
                ResumeLanguageContent(
                    language="Romanian",
                    proficiency="Beginner",
                    evidence_ids=["ev-8"],
                ),
            ]
        }
    )
    render_resume(content, output_path)

    document = Document(output_path)
    headings = {
        paragraph.text: paragraph
        for paragraph in document.paragraphs
        if paragraph.text
        in {
            "PROFESSIONAL SUMMARY",
            "TECHNICAL SKILLS",
            "PROFESSIONAL EXPERIENCE",
            "PROJECTS",
            "EDUCATION",
        }
    }
    assert all(
        paragraph.paragraph_format.keep_with_next for paragraph in headings.values()
    )

    paragraphs = document.paragraphs
    experience_index = next(
        index
        for index, paragraph in enumerate(paragraphs)
        if "Example Health" in paragraph.text
    )
    assert paragraphs[experience_index].paragraph_format.keep_with_next
    assert paragraphs[experience_index + 1].paragraph_format.keep_with_next
    assert paragraphs[experience_index + 2].paragraph_format.keep_together

    project_index = next(
        index
        for index, paragraph in enumerate(paragraphs)
        if paragraph.text.startswith("AI Career Agent")
    )
    assert paragraphs[project_index].paragraph_format.keep_with_next
    assert paragraphs[project_index + 1].paragraph_format.keep_with_next
    assert paragraphs[project_index + 2].paragraph_format.keep_together

    education_index = next(
        index
        for index, paragraph in enumerate(paragraphs)
        if "Example University" in paragraph.text
    )
    assert paragraphs[education_index - 1].paragraph_format.keep_with_next
    assert paragraphs[education_index].paragraph_format.keep_together

    languages_index = next(
        index
        for index, paragraph in enumerate(paragraphs)
        if paragraph.text == "LANGUAGES"
    )
    assert languages_index > 0
    assert paragraphs[languages_index - 1].paragraph_format.keep_with_next


def test_resume_renderer_uses_reference_a4_page_dimensions(tmp_path: Path) -> None:
    output_path = tmp_path / "resume_a4.docx"
    render_resume(_content(), output_path)

    section = Document(output_path).sections[0]

    assert section.page_width.pt == pytest.approx(596, abs=0.1)
    assert section.page_height.pt == pytest.approx(842, abs=0.1)


def test_resume_renderer_preserves_content_and_avoids_hidden_generation(
    tmp_path: Path,
) -> None:
    output_path = tmp_path / "resume_minimal.docx"
    content = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Junior Product Analyst",
            email="jane@example.com",
        ),
        professional_summary="One summary line.",
        technical_skills=[
            ResumeSkillGroupContent(
                label="CORE SKILLS", items=["Documentation", "Analysis"]
            )
        ],
        professional_experience=[
            ResumeExperienceContent(
                organization="Acme Labs",
                title="Analyst",
                start_date="2023",
                end_date="2024",
                bullets=[
                    ResumeBulletContent(
                        text="Worked on reporting and analysis.", evidence_ids=["e1"]
                    )
                ],
                evidence_ids=["e1"],
            )
        ],
        projects=[
            ResumeProjectContent(
                name="Case Tracker",
                description="Small workflow project.",
                bullets=[
                    ResumeBulletContent(
                        text="Built a small workflow tracker.", evidence_ids=["e2"]
                    )
                ],
                evidence_ids=["e2"],
            )
        ],
        education=[
            ResumeEducationContent(
                institution="State University",
                degree="B.A.",
                field_of_study="Business Analytics",
                start_date="2019",
                end_date="2023",
                evidence_ids=["e3"],
            )
        ],
        certifications=[],
        languages=[],
    )

    render_resume(content, output_path)
    document = Document(output_path)
    extracted = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert "JANE DOE" in extracted
    assert "JUNIOR PRODUCT ANALYST" in extracted
    assert "One summary line." in extracted
    assert "Documentation" in extracted
    assert "Acme Labs" in extracted
    assert "Case Tracker" in extracted
    assert "State University" in extracted
    assert "ALX" not in extracted
    assert "AI Career Agent" not in extracted
    assert "Present" not in extracted or "2024" in extracted


def test_resume_renderer_keeps_reference_structure_order(tmp_path: Path) -> None:
    output_path = tmp_path / "resume_structure.docx"
    render_resume(_content(), output_path)
    document = Document(output_path)
    texts = [p.text for p in document.paragraphs if p.text.strip()]

    assert texts[0].upper().startswith("JANE DOE")
    assert "BACKEND ENGINEER" in texts[1].upper()
    assert "jane@example.com" in texts[2].lower()
    assert "SUMMARY" in texts[3].upper()
    assert (
        "Experienced backend engineer with API and service delivery work." in texts[4]
    )
    assert "TECHNICAL SKILLS" in texts[5].upper()
    assert "Python, FastAPI, PostgreSQL, SQL" in texts[6]
    assert "EXPERIENCE" in texts[7].upper()
    assert "PROJECTS" in texts[12].upper()
    assert "EDUCATION" in texts[16].upper()


def test_resume_renderer_handles_missing_optional_fields(tmp_path: Path) -> None:
    output_path = tmp_path / "resume_missing.docx"
    content = ResumeDocumentContent(
        header=ResumeHeaderContent(
            candidate_name="Jane Doe",
            target_title="Engineer",
            email="jane@example.com",
        ),
        professional_summary="Summary text.",
        technical_skills=[],
        professional_experience=[
            ResumeExperienceContent(
                organization="Example Org",
                title="Engineer",
                bullets=[
                    ResumeBulletContent(text="Worked on systems.", evidence_ids=["e1"])
                ],
                evidence_ids=["e1"],
            )
        ],
        projects=[],
        education=[],
        certifications=[],
        languages=[],
    )

    render_resume(content, output_path)
    document = Document(output_path)
    extracted = "\n".join(p.text for p in document.paragraphs)

    assert "JANE DOE" in extracted
    assert "ENGINEER" in extracted
    assert "Summary text." in extracted
    assert "Example Org" in extracted
    assert "Working" not in extracted
