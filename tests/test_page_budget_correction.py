"""Regression tests for the page-count warning behavior and the PDF hyphen-wrap
extraction tolerance.

Scope: production behavior of `generate_master_first_documents` and
`document_validation_gate`. Page count is a post-generation quality signal,
never a generation hard stop; no master DOCX is ever modified, and every
other structural/content integrity rule remains a hard failure.
"""

from __future__ import annotations

import subprocess
from hashlib import sha256
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfReader, PdfWriter

from app.services.assistance.document_validation_gate import (
    ValidationFailureCode,
    _docx_pdf_consistent,
    _paragraph_present_in_pdf_text,
    validate_final_document,
)
from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
)
from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.master_application_generation import (
    generate_master_first_documents,
)
from app.services.assistance.master_loader import (
    MasterDocumentType,
    load_approved_master,
)
from app.services.assistance.master_mutation import (
    MutationPlan,
    MutationPolicy,
    mutate_master,
)
from app.services.assistance.master_registry import (
    ApprovedMasterDomain,
    approved_master_registry,
)

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = tuple(approved_master_registry(ROOT))


def _item(name: str) -> RequirementItem:
    return RequirementItem(name=name, priority=RequirementPriority.REQUIRED)


def _job(
    case_id: str,
    title: str,
    *,
    company: str = "Example Company",
    responsibilities: tuple[str, ...] = (),
) -> JobSnapshot:
    return JobSnapshot(
        id=f"page-warning-{case_id}",
        company=company,
        job_title=title,
        source="page_warning_fixture",
        job_url=f"https://page-warning.test/{case_id}",
        original_url=f"https://page-warning.test/{case_id}",
        location="Bucharest, Romania",
        original_description="Deterministic page-warning fixture.",
        requirements=JobRequirements(
            responsibilities=[_item(v) for v in responsibilities],
            required_skills=[_item(v) for v in ("Python", "FastAPI", "PostgreSQL")],
            technologies=[_item(v) for v in ("Python", "FastAPI", "PostgreSQL")],
        ),
    )


def _classification(domain: ApprovedMasterDomain) -> ClassificationResult:
    return ClassificationResult(
        selected_domain=domain,
        classification_status=ClassificationStatus.DOMAIN_SELECTED,
        responsibility_summary="Verified vacancy responsibilities.",
        strongest_matching_evidence=("ev_test",),
        transferable_only=False,
        classification_explanation="Test classification result.",
    )


# --- 1: a 2+ page cover letter is generated with a page-count warning -------


def test_long_title_cover_letter_generates_with_page_count_warning(
    tmp_path: Path,
) -> None:
    # A long, real vacancy title (no shortening is ever applied) legitimately
    # pushes this cover letter beyond its 1-page contract.
    job = _job(
        "long-title-cover-letter",
        "Full Stack Cloud Native Developer - Digital Manufacturing (5+ Years)",
        company="SAP",
        responsibilities=("Develop backend services and REST APIs",),
    )
    result = generate_master_first_documents(job, output_root=tmp_path)

    assert result["cover_letter_validation"].passed is True
    assert result["cover_letter_validation"].page_count is not None
    assert result["cover_letter_validation"].page_count > 1
    assert any(
        "PAGE_COUNT_WARNING" in warning
        for warning in result["cover_letter_validation"].warnings
    )
    assert result["cover_letter"].output_path.is_file()
    assert result["cover_letter_pdf"].is_file()


# --- 2: a 3+ page resume is generated with a page-count warning -------------


def test_resume_exceeding_two_pages_generates_with_page_count_warning(
    tmp_path: Path,
) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Software Engineer",
            "PRIMARY VACANCY FOCUS": "Develop backend services and REST APIs",
            "ROLE ALIGNMENT": "the vacancy's software and data workflow requirements",
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    output_path = tmp_path / "resume.docx"
    mutation = mutate_master(snapshot, plan, output_path)

    # Force a 3-page PDF by appending two extra blank pages to the real
    # render, so the DOCX/PDF text-consistency check still sees every
    # paragraph of real content while the page count legitimately exceeds
    # the 2-page contract.
    subprocess.run(
        [
            "soffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(tmp_path),
            str(output_path),
        ],
        check=True,
        capture_output=True,
    )
    reader = PdfReader(tmp_path / "resume.pdf")
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_blank_page(width=612, height=792)
    overflowed_pdf = tmp_path / "overflowed-resume.pdf"
    with open(overflowed_pdf, "wb") as handle:
        writer.write(handle)

    validation = validate_final_document(
        snapshot=snapshot,
        mutation=mutation,
        docx_path=output_path,
        pdf_path=overflowed_pdf,
    )

    assert validation.passed is True
    assert validation.page_count == 3
    assert validation.expected_page_count == 2
    assert any("PAGE_COUNT_WARNING" in warning for warning in validation.warnings)
    assert not any(
        failure.code == ValidationFailureCode.PAGE_COUNT_INVALID
        for failure in validation.hard_failures
    )


# --- 3: DOCX/PDF correspondence remains a hard requirement ------------------


