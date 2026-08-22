from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import pytest

from app.services.assistance.document_inspector import (
    DocumentInspectionError,
    compare_documents,
    inspect_document,
    render_markdown_specification,
    write_inspection_report,
)

ROOT = Path(__file__).resolve().parents[1]
RESUME_REFERENCE = ROOT / "docs/training/resume_revised.docx"
COVER_LETTER_REFERENCE = ROOT / "docs/training/cover_letter_revised.docx"

pytestmark = pytest.mark.skipif(
    not (RESUME_REFERENCE.is_file() and COVER_LETTER_REFERENCE.is_file()),
    reason="Reference DOCX fixtures are not present in this workspace.",
)


def _hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def test_inspector_opens_resume_reference_and_reports_core_properties() -> None:
    spec = inspect_document(RESUME_REFERENCE)

    assert spec["schema_version"] == "1.0"
    assert spec["sections"], "sections must be reported"
    assert spec["paragraphs"], "paragraphs must be reported"
    assert spec["runs"], "runs must be reported"
    assert spec["styles"], "styles must be reported"
    assert spec["structural_observations"], "headings must be detected"
    assert isinstance(spec["tables"], list)
    assert isinstance(spec["hyperlinks"], list)


def test_inspector_opens_cover_letter_reference_and_reports_core_properties() -> None:
    spec = inspect_document(COVER_LETTER_REFERENCE)

    assert spec["sections"]
    assert spec["paragraphs"]
    assert spec["runs"]
    assert spec["styles"]


def test_inspector_never_modifies_resume_source_file() -> None:
    before = _hash(RESUME_REFERENCE)
    inspect_document(RESUME_REFERENCE)
    after = _hash(RESUME_REFERENCE)

    assert before == after


def test_inspector_never_modifies_cover_letter_source_file() -> None:
    before = _hash(COVER_LETTER_REFERENCE)
    inspect_document(COVER_LETTER_REFERENCE)
    after = _hash(COVER_LETTER_REFERENCE)

    assert before == after


def test_write_inspection_report_produces_valid_json_and_markdown(
    tmp_path: Path,
) -> None:
    before = _hash(RESUME_REFERENCE)

    paths = write_inspection_report(RESUME_REFERENCE, tmp_path)

    assert _hash(RESUME_REFERENCE) == before
    assert paths["json"].is_file()
    assert paths["markdown"].is_file()

    spec = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert spec["source_file"] == str(RESUME_REFERENCE)

    markdown = paths["markdown"].read_text(encoding="utf-8")
    assert markdown.startswith("# Document Format Inspection")
    assert "## Limitations" in markdown


def test_write_inspection_report_uses_document_stem_directory(tmp_path: Path) -> None:
    paths = write_inspection_report(RESUME_REFERENCE, tmp_path)

    assert paths["json"].parent.name == "resume_revised"
    assert paths["json"].parent == tmp_path / "resume_revised"


def test_render_markdown_specification_reports_measurable_facts_not_opinions() -> None:
    spec = inspect_document(RESUME_REFERENCE)
    markdown = render_markdown_specification(spec)

    assert "Looks professional" not in markdown
    assert "## Page and Section Settings" in markdown
    assert "## Structural Observations" in markdown


def test_undeterminable_page_count_is_explicitly_marked_not_guessed() -> None:
    spec = inspect_document(RESUME_REFERENCE)

    assert spec["document"]["docx_declared_page_information"] == (
        "requires_rendered_pdf_validation"
    )
    reasons = [item["reason"] for item in spec["limitations"]]
    assert any("rendered" in reason.lower() for reason in reasons)


def test_compare_documents_reports_differences_between_distinct_files() -> None:
    result = compare_documents(RESUME_REFERENCE, COVER_LETTER_REFERENCE)

    assert result["result"] == "DIFFERENCES"
    assert result["differences"]


def test_compare_documents_reports_pass_for_identical_structure() -> None:
    result = compare_documents(RESUME_REFERENCE, RESUME_REFERENCE)

    assert result["result"] == "PASS"
    assert result["differences"] == []


def test_missing_file_raises_clear_inspection_error(tmp_path: Path) -> None:
    with pytest.raises(DocumentInspectionError, match="does not exist"):
        inspect_document(tmp_path / "missing.docx")


def test_non_docx_file_raises_clear_inspection_error(tmp_path: Path) -> None:
    text_file = tmp_path / "not_a_document.txt"
    text_file.write_text("hello", encoding="utf-8")

    with pytest.raises(DocumentInspectionError, match="not a .docx"):
        inspect_document(text_file)


def test_corrupt_docx_raises_clear_inspection_error(tmp_path: Path) -> None:
    corrupt = tmp_path / "corrupt.docx"
    corrupt.write_bytes(b"not a real docx archive")

    with pytest.raises(DocumentInspectionError, match="could not be opened"):
        inspect_document(corrupt)


def test_inspector_module_is_isolated_from_generation_pipeline() -> None:
    source = Path(ROOT / "app/services/assistance/document_inspector.py").read_text(
        encoding="utf-8"
    )

    for forbidden in (
        "document_generator",
        "master_application_generation",
        "master_mutation",
        "document_validation_gate",
        "domain_classifier",
    ):
        assert forbidden not in source
