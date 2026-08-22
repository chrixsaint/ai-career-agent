from pathlib import Path

from docx import Document

from app.services.assistance.docx_pdf_diagnostic import diagnose_docx_pdf


def test_diagnostic_reports_docx_paragraphs_pdf_pages_and_token_differences(
    tmp_path: Path,
) -> None:
    docx = tmp_path / "document.docx"
    pdf = tmp_path / "document.pdf"
    document = Document()
    document.add_paragraph("Hello [ROLE TITLE]")
    document.save(docx)
    pdf.write_bytes(b"not a real pdf")

    # Patch extraction dependencies to isolate reporting.
    import app.services.assistance.docx_pdf_diagnostic as module

    module._pdf_info = lambda _path: (1, "612 x 792 pts")
    module._pdf_text = lambda _path: "Hello World"
    report = diagnose_docx_pdf(
        docx_path=docx,
        pdf_path=pdf,
        document_type="cover_letter",
        domain="software_engineering",
        master_path=Path("standards/software_engineering/master_cover_letter.docx"),
        master_version="1",
        master_hash="hash",
        mutated_placeholders=("ROLE TITLE",),
    )

    assert report["pdf"]["page_count"] == 1
    assert report["docx"]["paragraphs"][0]["paragraph_index"] == 0
    assert "[ROLE" in report["docx_only_tokens"]
    assert report["normalization"]["punctuation"] == "preserved"
    assert report["mutated_placeholders"] == ("ROLE TITLE",)
