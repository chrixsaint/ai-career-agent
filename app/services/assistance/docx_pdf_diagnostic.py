"""Read-only DOCX/PDF mismatch diagnostics for Phase 4 failures."""

from __future__ import annotations

import re
from pathlib import Path

from docx import Document

from app.services.assistance.document_validation_gate import (
    _normalized,
    _pdf_info,
    _pdf_text,
)


def _tokens(text: str) -> list[str]:
    return re.findall(r"\S+", _normalized(text))


def diagnose_docx_pdf(
    *,
    docx_path: Path,
    pdf_path: Path,
    document_type: str,
    domain: str,
    master_path: Path | None = None,
    master_version: str | None = None,
    master_hash: str | None = None,
    mutated_placeholders: tuple[str, ...] = (),
) -> dict[str, object]:
    """Return deterministic DOCX/PDF comparison details without mutation."""
    document = Document(docx_path)
    docx_entries = [
        {
            "paragraph_index": index,
            "scope": "body",
            "text": _normalized(paragraph.text),
            "runs": [run.text for run in paragraph.runs],
        }
        for index, paragraph in enumerate(document.paragraphs)
        if _normalized(paragraph.text)
    ]
    pdf_page_count, pdf_page_size = _pdf_info(pdf_path)
    pdf_text = _pdf_text(pdf_path)
    docx_text = "\n".join(entry["text"] for entry in docx_entries)
    docx_tokens = _tokens(docx_text)
    pdf_tokens = _tokens(pdf_text)
    pdf_token_set = set(pdf_tokens)
    docx_token_set = set(docx_tokens)
    return {
        "document_type": document_type,
        "domain": domain,
        "master": {
            "path": str(master_path) if master_path else None,
            "version": master_version,
            "hash": master_hash,
        },
        "mutated_placeholders": mutated_placeholders,
        "normalization": {
            "operation": "' '.join(text.split()).strip()",
            "whitespace": "collapses spaces, tabs, and line breaks to single spaces",
            "punctuation": "preserved",
            "unicode": "preserved",
            "hyphenation": "not altered",
            "case": "preserved",
            "paragraph_boundaries": "joined with spaces for PDF correspondence",
        },
        "pdf": {
            "page_count": pdf_page_count,
            "page_size": pdf_page_size,
            "text": _normalized(pdf_text),
        },
        "docx": {
            "paragraphs": docx_entries,
            "text": _normalized(docx_text),
        },
        "docx_only_tokens": sorted(docx_token_set - pdf_token_set),
        "pdf_only_tokens": sorted(pdf_token_set - docx_token_set),
        "validator_rule": (
            "every normalized DOCX paragraph must occur as a substring of "
            "normalized PDF text"
        ),
    }


__all__ = ["diagnose_docx_pdf"]
