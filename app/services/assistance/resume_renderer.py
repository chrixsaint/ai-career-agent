"""Lock-step DOCX resume renderer for the D3.1 content contract.

This renderer consumes structured content only. It does not read the master
profile, match job requirements, select content, or invoke external providers.
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.shared import Pt

from app.services.assistance.document_content import (
    ResumeDocumentContent,
    ResumeEducationContent,
    ResumeExperienceContent,
    ResumeProjectContent,
)
from app.services.assistance.docx_hyperlinks import add_external_hyperlink

A4_WIDTH_PT = 596
A4_HEIGHT_PT = 842
RIGHT_TAB_PT = A4_WIDTH_PT - 2 * 36


def _set_page_geometry(document: Document) -> None:
    """Use the observed A4 page size for the reference CVs."""
    section = document.sections[0]
    section.page_width = Pt(A4_WIDTH_PT)
    section.page_height = Pt(A4_HEIGHT_PT)
    section.top_margin = Pt(24)
    section.bottom_margin = Pt(24)
    section.left_margin = Pt(36)
    section.right_margin = Pt(36)


def _centered_paragraph(
    document: Document, text: str, *, bold: bool = False, size: int | None = None
) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run(text)
    if bold:
        run.bold = True
    if size is not None:
        run.font.size = Pt(size)
    return paragraph


def _bold_heading(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run(text)
    run.bold = True
    run.font.size = Pt(11)


def _contact_line(content: ResumeDocumentContent) -> str:
    parts: list[str] = []
    if content.header.location:
        parts.append(content.header.location)
    if content.header.phone:
        parts.append(content.header.phone)
    if content.header.email:
        parts.append(content.header.email)
    if content.header.linkedin_url:
        parts.append(content.header.linkedin_url)
    if content.header.github_url:
        parts.append(content.header.github_url)
    return " | ".join(parts)


def _add_contact_line(document: Document, content: ResumeDocumentContent) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    parts = [
        item
        for item in [
            content.header.location,
            content.header.phone,
            content.header.email,
        ]
        if item
    ]
    if parts:
        paragraph.add_run(" | ".join(parts))
    links = [
        ("LinkedIn: ", content.header.linkedin_url, "linkedin.com/in/christianopeter"),
        ("GitHub: ", content.header.github_url, "github.com/chrixsaint"),
    ]
    visible_links = [item for item in links if item[1]]
    if visible_links:
        if parts:
            paragraph.add_run(" | ")
        for index, (label, target, visible) in enumerate(visible_links):
            if index:
                paragraph.add_run(" | ")
            paragraph.add_run(label)
            add_external_hyperlink(paragraph, visible, target)


def _skill_text(skills: list[str]) -> str:
    return ", ".join(skill.strip() for skill in skills if skill and skill.strip())


def _add_bullet(
    paragraphs: list,
    text: str,
    *,
    keep_with_next: bool = False,
) -> None:
    paragraph = paragraphs.add_paragraph()
    paragraph.paragraph_format.keep_with_next = keep_with_next
    paragraph.paragraph_format.keep_together = True
    paragraph.style = "List Bullet"
    paragraph.add_run(text)


def _add_right_aligned_line(
    document: Document,
    left_text: str,
    right_text: str,
    *,
    bold_left: bool = False,
    italic_right: bool = False,
    keep_with_next: bool = False,
    keep_together: bool = False,
) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.keep_with_next = keep_with_next
    paragraph.paragraph_format.keep_together = keep_together
    paragraph.paragraph_format.tab_stops.add_tab_stop(
        Pt(RIGHT_TAB_PT), WD_TAB_ALIGNMENT.RIGHT
    )
    left_run = paragraph.add_run(left_text)
    left_run.bold = bold_left
    if right_text:
        paragraph.add_run("\t")
        right_run = paragraph.add_run(right_text)
        right_run.italic = italic_right


def _experience_line(experience: ResumeExperienceContent) -> str:
    date_text = ""
    if experience.start_date or experience.end_date:
        date_text = " - ".join(
            part
            for part in [experience.start_date, experience.end_date]
            if part and part.strip()
        )
    organization = experience.organization.strip()
    if date_text:
        return f"{organization}\t{date_text}"
    return organization


def _experience_role_line(experience: ResumeExperienceContent) -> str:
    role = experience.title.strip()
    location = experience.location.strip() if experience.location else ""
    if role and location:
        return f"{role}\t{location}"
    return role or location


def _render_education_entry(
    document: Document, education: ResumeEducationContent
) -> None:
    month_names = [
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ]

    def format_month(value: str | None) -> str | None:
        if value is None:
            return None
        year, separator, month = value.partition("-")
        if separator and len(year) == 4 and len(month) == 2:
            month_index = int(month)
            if 1 <= month_index <= 12:
                return f"{month_names[month_index - 1]} {year}"
        return value

    date_text = " – ".join(
        part
        for part in [
            format_month(education.start_date),
            format_month(education.end_date),
        ]
        if part
    )
    _add_right_aligned_line(
        document,
        education.degree
        if education.field_of_study.lower() in education.degree.lower()
        else f"{education.degree} / {education.field_of_study}",
        date_text,
        keep_with_next=True,
    )
    _add_right_aligned_line(
        document,
        education.institution,
        education.location or "",
        keep_together=True,
    )


def _render_project_entry(document: Document, project: ResumeProjectContent) -> None:
    _add_right_aligned_line(
        document,
        project.name,
        project.status or "",
        keep_with_next=True,
    )
    if project.description:
        description = document.add_paragraph(project.description)
        description.paragraph_format.keep_with_next = True
    for bullet in project.bullets:
        _add_bullet(document, bullet.text)


def _render_experience_entry(
    document: Document, experience: ResumeExperienceContent
) -> None:
    date_text = " – ".join(
        part
        for part in [experience.start_date, experience.end_date]
        if part and part.strip()
    )
    _add_right_aligned_line(
        document,
        experience.organization,
        date_text,
        bold_left=True,
        italic_right=True,
        keep_with_next=True,
    )
    _add_right_aligned_line(
        document,
        experience.title,
        experience.location or "",
        bold_left=True,
        keep_with_next=True,
    )
    for bullet in experience.bullets:
        _add_bullet(document, bullet.text)


def render_resume(content: ResumeDocumentContent, output_path: str | Path) -> Path:
    """Render the structured resume content to a DOCX file.

    The result follows the observed single-page A4 CV structure used by the
    reference PDFs: centered candidate header, summary, skills, experience,
    education, and certificate/language items in a consistent reading order.
    """
    document = Document()
    _set_page_geometry(document)

    name = content.header.candidate_name.strip()
    title = content.header.target_title or content.target_title or ""
    _centered_paragraph(document, name.upper(), bold=True, size=20)
    if title:
        _centered_paragraph(document, title.upper(), bold=True, size=11)
    if (
        _contact_line(content)
        or content.header.linkedin_url
        or content.header.github_url
    ):
        _add_contact_line(document, content)

    document.add_paragraph()

    if content.professional_summary:
        _bold_heading(document, "PROFESSIONAL SUMMARY")
        document.add_paragraph(content.professional_summary)

    if content.technical_skills:
        _bold_heading(document, "TECHNICAL SKILLS")
        for group in content.technical_skills:
            text = _skill_text(group.items)
            if text:
                document.add_paragraph(text)

    if content.professional_experience:
        _bold_heading(document, "PROFESSIONAL EXPERIENCE")
        for experience in content.professional_experience:
            _render_experience_entry(document, experience)

    if content.projects:
        _bold_heading(document, "PROJECTS")
        for project in content.projects:
            _render_project_entry(document, project)

    if content.education:
        _bold_heading(document, "EDUCATION")
        for education in content.education:
            _render_education_entry(document, education)

    if content.certifications:
        _bold_heading(document, "CERTIFICATIONS")
        for index, item in enumerate(content.certifications):
            text = item.name
            if item.issuer:
                text = f"{text}: {item.issuer}"
            if item.issue_date:
                text = f"{text} ({item.issue_date})"
            _add_bullet(
                document,
                text,
                keep_with_next=index < len(content.certifications) - 1,
            )

    if content.professional_training:
        _bold_heading(document, "PROFESSIONAL TRAINING")
        for index, item in enumerate(content.professional_training):
            text = item.name
            if item.issuer:
                text = f"{text}: {item.issuer}"
            if item.issue_date:
                text = f"{text} ({item.issue_date})"
            _add_bullet(
                document,
                text,
                keep_with_next=index < len(content.professional_training) - 1,
            )

    if content.safety_credentials:
        _bold_heading(document, "SAFETY CREDENTIALS")
        for index, item in enumerate(content.safety_credentials):
            text = item.name
            if item.issuer:
                text = f"{text}: {item.issuer}"
            if item.issue_date:
                text = f"{text} ({item.issue_date})"
            _add_bullet(
                document,
                text,
                keep_with_next=index < len(content.safety_credentials) - 1,
            )

    if content.languages:
        if document.paragraphs:
            document.paragraphs[-1].paragraph_format.keep_with_next = True
        _bold_heading(document, "LANGUAGES")
        for index, item in enumerate(content.languages):
            language_line = f"{item.language} ({item.proficiency})"
            _add_bullet(
                document,
                language_line,
                keep_with_next=index < len(content.languages) - 1,
            )

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
    return path


__all__ = ["render_resume"]
