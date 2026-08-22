from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path

import pytest
from docx import Document

from app.cli.assistance import main
from app.services.assistance.pdf_finalization import (
    PdfFinalizationError,
    PdfFinalizer,
)


def _application_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "generated" / "applications" / "A-001"
    directory.mkdir(parents=True)
    for name, text in (
        ("resume.docx", "Original resume"),
        ("cover_letter.docx", "Original cover letter"),
    ):
        document = Document()
        document.add_paragraph(text)
        document.save(directory / name)
    (directory / "metadata.json").write_text("{}", encoding="utf-8")
    return directory


def _fake_soffice(
    command: list[str], **kwargs: object
) -> subprocess.CompletedProcess[str]:
    output_directory = Path(command[command.index("--outdir") + 1])
    docx_paths = [Path(value) for value in command if value.endswith(".docx")]
    for docx_path in docx_paths:
        text = "\n".join(paragraph.text for paragraph in Document(docx_path).paragraphs)
        (output_directory / f"{docx_path.stem}.pdf").write_text(
            f"PDF TEXT: {text}", encoding="utf-8"
        )
    return subprocess.CompletedProcess(command, 0, "", "")


def test_finalizes_both_documents_and_reports_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = _application_dir(tmp_path)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/soffice")
    monkeypatch.setattr(
        "app.services.assistance.pdf_finalization.subprocess.run", _fake_soffice
    )

    assert (
        main(
            [
                "finalize-pdf",
                "--application-id",
                "A-001",
                "--output-root",
                str(tmp_path),
            ]
        )
        == 0
    )

    resume_pdf = directory / "resume.pdf"
    cover_pdf = directory / "cover_letter.pdf"
    assert resume_pdf.exists()
    assert cover_pdf.exists()
    output = capsys.readouterr().out
    assert str(resume_pdf) in output
    assert str(cover_pdf) in output


def test_missing_resume_docx_fails_clearly(tmp_path: Path) -> None:
    directory = _application_dir(tmp_path)
    (directory / "resume.docx").unlink()

    with pytest.raises(PdfFinalizationError, match="resume.docx"):
        PdfFinalizer(output_root=tmp_path).finalize_application("A-001")


def test_missing_cover_letter_docx_fails_clearly(tmp_path: Path) -> None:
    directory = _application_dir(tmp_path)
    (directory / "cover_letter.docx").unlink()

    with pytest.raises(PdfFinalizationError, match="cover_letter.docx"):
        PdfFinalizer(output_root=tmp_path).finalize_application("A-001")


def test_missing_libreoffice_fails_actionably(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _application_dir(tmp_path)
    monkeypatch.setattr(shutil, "which", lambda name: None)

    with pytest.raises(PdfFinalizationError, match="install LibreOffice"):
        PdfFinalizer(output_root=tmp_path).finalize_application("A-001")


def test_conversion_error_fails_with_command_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _application_dir(tmp_path)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/soffice")

    def failed_conversion(
        command: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 1, "", "conversion failed")

    monkeypatch.setattr(
        "app.services.assistance.pdf_finalization.subprocess.run", failed_conversion
    )

    with pytest.raises(PdfFinalizationError, match="conversion failed"):
        PdfFinalizer(output_root=tmp_path).finalize_application("A-001")


def test_docx_files_remain_byte_for_byte_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _application_dir(tmp_path)
    before = {
        name: hashlib.sha256((directory / name).read_bytes()).digest()
        for name in ("resume.docx", "cover_letter.docx")
    }
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/soffice")
    monkeypatch.setattr(
        "app.services.assistance.pdf_finalization.subprocess.run", _fake_soffice
    )

    PdfFinalizer(output_root=tmp_path).finalize_application("A-001")

    after = {
        name: hashlib.sha256((directory / name).read_bytes()).digest()
        for name in before
    }
    assert after == before


def test_existing_pdfs_are_replaced_from_current_docx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _application_dir(tmp_path)
    (directory / "resume.pdf").write_text("old resume", encoding="utf-8")
    (directory / "cover_letter.pdf").write_text("old letter", encoding="utf-8")
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/soffice")
    monkeypatch.setattr(
        "app.services.assistance.pdf_finalization.subprocess.run", _fake_soffice
    )

    PdfFinalizer(output_root=tmp_path).finalize_application("A-001")

    assert "old resume" not in (directory / "resume.pdf").read_text()
    assert "Original resume" in (directory / "resume.pdf").read_text()
    assert "old letter" not in (directory / "cover_letter.pdf").read_text()
    assert "Original cover letter" in (directory / "cover_letter.pdf").read_text()


def test_manual_docx_edits_are_used_without_regeneration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = _application_dir(tmp_path)
    document = Document(directory / "resume.docx")
    document.paragraphs[0].text = "Manual correction saved in Word"
    document.save(directory / "resume.docx")
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/soffice")
    monkeypatch.setattr(
        "app.services.assistance.pdf_finalization.subprocess.run", _fake_soffice
    )

    PdfFinalizer(output_root=tmp_path).finalize_application("A-001")

    assert "Manual correction saved in Word" in (directory / "resume.pdf").read_text()


@pytest.mark.skipif(
    shutil.which("soffice") is None and shutil.which("libreoffice") is None,
    reason="LibreOffice is unavailable for the real conversion smoke test",
)
def test_real_libreoffice_conversion_uses_modified_docx(tmp_path: Path) -> None:
    directory = _application_dir(tmp_path)
    document = Document(directory / "cover_letter.docx")
    document.paragraphs[0].text = "Modified content for PDF smoke test"
    document.save(directory / "cover_letter.docx")

    paths = PdfFinalizer(output_root=tmp_path).finalize_application("A-001")

    assert paths["resume_pdf"].exists()
    assert paths["cover_letter_pdf"].exists()
    extracted = subprocess.run(
        ["pdftotext", str(paths["cover_letter_pdf"]), "-"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "Modified content for PDF smoke test" in extracted
