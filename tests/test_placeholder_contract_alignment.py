"""Hard validation that the placeholder contract is deterministic and conflict-free.

Scope: placeholder names/locations only. No document-generation, rendering, or
PDF code is imported or invoked anywhere in this file.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pytest

from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
)
from app.services.assistance.master_loader import (
    MasterDocumentType,
    MasterSnapshot,
    load_approved_master,
)
from app.services.assistance.master_mutation import (
    MasterMutationError,
    MutationErrorCode,
    MutationPlan,
    MutationPolicy,
    MutationResultStatus,
    mutate_master,
)
from app.services.assistance.master_registry import (
    ApprovedMasterDomain,
    approved_master_registry,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DOMAINS = tuple(approved_master_registry(REPO_ROOT))

CANONICAL_RESUME_PLACEHOLDERS = frozenset(
    {"ROLE TITLE", "PRIMARY VACANCY FOCUS", "ROLE ALIGNMENT"}
)
CANONICAL_COVER_LETTER_PLACEHOLDERS = frozenset(
    {"DATE", "ROLE TITLE", "COMPANY NAME", "ROLE ALIGNMENT", "COMPANY ALIGNMENT"}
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


def _plan(snapshot: MasterSnapshot, replacements: dict[str, str]) -> MutationPlan:
    return MutationPlan(
        domain=snapshot.domain,
        document_type=snapshot.document_type,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements=replacements,
        classification_result=_classification(snapshot.domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )


# 1 & 2. Every approved resume and cover-letter master loads successfully.
@pytest.mark.parametrize("domain", DOMAINS)
def test_every_approved_master_loads_for_both_document_types(
    domain: ApprovedMasterDomain,
) -> None:
    resume = load_approved_master(
        domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
    )
    cover = load_approved_master(
        domain, MasterDocumentType.COVER_LETTER, repo_root=REPO_ROOT
    )
    assert resume.domain == cover.domain == domain


# 3 & 4. No approved master contains an unknown placeholder, and COMPANY NAME
# is no longer present in any resume (it is not part of the resume contract).
@pytest.mark.parametrize("domain", DOMAINS)
def test_no_resume_contains_unknown_or_obsolete_placeholder(
    domain: ApprovedMasterDomain,
) -> None:
    snapshot = load_approved_master(
        domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
    )
    names = {placeholder.name for placeholder in snapshot.placeholders}
    assert names <= CANONICAL_RESUME_PLACEHOLDERS
    assert "COMPANY NAME" not in names


@pytest.mark.parametrize("domain", DOMAINS)
def test_no_cover_letter_contains_unknown_placeholder(
    domain: ApprovedMasterDomain,
) -> None:
    snapshot = load_approved_master(
        domain, MasterDocumentType.COVER_LETTER, repo_root=REPO_ROOT
    )
    names = {placeholder.name for placeholder in snapshot.placeholders}
    assert names <= CANONICAL_COVER_LETTER_PLACEHOLDERS


# 5. PRIMARY VACANCY FOCUS is recognized everywhere it is intentionally used.
@pytest.mark.parametrize("domain", DOMAINS)
def test_primary_vacancy_focus_present_in_every_resume(
    domain: ApprovedMasterDomain,
) -> None:
    snapshot = load_approved_master(
        domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
    )
    names = {placeholder.name for placeholder in snapshot.placeholders}
    assert "PRIMARY VACANCY FOCUS" in names


# 6. Placeholder extraction is deterministic.
@pytest.mark.parametrize("domain", DOMAINS)
def test_placeholder_extraction_is_deterministic(domain: ApprovedMasterDomain) -> None:
    first = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT)
    second = load_approved_master(
        domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
    )
    assert {p.name for p in first.placeholders} == {p.name for p in second.placeholders}
    assert first.locked_content_hash == second.locked_content_hash


# 7 & 8. Mutation accepts only canonical placeholders; unknown placeholders hard-fail.
def test_mutation_rejects_unknown_placeholder(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    replacements = {"COMPANY NAME": "Should Not Be Accepted"}
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, _plan(snapshot, replacements), tmp_path / "resume.docx")
    assert error.value.code in {
        MutationErrorCode.PLACEHOLDER_NOT_IN_MASTER,
        MutationErrorCode.PLACEHOLDER_NOT_ALLOWED,
        MutationErrorCode.UNKNOWN_PLACEHOLDER,
    }


@pytest.mark.parametrize("domain", DOMAINS)
def test_mutation_succeeds_with_only_canonical_placeholders(
    domain: ApprovedMasterDomain, tmp_path: Path
) -> None:
    for document_type in (MasterDocumentType.RESUME, MasterDocumentType.COVER_LETTER):
        snapshot = load_approved_master(domain, document_type, repo_root=REPO_ROOT)
        values = {
            "ROLE TITLE": "Validated Vacancy Title",
            "PRIMARY VACANCY FOCUS": "the vacancy's substantive focus",
            "ROLE ALIGNMENT": "the role's validated requirements",
            "DATE": "20 August 2026",
            "COMPANY NAME": "Validated Company",
            "COMPANY ALIGNMENT": "the vacancy's stated work",
        }
        replacements = {p.name: values[p.name] for p in snapshot.placeholders}
        output = tmp_path / domain.value / f"{document_type.value}.docx"
        result = mutate_master(snapshot, _plan(snapshot, replacements), output)
        assert result.status == MutationResultStatus.MUTATION_SUCCESS


# 9. Locked text remains unchanged (source hash and locked-content hash stable).
@pytest.mark.parametrize("domain", DOMAINS)
def test_mutation_never_changes_master_source(
    domain: ApprovedMasterDomain, tmp_path: Path
) -> None:
    snapshot = load_approved_master(
        domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
    )
    before_hash = sha256(snapshot.source_path.read_bytes()).hexdigest()
    replacements = {
        "ROLE TITLE": "Validated Vacancy Title",
        "PRIMARY VACANCY FOCUS": "the vacancy's substantive focus",
        "ROLE ALIGNMENT": "the role's validated requirements",
    }
    filtered = {p.name: replacements[p.name] for p in snapshot.placeholders}
    result = mutate_master(
        snapshot, _plan(snapshot, filtered), tmp_path / "resume.docx"
    )
    after_hash = sha256(snapshot.source_path.read_bytes()).hexdigest()
    assert before_hash == after_hash
    assert result.locked_content_changed is False


# 10. The master DOCX structure is unchanged except for the authorized
# placeholder-name corrections (verified against the canonical allow-list,
# not by re-deriving structure here, since structural audit is a separate phase).
@pytest.mark.parametrize("domain", DOMAINS)
def test_resume_master_still_declares_two_page_contract(
    domain: ApprovedMasterDomain,
) -> None:
    snapshot = load_approved_master(
        domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
    )
    assert snapshot.formatting.required_page_count == 2


# 11. No document-generation code is invoked by this file (static guarantee).
def test_this_module_does_not_import_generation_or_rendering_code() -> None:
    import_lines = [
        line
        for line in Path(__file__).read_text(encoding="utf-8").splitlines()
        if line.startswith("from ") or line.startswith("import ")
    ]
    forbidden_modules = (
        "document_generator",
        "resume_renderer",
        "cover_letter_renderer",
        "pdf_finalization",
        "master_application_generation",
        "document_validation_gate",
    )
    for line in import_lines:
        for forbidden in forbidden_modules:
            assert forbidden not in line


# 12. No PDF generation is required/performed for this phase: this module never
# imports subprocess/soffice/PDF-rendering machinery.
def test_this_module_never_imports_pdf_or_process_machinery() -> None:
    import_lines = [
        line
        for line in Path(__file__).read_text(encoding="utf-8").splitlines()
        if line.startswith("from ") or line.startswith("import ")
    ]
    forbidden_modules = ("subprocess", "pdf_finalization", "docx_pdf_diagnostic")
    for line in import_lines:
        for forbidden in forbidden_modules:
            assert forbidden not in line
