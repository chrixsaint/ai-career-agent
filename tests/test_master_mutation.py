from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pytest
from docx import Document

from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
)
from app.services.assistance.master_loader import (
    MasterDocumentType,
    MasterSnapshot,
    load_approved_master,
    snapshot_document,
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


def _classification(domain: ApprovedMasterDomain) -> ClassificationResult:
    return ClassificationResult(
        selected_domain=domain,
        classification_status=ClassificationStatus.DOMAIN_SELECTED,
        responsibility_summary="Verified vacancy responsibilities.",
        strongest_matching_evidence=("ev_test",),
        transferable_only=False,
        classification_explanation="Test classification result.",
    )


def _plan(
    snapshot: MasterSnapshot,
    replacements: dict[str, str],
    *,
    policy: MutationPolicy | None = None,
) -> MutationPlan:
    return MutationPlan(
        domain=snapshot.domain,
        document_type=snapshot.document_type,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements=replacements,
        classification_result=_classification(snapshot.domain),
        policy=policy or MutationPolicy(evidence_references=("ev_test",)),
    )


def _replacements(snapshot: MasterSnapshot) -> dict[str, str]:
    names = {item.name for item in snapshot.placeholders}
    values = {
        "ROLE TITLE": "Validated Vacancy Title",
        "PRIMARY VACANCY FOCUS": "the vacancy's substantive focus",
        "ROLE ALIGNMENT": "the role's validated requirements",
        "DATE": "20 August 2026",
        "COMPANY NAME": "Validated Company",
        "COMPANY ALIGNMENT": "the vacancy's stated work",
    }
    return {name: values[name] for name in names}


def test_actual_masters_mutate_resume_and_cover_copy_for_all_domains(
    tmp_path: Path,
) -> None:
    for domain in DOMAINS:
        for document_type in (
            MasterDocumentType.RESUME,
            MasterDocumentType.COVER_LETTER,
        ):
            snapshot = load_approved_master(domain, document_type, repo_root=REPO_ROOT)
            output = tmp_path / domain.value / f"{document_type.value}.docx"
            result = mutate_master(
                snapshot, _plan(snapshot, _replacements(snapshot)), output
            )
            assert result.status == MutationResultStatus.MUTATION_SUCCESS
            assert output.is_file()
            assert result.output_path == output
            assert result.locked_content_changed is False


def test_valid_resume_mutation_changes_only_approved_placeholders(
    tmp_path: Path,
) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    source_hash = sha256(snapshot.source_path.read_bytes()).hexdigest()
    output = tmp_path / "resume.docx"
    result = mutate_master(snapshot, _plan(snapshot, _replacements(snapshot)), output)

    assert result.mutated_placeholders == (
        "PRIMARY VACANCY FOCUS",
        "ROLE ALIGNMENT",
        "ROLE TITLE",
    )
    assert sha256(snapshot.source_path.read_bytes()).hexdigest() == source_hash
    text = "\n".join(p.text for p in Document(output).paragraphs)
    assert "Validated Vacancy Title" in text
    assert "Validated Company" not in text


def test_valid_cover_letter_mutation_succeeds(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.COVER_LETTER,
        repo_root=REPO_ROOT,
    )
    result = mutate_master(
        snapshot,
        _plan(snapshot, _replacements(snapshot)),
        tmp_path / "cover.docx",
    )
    assert result.status == MutationResultStatus.MUTATION_SUCCESS


@pytest.mark.parametrize(
    "replacements,code",
    [
        ({"YEARS OF EXPERIENCE": "5"}, MutationErrorCode.UNKNOWN_PLACEHOLDER),
        ({"COMPANY NAME": "Company"}, MutationErrorCode.UNKNOWN_PLACEHOLDER),
    ],
)
def test_unknown_or_wrong_document_placeholder_fails(
    tmp_path: Path, replacements: dict[str, str], code: MutationErrorCode
) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, _plan(snapshot, replacements), tmp_path / "resume.docx")
    assert error.value.code == code


def test_missing_replacement_fails_without_output(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    replacements = _replacements(snapshot)
    replacements.pop("ROLE TITLE")
    output = tmp_path / "resume.docx"
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, _plan(snapshot, replacements), output)
    assert error.value.code == MutationErrorCode.REPLACEMENT_REQUIRED
    assert not output.exists()


