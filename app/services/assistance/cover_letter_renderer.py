"""DOCX renderer for structured cover-letter content."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Pt

from app.services.assistance.document_content import CoverLetterDocumentContent
from app.services.assistance.docx_hyperlinks import add_external_hyperlink

# The python-docx default template's docDefaults apply 10pt space-after and
# 1.15 line spacing to every paragraph; across a full one-page business
# letter that overflows to a second page, so this renderer tightens both.
_PARAGRAPH_SPACE_AFTER_PT = 4
_LINE_SPACING = WD_LINE_SPACING.SINGLE


def _add_paragraph(
    document: Document, text: str, *, bold: bool = False, keep_with_next: bool = False
) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.keep_with_next = keep_with_next
    run = paragraph.add_run(text)
    if bold:
        run.bold = True


def _add_contact_block(document: Document, content: CoverLetterDocumentContent) -> None:
    header = content.header
    if header.candidate_name:
        _add_paragraph(
            document, header.candidate_name.strip(), bold=True, keep_with_next=True
        )
    if header.target_title:
        _add_paragraph(document, header.target_title.strip(), keep_with_next=True)
    contact_parts: list[str] = []
    if header.location:
        contact_parts.append(header.location.strip())
    if header.phone:
        contact_parts.append(header.phone.strip())
    if header.email:
        contact_parts.append(header.email.strip())
    paragraph = document.add_paragraph()
    if contact_parts:
        paragraph.add_run(" | ".join(contact_parts))
    links = [
        ("LinkedIn: ", header.linkedin_url, "linkedin.com/in/christianopeter"),
        ("GitHub: ", header.github_url, "github.com/chrixsaint"),
    ]
    visible_links = [item for item in links if item[1]]
    if visible_links:
        if contact_parts:
            paragraph.add_run(" | ")
        for index, (label, target, visible) in enumerate(visible_links):
            if index:
                paragraph.add_run(" | ")
            paragraph.add_run(label)
            add_external_hyperlink(paragraph, visible, target)
    document.add_paragraph()


def render_cover_letter(
    content: CoverLetterDocumentContent,
    output_path: str | Path,
) -> Path:
    """Render structured cover-letter content into a DOCX document."""
    document = Document()
    section = document.sections[0]
    section.top_margin = Pt(36)
    section.bottom_margin = Pt(36)
    section.left_margin = Pt(36)
    section.right_margin = Pt(36)
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    normal_format = document.styles["Normal"].paragraph_format
    normal_format.space_before = Pt(0)
    normal_format.space_after = Pt(_PARAGRAPH_SPACE_AFTER_PT)
    normal_format.line_spacing_rule = _LINE_SPACING

    _add_contact_block(document, content)

    if content.date:
        _add_paragraph(document, content.date.strip(), keep_with_next=True)
        document.add_paragraph()

    if content.recipient is not None:
        if content.recipient.name:
            _add_paragraph(
                document, content.recipient.name.strip(), keep_with_next=True
            )
        if content.recipient.role:
            _add_paragraph(
                document, content.recipient.role.strip(), keep_with_next=True
            )
        if content.company:
            _add_paragraph(document, content.company.strip(), keep_with_next=True)
        document.add_paragraph()
    elif content.company:
        _add_paragraph(document, content.company.strip(), keep_with_next=True)
        document.add_paragraph()

    if content.salutation:
        _add_paragraph(document, content.salutation.strip(), keep_with_next=True)

    _add_paragraph(document, content.opening_paragraph.text.strip())
    for value_paragraph in content.value_paragraphs:
        _add_paragraph(document, value_paragraph.text.strip())
    if content.company_connection_paragraph:
        _add_paragraph(document, content.company_connection_paragraph.text.strip())
    _add_paragraph(
        document, content.closing_paragraph.text.strip(), keep_with_next=True
    )

    blank_before_signature = document.add_paragraph()
    blank_before_signature.paragraph_format.keep_with_next = True
    _add_paragraph(document, "Sincerely,", keep_with_next=True)
    _add_paragraph(document, content.signature.strip())

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)
    return path


__all__ = ["render_cover_letter"]
