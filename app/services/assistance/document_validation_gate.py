"""Deterministic Phase 4 DOCX/PDF final approval gate."""

from __future__ import annotations

import re
import shutil
import subprocess
from collections.abc import Iterable
from enum import Enum
from pathlib import Path

from docx import Document
from pydantic import BaseModel, ConfigDict

from app.services.assistance.master_loader import (
    MasterDocumentType,
    MasterSnapshot,
)
from app.services.assistance.master_mutation import (
    MutationResult,
    snapshot_mutated_document,
)


class ValidationFailureCode(str, Enum):
    DOCX_MISSING = "DOCX_MISSING"
    PDF_MISSING = "PDF_MISSING"
    MASTER_IDENTITY_MISMATCH = "MASTER_IDENTITY_MISMATCH"
    LOCKED_CONTENT_CHANGED = "LOCKED_CONTENT_CHANGED"
    PLACEHOLDER_UNRESOLVED = "PLACEHOLDER_UNRESOLVED"
    DOCX_STRUCTURE_INVALID = "DOCX_STRUCTURE_INVALID"
    PDF_RENDER_FAILED = "PDF_RENDER_FAILED"
    PAGE_COUNT_INVALID = "PAGE_COUNT_INVALID"
    PDF_CONTENT_MISSING = "PDF_CONTENT_MISSING"
    DOCX_PDF_MISMATCH = "DOCX_PDF_MISMATCH"
    OUTPUT_PATH_INVALID = "OUTPUT_PATH_INVALID"


class ValidationFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: ValidationFailureCode
    message: str
    section: str | None = None
    expected: str | None = None
    actual: str | None = None


class FinalDocumentValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    document_type: MasterDocumentType
    domain: str
    master_version: str
    master_hash: str
    passed: bool
    hard_failures: tuple[ValidationFailure, ...] = ()
    warnings: tuple[str, ...] = ()
    page_count: int | None = None
    expected_page_count: int
    locked_content_valid: bool = False
    placeholders_valid: bool = False
    structure_valid: bool = False
    formatting_valid: bool = False
    pdf_valid: bool = False
    docx_pdf_consistent: bool = False


class FinalDocumentValidationError(RuntimeError):
    """Raised when a final document fails any hard Phase 4 rule."""

    def __init__(self, failures: Iterable[ValidationFailure]) -> None:
        self.failures = tuple(failures)
        super().__init__(
            "; ".join(f"{item.code}: {item.message}" for item in self.failures)
        )


def _normalized(text: str) -> str:
    # LibreOffice/PDF extraction canonicalizes U+2011 to ASCII hyphen.
    return " ".join(text.replace("\u2011", "-").split()).strip()


def _pdf_info(pdf_path: Path) -> tuple[int, str]:
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo is None:
        raise RuntimeError("pdfinfo is unavailable")
    output = subprocess.run(
        [pdfinfo, str(pdf_path)], check=True, capture_output=True, text=True
    ).stdout
    pages = re.search(r"^Pages:\s+(\d+)", output, re.MULTILINE)
    size = re.search(r"^Page size:\s+(.+)$", output, re.MULTILINE)
    if pages is None:
        raise RuntimeError("PDF page count was not reported")
    return int(pages.group(1)), size.group(1).strip() if size else ""