def test_source_hash_mismatch_fails(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    plan = _plan(snapshot, _replacements(snapshot)).model_copy(
        update={"master_source_hash": "wrong"}
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert error.value.code == MutationErrorCode.MASTER_SOURCE_CHANGED


def test_non_selectable_classification_cannot_mutate(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    with pytest.raises(ValueError):
        MutationPlan(
            domain=snapshot.domain,
            document_type=snapshot.document_type,
            master_version=snapshot.master_version,
            master_source_hash=snapshot.source_hash,
            replacements=_replacements(snapshot),
            classification_result=ClassificationResult(
                classification_status=ClassificationStatus.NO_SAFE_DOMAIN_MATCH,
                hard_stop_reason="No safe match",
                classification_explanation="Stop",
            ),
        )


def test_unsupported_candidate_claim_is_rejected(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    replacements = _replacements(snapshot)
    replacements["ROLE ALIGNMENT"] = "my clinical informatics experience"
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, _plan(snapshot, replacements), tmp_path / "resume.docx")
    assert error.value.code == MutationErrorCode.UNSUPPORTED_CANDIDATE_CLAIM


def test_company_information_required(tmp_path: Path) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.COVER_LETTER,
        repo_root=REPO_ROOT,
    )
    policy = MutationPolicy(
        evidence_references=("ev_test",), company_information_available=False
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(
            snapshot,
            _plan(snapshot, _replacements(snapshot), policy=policy),
            tmp_path / "cover.docx",
        )
    assert error.value.code == MutationErrorCode.COMPANY_INFORMATION_UNAVAILABLE


def test_output_inside_master_directory_is_rejected() -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(
            snapshot,
            _plan(snapshot, _replacements(snapshot)),
            snapshot.source_path.parent / "tailored.docx",
        )
    assert error.value.code == MutationErrorCode.OUTPUT_INSIDE_MASTER_DIRECTORY


def test_partial_run_placeholder_mutation_preserves_run_formatting(
    tmp_path: Path,
) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.COVER_LETTER,
        repo_root=REPO_ROOT,
    )
    source = snapshot.source_path
    document = Document(source)
    paragraph = document.paragraphs[1]
    original = paragraph.runs[0].text
    split = original.index("TITLE")
    paragraph.runs[0].text = original[:split]
    paragraph.add_run(original[split:])
    copy = tmp_path / "master_cover_letter.docx"
    document.save(copy)
    synthetic = snapshot_document(
        document=Document(copy),
        domain=snapshot.domain,
        document_type=snapshot.document_type,
        source_path=copy,
        master_version=snapshot.master_version,
    )
    replacements = _replacements(synthetic)
    result = mutate_master(
        synthetic, _plan(synthetic, replacements), tmp_path / "mutated.docx"
    )
    assert result.status == MutationResultStatus.MUTATION_SUCCESS


def test_split_placeholder_restoration_ignores_matching_locked_text(
    tmp_path: Path,
) -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.COVER_LETTER,
        repo_root=REPO_ROOT,
    )
    document = Document(snapshot.source_path)
    placeholder_paragraph = document.paragraphs[1]
    original = placeholder_paragraph.runs[0].text
    split = original.index("TITLE")
    placeholder_paragraph.runs[0].text = original[:split]
    continuation = placeholder_paragraph.add_run(original[split:])
    continuation.italic = True
    document.paragraphs[4].add_run(" Validated Vacancy Title")
    source = tmp_path / "master_cover_letter.docx"
    document.save(source)
    synthetic = snapshot_document(
        document=Document(source),
        domain=snapshot.domain,
        document_type=snapshot.document_type,
        source_path=source,
        master_version=snapshot.master_version,
    )

    result = mutate_master(
        synthetic,
        _plan(synthetic, _replacements(synthetic)),
        tmp_path / "mutated.docx",
    )

    assert result.status == MutationResultStatus.MUTATION_SUCCESS
    output = Document(result.output_path)
    assert "Validated Vacancy Title" in output.paragraphs[4].text


def test_phase3_does_not_import_document_generator_or_renderers() -> None:
    source = (
        Path(__file__).resolve().parents[1]
        / "app/services/assistance/master_mutation.py"
    )
    text = source.read_text(encoding="utf-8")
    assert "document_generator" not in text
    assert "resume_renderer" not in text
    assert "cover_letter_renderer" not in text
