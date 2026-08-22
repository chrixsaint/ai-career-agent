from __future__ import annotations

import ast
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path

import pytest
from _pytest.monkeypatch import MonkeyPatch
from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.shared import Pt

from app.services.assistance import master_loader
from app.services.assistance.master_loader import (
    LockedContentComparisonStatus,
    MasterDocumentType,
    MasterErrorCode,
    MasterLoadError,
    compare_locked_content,
    load_approved_master,
)
from app.services.assistance.master_registry import (
    ApprovedMaster,
    ApprovedMasterDomain,
    approved_master_registry,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DOMAINS = tuple(approved_master_registry(REPO_ROOT))


def _registry_for(
    domain: ApprovedMasterDomain,
    resume_path: Path,
    cover_path: Path,
) -> Callable[[Path | None], dict[ApprovedMasterDomain, ApprovedMaster]]:
    master = ApprovedMaster(
        domain=domain,
        resume_path=resume_path,
        cover_letter_path=cover_path,
        version="test",
    )
    return lambda _root=None: {domain: master}


def _patch_registry(
    monkeypatch: MonkeyPatch,
    domain: ApprovedMasterDomain,
    resume_path: Path,
    cover_path: Path,
) -> None:
    monkeypatch.setattr(
        master_loader,
        "approved_master_registry",
        _registry_for(domain, resume_path, cover_path),
    )


def _copy_master(tmp_path: Path, domain: ApprovedMasterDomain) -> tuple[Path, Path]:
    source = approved_master_registry(REPO_ROOT)[domain]
    resume = tmp_path / "master_resume.docx"
    cover = tmp_path / "master_cover_letter.docx"
    resume.write_bytes(source.resume_path.read_bytes())
    cover.write_bytes(source.cover_letter_path.read_bytes())
    return resume, cover


def test_all_registered_actual_masters_load_for_both_document_types() -> None:
    for domain in DOMAINS:
        resume = load_approved_master(
            domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT
        )
        cover = load_approved_master(
            domain, MasterDocumentType.COVER_LETTER, repo_root=REPO_ROOT
        )
        assert resume.domain == cover.domain == domain
        assert resume.master_version == cover.master_version == "1"
        assert resume.formatting.required_page_count == 2
        assert cover.formatting.required_page_count == 1
        assert resume.placeholders
        assert cover.placeholders


def test_loading_actual_masters_does_not_change_source_hashes() -> None:
    registry = approved_master_registry(REPO_ROOT)
    before = {
        path: sha256(path.read_bytes()).hexdigest()
        for master in registry.values()
        for path in (master.resume_path, master.cover_letter_path)
    }

    for domain in DOMAINS:
        load_approved_master(domain, MasterDocumentType.RESUME, repo_root=REPO_ROOT)
        load_approved_master(
            domain, MasterDocumentType.COVER_LETTER, repo_root=REPO_ROOT
        )

    after = {path: sha256(path.read_bytes()).hexdigest() for path in before}
    assert after == before


def test_snapshot_discovers_approved_placeholders_and_locked_structure() -> None:
    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    names = {placeholder.name for placeholder in snapshot.placeholders}
    assert names == {"ROLE TITLE", "PRIMARY VACANCY FOCUS", "ROLE ALIGNMENT"}
    assert snapshot.locked_content_hash
    assert any(paragraph.runs for paragraph in snapshot.paragraphs)
    assert snapshot.formatting.page_width_emu > 0


def test_partial_run_placeholder_is_discovered_without_rewriting_master(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    resume, cover = _copy_master(tmp_path, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    document = Document(resume)
    paragraph = document.paragraphs[1]
    paragraph.runs[0].text = "[ROLE "
    paragraph.add_run("TITLE]")
    document.save(resume)
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, resume, cover
    )

    snapshot = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
    )
    assert any(item.name == "ROLE TITLE" for item in snapshot.placeholders)
    assert paragraph.text == "[ROLE TITLE]"


def test_unknown_placeholder_is_rejected(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    resume, cover = _copy_master(tmp_path, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    document = Document(resume)
    document.paragraphs[5].runs[0].text += " [YEARS OF EXPERIENCE]"
    document.save(resume)
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, resume, cover
    )

    with pytest.raises(MasterLoadError) as error:
        load_approved_master(
            ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
        )
    assert error.value.code == MasterErrorCode.UNKNOWN_PLACEHOLDER


def test_missing_required_placeholder_is_rejected(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    resume, cover = _copy_master(tmp_path, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    document = Document(resume)
    for paragraph in document.paragraphs:
        for run in paragraph.runs:
            run.text = run.text.replace("[ROLE TITLE]", "SOFTWARE ENGINEER")
    document.save(resume)
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, resume, cover
    )

    with pytest.raises(MasterLoadError) as error:
        load_approved_master(
            ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
        )
    assert error.value.code == MasterErrorCode.MASTER_PLACEHOLDER_CONTRACT_INVALID


def test_placeholder_only_change_does_not_change_locked_hash(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    resume, cover = _copy_master(tmp_path, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, resume, cover
    )
    before = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
    )
    document = Document(resume)
    document.paragraphs[1].runs[0].text = "[ROLE TITLE ]"
    document.save(resume)
    after = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
    )

    comparison = compare_locked_content(before, after)
    assert (
        comparison.status == LockedContentComparisonStatus.APPROVED_PLACEHOLDER_CHANGE
    )
    assert comparison.before_locked_hash == comparison.after_locked_hash


def test_locked_sentence_change_is_detected(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    resume, cover = _copy_master(tmp_path, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, resume, cover
    )
    before = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
    )
    document = Document(resume)
    document.paragraphs[5].runs[0].text += " Changed"
    document.save(resume)
    after = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
    )

    comparison = compare_locked_content(before, after)
    assert comparison.status == LockedContentComparisonStatus.LOCKED_CONTENT_CHANGED


@pytest.mark.parametrize("change", ["format", "tab", "education"])
def test_locked_structure_changes_are_detected(
    tmp_path: Path, monkeypatch: MonkeyPatch, change: str
) -> None:
    resume, cover = _copy_master(tmp_path, ApprovedMasterDomain.SOFTWARE_ENGINEERING)
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, resume, cover
    )
    before = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
    )
    document = Document(resume)
    if change == "format":
        document.paragraphs[12].runs[0].bold = True
    elif change == "tab":
        document.paragraphs[20].paragraph_format.tab_stops.add_tab_stop(
            Pt(400), WD_TAB_ALIGNMENT.RIGHT
        )
    else:
        document.tables[3].cell(0, 0).paragraphs[0].runs[0].text += " changed"
    document.save(resume)
    after = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
    )

    assert (
        compare_locked_content(before, after).status
        == LockedContentComparisonStatus.LOCKED_CONTENT_CHANGED
    )