def _pdf_text(pdf_path: Path) -> str:
    pdftotext = shutil.which("pdftotext")
    if pdftotext is None:
        raise RuntimeError("pdftotext is unavailable")
    return subprocess.run(
        [pdftotext, "-layout", str(pdf_path), "-"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _preserved_placeholders(document_type: MasterDocumentType) -> frozenset[str]:
    if document_type == MasterDocumentType.RESUME:
        return frozenset({"PRIMARY VACANCY FOCUS", "ROLE ALIGNMENT"})
    if document_type == MasterDocumentType.COVER_LETTER:
        return frozenset({"ROLE ALIGNMENT", "COMPANY ALIGNMENT"})
    return frozenset()


def _unresolved_placeholders(
    docx_path: Path, *, document_type: MasterDocumentType | None = None
) -> list[str]:
    text = "\n".join(paragraph.text for paragraph in Document(docx_path).paragraphs)
    unresolved = sorted(set(re.findall(r"\[[^\[\]\r\n]+\]", text)))
    if document_type is None:
        return unresolved
    preserved = _preserved_placeholders(document_type)
    return [item for item in unresolved if item.strip("[]") not in preserved]


def _paragraph_present_in_pdf_text(paragraph_text: str, pdf_text: str) -> bool:
    """Exact match, tolerating one PDF-inserted whitespace right after a hyphen.

    pdftotext can reconstruct an ordinary hyphenated word that wraps across a
    rendered line as "word- word" instead of "word-word". This is a PDF text
    extraction artifact, not a content difference, so a single optional
    whitespace character directly after each hyphen is tolerated. No other
    fuzziness is introduced: hyphens, punctuation, and case are all preserved,
    and every other character must still match exactly.
    """
    pattern = re.escape(paragraph_text).replace(r"\-", r"\-\s?")
    return re.search(pattern, pdf_text) is not None


def _docx_pdf_consistent(docx_path: Path, pdf_path: Path) -> bool:
    pdf_text = _normalized(_pdf_text(pdf_path))
    paragraphs = [
        _normalized(paragraph.text)
        for paragraph in Document(docx_path).paragraphs
        if _normalized(paragraph.text)
    ]
    return all(
        _paragraph_present_in_pdf_text(paragraph, pdf_text) for paragraph in paragraphs
    )


def validate_final_document(
    *,
    snapshot: MasterSnapshot,
    mutation: MutationResult,
    docx_path: Path,
    pdf_path: Path,
) -> FinalDocumentValidationResult:
    """Validate one mutated DOCX and its rendered PDF without changing either."""
    failures: list[ValidationFailure] = []
    warnings: list[str] = []
    expected_pages = snapshot.formatting.required_page_count
    output_root = docx_path.resolve()
    if "standards" in {parent.name for parent in output_root.parents}:
        failures.append(
            ValidationFailure(
                code=ValidationFailureCode.OUTPUT_PATH_INVALID,
                message="Generated output is inside standards/.",
            )
        )
    if not docx_path.is_file():
        failures.append(
            ValidationFailure(
                code=ValidationFailureCode.DOCX_MISSING,
                message="Validated DOCX does not exist.",
            )
        )
    if not pdf_path.is_file():
        failures.append(
            ValidationFailure(
                code=ValidationFailureCode.PDF_MISSING,
                message="Rendered PDF does not exist.",
            )
        )
    if (
        mutation.domain != snapshot.domain
        or mutation.document_type != snapshot.document_type
    ):
        failures.append(
            ValidationFailure(
                code=ValidationFailureCode.MASTER_IDENTITY_MISMATCH,
                message="Mutation result does not match the approved master snapshot.",
            )
        )
    if mutation.source_hash != snapshot.source_hash:
        failures.append(
            ValidationFailure(
                code=ValidationFailureCode.MASTER_IDENTITY_MISMATCH,
                message="Mutation source hash does not match the approved master.",
            )
        )

    locked_valid = False
    placeholders_valid = False
    structure_valid = False
    formatting_valid = False
    pdf_valid = False
    consistent = False
    page_count: int | None = None

    if docx_path.is_file():
        unresolved = _unresolved_placeholders(
            docx_path,
            document_type=snapshot.document_type,
        )
        placeholders_valid = not unresolved
        if unresolved:
            failures.append(
                ValidationFailure(
                    code=ValidationFailureCode.PLACEHOLDER_UNRESOLVED,
                    message="Required placeholders remain unresolved.",
                    actual=", ".join(unresolved),
                )
            )
        try:
            restored = snapshot_mutated_document(
                snapshot,
                docx_path,
                mutation.validation_original_runs,
            )
            locked_valid = restored.locked_content_hash == snapshot.locked_content_hash
            structure_valid = locked_valid
            formatting_valid = restored.formatting == snapshot.formatting
        except Exception as error:
            failures.append(
                ValidationFailure(
                    code=ValidationFailureCode.LOCKED_CONTENT_CHANGED,
                    message=f"Locked-content snapshot failed: {error}",
                )
            )
        if not locked_valid:
            failures.append(
                ValidationFailure(
                    code=ValidationFailureCode.LOCKED_CONTENT_CHANGED,
                    message="Locked content differs from the approved master.",
                )
            )
        if not structure_valid:
            failures.append(
                ValidationFailure(
                    code=ValidationFailureCode.DOCX_STRUCTURE_INVALID,
                    message="DOCX structure differs from the approved master.",
                )
            )
        if not formatting_valid:
            failures.append(
                ValidationFailure(
                    code=ValidationFailureCode.DOCX_STRUCTURE_INVALID,
                    message=(
                        "DOCX formatting contract differs from the approved master."
                    ),
                )
            )

    if pdf_path.is_file():
        try:
            page_count, _ = _pdf_info(pdf_path)
            pdf_valid = page_count == expected_pages
            if not pdf_valid:
                # Page count is a post-generation quality signal, not a hard
                # generation stop: it is reported as a warning, never as a
                # failure, and it never blocks the DOCX/PDF consistency check.
                warnings.append(
                    "PAGE_COUNT_WARNING: expected "
                    f"{expected_pages} page(s), observed {page_count} page(s)."
                )
            if docx_path.is_file():
                consistent = _docx_pdf_consistent(docx_path, pdf_path)
                if not consistent:
                    failures.append(
                        ValidationFailure(
                            code=ValidationFailureCode.DOCX_PDF_MISMATCH,
                            message="Meaningful DOCX text is missing from the PDF.",
                        )
                    )
        except Exception as error:
            failures.append(
                ValidationFailure(
                    code=ValidationFailureCode.PDF_RENDER_FAILED,
                    message=f"PDF validation failed: {error}",
                )
            )

    return FinalDocumentValidationResult(
        document_type=snapshot.document_type,
        domain=snapshot.domain.value,
        master_version=snapshot.master_version,
        master_hash=snapshot.source_hash,
        passed=not failures,
        hard_failures=tuple(failures),
        warnings=tuple(warnings),
        page_count=page_count,
        expected_page_count=expected_pages,
        locked_content_valid=locked_valid,
        placeholders_valid=placeholders_valid,
        structure_valid=structure_valid,
        formatting_valid=formatting_valid,
        pdf_valid=pdf_valid,
        docx_pdf_consistent=consistent,
    )


def require_valid_final_document(
    **kwargs: object,
) -> FinalDocumentValidationResult:
    result = validate_final_document(**kwargs)
    if not result.passed:
        raise FinalDocumentValidationError(result.hard_failures)
    return result


__all__ = [
    "FinalDocumentValidationError",
    "FinalDocumentValidationResult",
    "ValidationFailure",
    "ValidationFailureCode",
    "require_valid_final_document",
    "validate_final_document",
]
