from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader

from app.services.assistance.cover_letter_renderer import render_cover_letter
from app.services.assistance.document_content import (
    CoverLetterDocumentContent,
    CoverLetterParagraphContent,
    CoverLetterRecipientContent,
    ResumeDocumentContent,
    ResumeHeaderContent,
    ResumeSkillGroupContent,
)
from app.services.assistance.resume_renderer import render_resume

LINKS = {
    "https://www.linkedin.com/in/christianopeter/",
    "https://github.com/chrixsaint/",
}


def _header() -> ResumeHeaderContent:
    return ResumeHeaderContent(
        candidate_name="Jane Doe",
        target_title="Backend Engineer",
        email="jane@example.com",
        phone="+40 732598205",
        location="Bucharest",
        linkedin_url="https://www.linkedin.com/in/christianopeter/",
        github_url="https://github.com/chrixsaint/",
    )


def _pdf_uris(pdf_path: Path) -> set[str]:
    uris: set[str] = set()
    for page in PdfReader(str(pdf_path)).pages:
        for annotation in page.get("/Annots", []):
            annotation_object = annotation.get_object()
            if annotation_object.get("/Subtype") != "/Link":
                continue
            action = annotation_object.get("/A")
            if action is not None and action.get_object().get("/S") == "/URI":
                uris.add(str(action.get_object().get("/URI")))
    return uris


def _docx_hyperlink_targets(docx_path: Path) -> set[str]:
    with zipfile.ZipFile(docx_path) as archive:
        relationship_name = next(
            name
            for name in archive.namelist()
            if name.endswith("word/_rels/document.xml.rels")
        )
        relationship_text = archive.read(relationship_name).decode()
    return {
        url
        for url in LINKS
        if f'Target="{url}"' in relationship_text
        and "relationships/hyperlink" in relationship_text
    }


def _known_pdf_hyperlink_limitation() -> str | None:
    completed = subprocess.run(
        ["libreoffice", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    version_text = completed.stdout.strip()
    if version_text.startswith("LibreOffice 7.3."):
        return (
            "LibreOffice 7.3 removes external DOCX hyperlink URI annotations "
            "during DOCX-to-PDF conversion."
        )
    return None


def _assert_pdf_links_or_converter_limitation(
    *, docx_path: Path, pdf_path: Path
) -> None:
    pdf_uris = _pdf_uris(pdf_path)
    if pdf_uris >= LINKS:
        return
    limitation = _known_pdf_hyperlink_limitation()
    if limitation is not None:
        pytest.skip(limitation)
    pytest.fail(
        "DOCX hyperlink relationships exist, but the installed converter "
        f"did not preserve PDF URI annotations: {sorted(pdf_uris)}"
    )


def _convert_to_pdf(docx_path: Path, output_directory: Path) -> Path:
    subprocess.run(
        [
            "libreoffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output_directory),
            str(docx_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return output_directory / f"{docx_path.stem}.pdf"


def test_resume_pdf_contains_canonical_link_annotations(tmp_path: Path) -> None:
    content = ResumeDocumentContent(
        header=_header(),
        professional_summary="Backend service delivery.",
        technical_skills=[
            ResumeSkillGroupContent(label="TECHNICAL SKILLS", items=["Python"])
        ],
    )
    docx_path = tmp_path / "resume.docx"
    render_resume(content, docx_path)
    pdf_path = _convert_to_pdf(docx_path, tmp_path)

    text = "\n".join(paragraph.text for paragraph in Document(docx_path).paragraphs)
    assert "linkedin.com/in/christianopeter" in text
    assert "github.com/chrixsaint" in text
    assert _docx_hyperlink_targets(docx_path) == LINKS
    assert any(
        (page.extract_text() or "").strip() for page in PdfReader(str(pdf_path)).pages
    )
    _assert_pdf_links_or_converter_limitation(
        docx_path=docx_path,
        pdf_path=pdf_path,
    )


def test_cover_letter_pdf_contains_canonical_link_annotations(tmp_path: Path) -> None:
    content = CoverLetterDocumentContent(
        header=_header(),
        company="Example Health",
        recipient=CoverLetterRecipientContent(name="Hiring Team"),
        job_title="Backend Engineer",
        salutation="Dear Hiring Manager,",
        opening_paragraph=CoverLetterParagraphContent(
            text="I am writing to apply for the Backend Engineer role."
        ),
        closing_paragraph=CoverLetterParagraphContent(
            text="Thank you for your consideration."
        ),
        signature="Jane Doe",
    )
    docx_path = tmp_path / "cover_letter.docx"
    render_cover_letter(content, docx_path)
    pdf_path = _convert_to_pdf(docx_path, tmp_path)

    text = "\n".join(paragraph.text for paragraph in Document(docx_path).paragraphs)
    assert "linkedin.com/in/christianopeter" in text
    assert "github.com/chrixsaint" in text
    assert _docx_hyperlink_targets(docx_path) == LINKS
    assert any(
        (page.extract_text() or "").strip() for page in PdfReader(str(pdf_path)).pages
    )
    _assert_pdf_links_or_converter_limitation(
        docx_path=docx_path,
        pdf_path=pdf_path,
    )