def test_source_hash_mismatch_is_reported() -> None:
    registry = approved_master_registry(REPO_ROOT)
    master = registry[ApprovedMasterDomain.SOFTWARE_ENGINEERING]
    with pytest.raises(MasterLoadError) as error:
        load_approved_master(
            ApprovedMasterDomain.SOFTWARE_ENGINEERING,
            MasterDocumentType.RESUME,
            repo_root=REPO_ROOT,
            expected_source_hash="not-the-source-hash",
        )
    assert error.value.code == MasterErrorCode.MASTER_SOURCE_CHANGED
    assert master.resume_path.is_file()


def test_missing_and_corrupt_masters_have_explicit_errors(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    missing = tmp_path / "master_resume.docx"
    cover = tmp_path / "master_cover_letter.docx"
    cover.write_bytes(b"not relevant")
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, missing, cover
    )
    with pytest.raises(MasterLoadError) as error:
        load_approved_master(
            ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
        )
    assert error.value.code == MasterErrorCode.MASTER_NOT_FOUND

    corrupt = tmp_path / "master_resume.docx"
    corrupt.write_bytes(b"not a docx")
    _patch_registry(
        monkeypatch, ApprovedMasterDomain.SOFTWARE_ENGINEERING, corrupt, cover
    )
    with pytest.raises(MasterLoadError) as error:
        load_approved_master(
            ApprovedMasterDomain.SOFTWARE_ENGINEERING, MasterDocumentType.RESUME
        )
    assert error.value.code == MasterErrorCode.MASTER_INVALID


def test_loader_does_not_import_generation_or_renderer_modules() -> None:
    tree = ast.parse(Path(master_loader.__file__).read_text(encoding="utf-8"))
    imported_names = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported_names.update(
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    )
    assert not any(
        name.endswith("document_generator")
        or name.endswith("resume_renderer")
        or name.endswith("cover_letter_renderer")
        for name in imported_names
    )


def test_loader_preserves_education_structure_and_page_contracts() -> None:
    resume = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.RESUME,
        repo_root=REPO_ROOT,
    )
    education = [
        paragraph.text
        for paragraph in resume.paragraphs
        if "National University of Science and Technology" in paragraph.text
        or "Federal University of Lafia" in paragraph.text
    ]
    all_text = [paragraph.text for paragraph in resume.paragraphs]
    assert any(
        "National University of Science and Technology" in text
        for text in education
    )
    assert any("Federal University of Lafia" in text for text in education)
    assert any("Bucharest, Romania" in text for text in all_text)
    assert any("Nasarawa, Nigeria" in text for text in all_text)
    assert resume.formatting.required_page_count == 2
    cover = load_approved_master(
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        MasterDocumentType.COVER_LETTER,
        repo_root=REPO_ROOT,
    )
    assert cover.formatting.required_page_count == 1