def test_docx_pdf_mismatch_remains_a_hard_failure_regardless_of_page_count(
    tmp_path: Path,
) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(
        domain, MasterDocumentType.COVER_LETTER, repo_root=ROOT
    )
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.COVER_LETTER,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Junior SWE",
            "DATE": "21 August 2026",
            "COMPANY NAME": "Example Company",
            "ROLE ALIGNMENT": "the vacancy's software and data workflow requirements",
            "COMPANY ALIGNMENT": (
                "the vacancy's stated responsibilities at Example Company"
            ),
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    output_path = tmp_path / "cover_letter.docx"
    mutation = mutate_master(snapshot, plan, output_path)

    # A PDF with no correspondence to the DOCX content at all: the exact
    # page count matches, but every paragraph of real text is missing.
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    unrelated_pdf = tmp_path / "unrelated.pdf"
    with open(unrelated_pdf, "wb") as handle:
        writer.write(handle)

    validation = validate_final_document(
        snapshot=snapshot,
        mutation=mutation,
        docx_path=output_path,
        pdf_path=unrelated_pdf,
    )

    assert validation.passed is False
    assert any(
        failure.code == ValidationFailureCode.DOCX_PDF_MISMATCH
        for failure in validation.hard_failures
    )


# --- 4: locked master content remains protected -----------------------------


def test_locked_content_change_remains_a_hard_failure(tmp_path: Path) -> None:
    job = _job(
        "locked-content-check",
        "Junior SWE",
        responsibilities=("Develop backend services and REST APIs",),
    )
    result = generate_master_first_documents(job, output_root=tmp_path)
    resume_path = result["resume"].output_path
    document = Document(resume_path)
    document.paragraphs[5].runs[0].text += " unauthorized"
    document.save(resume_path)

    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=ROOT,
    )
    validation = validate_final_document(
        snapshot=snapshot,
        mutation=result["resume"],
        docx_path=resume_path,
        pdf_path=result["resume_pdf"],
    )
    assert validation.passed is False
    assert any(
        failure.code == ValidationFailureCode.LOCKED_CONTENT_CHANGED
        for failure in validation.hard_failures
    )


# --- 5: placeholder-only mutation remains enforced --------------------------


def test_unknown_placeholder_mutation_remains_rejected(tmp_path: Path) -> None:
    from app.services.assistance.master_mutation import (
        MasterMutationError,
        MutationErrorCode,
    )

    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={"NOT AN APPROVED PLACEHOLDER": "value"},
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert error.value.code in {
        MutationErrorCode.PLACEHOLDER_NOT_IN_MASTER,
        MutationErrorCode.PLACEHOLDER_NOT_ALLOWED,
        MutationErrorCode.UNKNOWN_PLACEHOLDER,
    }


# --- 6: no master DOCX is modified -------------------------------------------


def test_no_master_files_are_modified_by_generation(tmp_path: Path) -> None:
    registry = approved_master_registry(ROOT)
    before = {
        path: sha256(path.read_bytes()).hexdigest()
        for master in registry.values()
        for path in (master.resume_path, master.cover_letter_path)
    }

    job = _job(
        "hash-check",
        "Full Stack Cloud Native Developer - Digital Manufacturing (5+ Years)",
        company="SAP",
        responsibilities=("Develop backend services and REST APIs",),
    )
    generate_master_first_documents(job, output_root=tmp_path)

    after = {path: sha256(path.read_bytes()).hexdigest() for path in before}
    assert after == before


# --- hyphen-wrap PDF extraction artifact tolerance (retained from Fix 2) ----


def test_data_informed_hyphen_wrap_extraction_is_accepted() -> None:
    assert _paragraph_present_in_pdf_text(
        "supports data-informed decisions", "supports data- informed decisions"
    )


def test_multi_stage_hyphen_wrap_extraction_is_accepted() -> None:
    assert _paragraph_present_in_pdf_text(
        "coordinate multi-stage processes", "coordinate multi- stage processes"
    )


def test_data_informed_vs_data_protection_remains_rejected() -> None:
    assert not _paragraph_present_in_pdf_text(
        "supports data-informed decisions", "supports data-protection decisions"
    )


def test_multi_stage_vs_multi_step_remains_rejected() -> None:
    assert not _paragraph_present_in_pdf_text(
        "coordinate multi-stage processes", "coordinate multi-step processes"
    )


def test_docx_pdf_consistent_uses_paragraph_helper(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("data-informed and process-focused work.")
    docx_path = tmp_path / "sample.docx"
    doc.save(docx_path)

    subprocess.run(
        [
            "soffice",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(tmp_path),
            str(docx_path),
        ],
        check=True,
        capture_output=True,
    )
    pdf_path = tmp_path / "sample.pdf"
    assert _docx_pdf_consistent(docx_path, pdf_path)


# --- no legacy generation path was reintroduced ------------------------------


def test_no_legacy_generation_path_is_reintroduced() -> None:
    source = Path(
        ROOT / "app/services/assistance/master_application_generation.py"
    ).read_text(encoding="utf-8")
    assert "DocumentGenerator" not in source
    assert "document_generator" not in source


def test_placeholder_page_budget_module_was_removed() -> None:
    assert not (ROOT / "app/services/assistance/placeholder_page_budget.py").is_file()
