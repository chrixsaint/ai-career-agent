"""Phase 3.5 register for legacy document-generation paths.

This module is an audit/isolation boundary only. It does not dispatch, replace,
or disable the legacy generator. The active production route remains explicitly
classified as legacy until the later master-first integration phase.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict


class LegacyPathCategory(str, Enum):
    """Classification of discovered document-related paths."""

    AUTHORITATIVE_PRODUCTION_PATH = "AUTHORITATIVE_PRODUCTION_PATH"
    LEGACY_PRODUCTION_PATH = "LEGACY_PRODUCTION_PATH"
    LEGACY_ISOLATED = "LEGACY_ISOLATED"
    LEGACY_TEST_UTILITY = "LEGACY_TEST_UTILITY"
    SHARED_INFRASTRUCTURE = "SHARED_INFRASTRUCTURE"
    DEAD_CODE_CANDIDATE = "DEAD_CODE_CANDIDATE"


class LegacyConflictType(str, Enum):
    """Governance conflict exposed by a legacy path."""

    DOMAIN_SELECTION_BYPASS = "DOMAIN_SELECTION_BYPASS"
    FRESH_DOCUMENT_SYNTHESIS = "FRESH_DOCUMENT_SYNTHESIS"
    LOCKED_CONTENT_REWRITE = "LOCKED_CONTENT_REWRITE"
    MASTER_BYPASS = "MASTER_BYPASS"
    PLACEHOLDER_BYPASS = "PLACEHOLDER_BYPASS"
    RENDERER_BYPASS = "RENDERER_BYPASS"
    PDF_BYPASS = "PDF_BYPASS"
    OUTPUT_PATH_RISK = "OUTPUT_PATH_RISK"
    DUPLICATE_PRODUCTION_PATH = "DUPLICATE_PRODUCTION_PATH"
    LEGACY_TEST_ONLY = "LEGACY_TEST_ONLY"


class LegacyGenerationPath(BaseModel):
    """One traced path/function and its future disposition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str
    symbol: str
    callers: tuple[str, ...]
    category: LegacyPathCategory
    conflicts: tuple[LegacyConflictType, ...]
    output: str
    disposition: str


LEGACY_GENERATION_PATHS: tuple[LegacyGenerationPath, ...] = (
    LegacyGenerationPath(
        path="app/cli/assistance.py",
        symbol="main",
        callers=("assistance CLI entrypoint",),
        category=LegacyPathCategory.AUTHORITATIVE_PRODUCTION_PATH,
        conflicts=(),
        output=(
            "generated/generated/applications/<application_id>/resume.docx "
            "and cover_letter.docx"
        ),
        disposition=(
            "Current production entrypoint: requirement extraction, Phase 1.5 "
            "classification, approved master loading, and Phase 3 mutation."
        ),
    ),
    LegacyGenerationPath(
        path="app/services/assistance/document_generator.py",
        symbol="DocumentGenerator.generate_application_documents",
        callers=("legacy tests", "generate_from_job_file compatibility helper"),
        category=LegacyPathCategory.LEGACY_ISOLATED,
        conflicts=(
            LegacyConflictType.DOMAIN_SELECTION_BYPASS,
            LegacyConflictType.FRESH_DOCUMENT_SYNTHESIS,
            LegacyConflictType.LOCKED_CONTENT_REWRITE,
            LegacyConflictType.MASTER_BYPASS,
            LegacyConflictType.PLACEHOLDER_BYPASS,
            LegacyConflictType.RENDERER_BYPASS,
        ),
        output=(
            "generated/generated/applications/<application_id>/resume.docx "
            "and cover_letter.docx"
        ),
        disposition=(
            "Retain only for compatibility tests and migration work; production "
            "CLI cannot call this path."
        ),
    ),
    LegacyGenerationPath(
        path="app/services/assistance/resume_renderer.py",
        symbol="render_resume",
        callers=("DocumentGenerator", "renderer tests"),
        category=LegacyPathCategory.SHARED_INFRASTRUCTURE,
        conflicts=(LegacyConflictType.FRESH_DOCUMENT_SYNTHESIS,),
        output="caller-provided DOCX path",
        disposition=(
            "Keep; later master-first code must not use it to rebuild an approved "
            "master."
        ),
    ),
    LegacyGenerationPath(
        path="app/services/assistance/cover_letter_renderer.py",
        symbol="render_cover_letter",
        callers=("DocumentGenerator", "renderer tests"),
        category=LegacyPathCategory.SHARED_INFRASTRUCTURE,
        conflicts=(LegacyConflictType.FRESH_DOCUMENT_SYNTHESIS,),
        output="caller-provided DOCX path",
        disposition=(
            "Keep; later master-first code must preserve the approved DOCX structure."
        ),
    ),
    LegacyGenerationPath(
        path="app/services/assistance/pdf_finalization.py",
        symbol="PdfFinalizer.finalize_application",
        callers=("app/cli/assistance.py finalize-pdf", "PDF finalization tests"),
        category=LegacyPathCategory.SHARED_INFRASTRUCTURE,
        conflicts=(LegacyConflictType.PDF_BYPASS,),
        output="generated/generated/applications/<application_id>/*.pdf",
        disposition="Keep; Phase 4 will add hard PDF acceptance validation.",
    ),
    LegacyGenerationPath(
        path="tests/test_task5b_bullet_rewriting.py",
        symbol="DocumentGenerator._rewrite_resume_bullet",
        callers=("legacy regression tests",),
        category=LegacyPathCategory.LEGACY_TEST_UTILITY,
        conflicts=(LegacyConflictType.LOCKED_CONTENT_REWRITE,),
        output="test-only structured content",
        disposition=(
            "Keep as legacy regression coverage; never expose through the "
            "master-first path."
        ),
    ),
)


def legacy_generation_paths() -> tuple[LegacyGenerationPath, ...]:
    """Return the immutable Phase 3.5 conflict register."""
    return LEGACY_GENERATION_PATHS


__all__ = [
    "LEGACY_GENERATION_PATHS",
    "LegacyConflictType",
    "LegacyGenerationPath",
    "LegacyPathCategory",
    "legacy_generation_paths",
]
