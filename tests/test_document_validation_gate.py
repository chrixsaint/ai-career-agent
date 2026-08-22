from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter

from app.services.assistance.document_validation_gate import (
    FinalDocumentValidationError,
    ValidationFailureCode,
    _normalized,
    require_valid_final_document,
    validate_final_document,
)
from app.services.assistance.master_application_generation import (
    generate_master_first_documents,
)
from app.services.assistance.master_loader import (
    MasterDocumentType,
    load_approved_master,
)
from app.services.assistance.master_registry import ApprovedMasterDomain
from tests.test_master_first_generation import _backend_job

ROOT = Path(__file__).resolve().parents[1]


def test_unicode_nonbreaking_hyphen_normalizes_to_ascii_hyphen() -> None:
    assert _normalized("full\u2011stack and on\u2011call") == "full-stack and on-call"


def test_non_equivalent_text_is_not_hidden_by_hyphen_normalization() -> None:
    assert _normalized("full\u2011stack") != _normalized("backend")
    assert _normalized("on\u2011call") != _normalized("on site")


def _run_generation(tmp_path: Path) -> dict[str, object]:
    return generate_master_first_documents(_backend_job(), output_root=tmp_path)


def test_real_master_first_documents_pass_final_gate(tmp_path: Path) -> None:
    result = _run_generation(tmp_path)

    # Passing no longer depends on hitting the exact page count: it only
    # requires no genuine structural/content hard failure.
    assert result["resume_validation"].passed is True
    assert result["cover_letter_validation"].passed is True
    assert result["resume_validation"].page_count is not None
    assert result["cover_letter_validation"].page_count is not None


def test_unresolved_placeholder_fails(tmp_path: Path) -> None:
    result = _run_generation(tmp_path)
    resume = result["resume"].output_path
    document = Document(resume)
    document.paragraphs[1].runs[0].text = "[ROLE TITLE]"
    document.save(resume)
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=ROOT,
    )

    validation = validate_final_document(
        snapshot=snapshot,
        mutation=result["resume"].model_copy(
            update={"replacements": {"ROLE TITLE": "Junior Backend Engineer"}}
        ),
        docx_path=resume,
        pdf_path=result["resume_pdf"],
    )
    assert validation.passed is False
    assert any(
        failure.code == ValidationFailureCode.PLACEHOLDER_UNRESOLVED
        for failure in validation.hard_failures
    )


def test_locked_docx_change_fails(tmp_path: Path) -> None:
    result = _run_generation(tmp_path)
    resume = result["resume"].output_path
    document = Document(resume)
    document.paragraphs[5].runs[0].text += " unauthorized"
    document.save(resume)
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=ROOT,
    )

    validation = validate_final_document(
        snapshot=snapshot,
        mutation=result["resume"],
        docx_path=resume,
        pdf_path=result["resume_pdf"],
    )
    assert validation.passed is False
    assert any(
        failure.code == ValidationFailureCode.LOCKED_CONTENT_CHANGED
        for failure in validation.hard_failures
    )


def test_wrong_master_identity_fails(tmp_path: Path) -> None:
    result = _run_generation(tmp_path)
    wrong_snapshot = load_approved_master(
        ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH,
        MasterDocumentType.RESUME,
        repo_root=ROOT,
    )
    validation = validate_final_document(
        snapshot=wrong_snapshot,
        mutation=result["resume"],
        docx_path=result["resume"].output_path,
        pdf_path=result["resume_pdf"],
    )
    assert validation.passed is False
    assert any(
        failure.code == ValidationFailureCode.MASTER_IDENTITY_MISMATCH
        for failure in validation.hard_failures
    )


def test_invalid_page_count_warns_but_does_not_fail(tmp_path: Path) -> None:
    result = _run_generation(tmp_path)
    resume_pdf = result["resume_pdf"]

    # Append an extra blank page so the page count deviates from the master
    # contract while every real paragraph of text is still present in the
    # PDF text, isolating a page-count-only deviation from a content mismatch.
    from pypdf import PdfReader

    reader = PdfReader(resume_pdf)
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_blank_page(width=612, height=792)
    overflowed_pdf = tmp_path / "overflowed-resume.pdf"
    with open(overflowed_pdf, "wb") as handle:
        writer.write(handle)

    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=ROOT,
    )
    validation = validate_final_document(
        snapshot=snapshot,
        mutation=result["resume"],
        docx_path=result["resume"].output_path,
        pdf_path=overflowed_pdf,
    )

    assert validation.passed is True
    assert validation.page_count == 3
    assert validation.expected_page_count == 2
    assert not any(
        failure.code == ValidationFailureCode.PAGE_COUNT_INVALID
        for failure in validation.hard_failures
    )
    assert any("PAGE_COUNT_WARNING" in warning for warning in validation.warnings)


def test_final_gate_raises_structured_error(tmp_path: Path) -> None:
    result = _run_generation(tmp_path)
    with pytest.raises(FinalDocumentValidationError):
        require_valid_final_document(
            snapshot=load_approved_master(
                ApprovedMasterDomain.SOFTWARE_ENGINEERING,
                MasterDocumentType.RESUME,
                repo_root=ROOT,
            ),
            mutation=result["resume"],
            docx_path=result["resume"].output_path,
            pdf_path=tmp_path / "missing.pdf",
        )
