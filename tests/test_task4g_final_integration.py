from __future__ import annotations

import subprocess
import zipfile
from pathlib import Path

from docx import Document
from pypdf import PdfReader

from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.job_analysis import (
    JobRequirements,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.pdf_finalization import PdfFinalizer
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE
from app.services.assistance.resume_tailoring_strategy import (
    build_resume_tailoring_strategy,
)
from tests.test_task3_experience_project_presentation import _job_snapshot


def _backend_job() -> object:
    return _job_snapshot(
        company="Example Health",
        role="Backend Software Engineer",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
                RequirementItem(name="pytest", priority=RequirementPriority.REQUIRED),
            ]
        ),
    )


def _docx_hyperlink_targets(path: Path) -> set[str]:
    with zipfile.ZipFile(path) as archive:
        relationship_name = next(
            name for name in archive.namelist() if name.endswith("document.xml.rels")
        )
        relationship_text = archive.read(relationship_name).decode()
    return {
        target
        for target in ("linkedin.com", "github.com")
        if target in relationship_text
    }


def test_clean_end_to_end_generation_creates_fresh_application_artifacts(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    result = DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        application_id="A-FINAL-INTEGRATION",
    )
    application_dir = tmp_path / "generated" / "applications" / "A-FINAL-INTEGRATION"
    assert result["resume_path"] == application_dir / "resume.docx"
    assert result["cover_letter_path"] == application_dir / "cover_letter.docx"
    assert (application_dir / "metadata.json").is_file()
    assert (application_dir / "resume.docx").is_file()
    assert (application_dir / "cover_letter.docx").is_file()
    assert not (application_dir / "resume.pdf").exists()
    assert not (application_dir / "cover_letter.pdf").exists()

    resume_text = "\n".join(
        paragraph.text
        for paragraph in Document(application_dir / "resume.docx").paragraphs
    )
    cover_letter_text = "\n".join(
        paragraph.text
        for paragraph in Document(application_dir / "cover_letter.docx").paragraphs
    )
    assert "PROFESSIONAL SUMMARY" in resume_text
    assert "TECHNICAL SKILLS" in resume_text
    assert "PROJECTS" in resume_text
    assert "Backend Software Engineer" in cover_letter_text
    assert "AI Career Agent project" in cover_letter_text
    assert "-" not in cover_letter_text
    assert "Kubernetes" not in f"{resume_text}\n{cover_letter_text}"


def test_finalizer_converts_current_docx_files_to_readable_pdfs(tmp_path: Path) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        application_id="A-PDF-INTEGRATION",
    )
    paths = PdfFinalizer(output_root=tmp_path).finalize_application("A-PDF-INTEGRATION")
    for path in paths.values():
        reader = PdfReader(str(path))
        assert len(reader.pages) >= 1
        assert any((page.extract_text() or "").strip() for page in reader.pages)


def test_docx_hyperlinks_survive_rendering_before_pdf_conversion(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        application_id="A-LINK-INTEGRATION",
    )
    application_dir = tmp_path / "generated" / "applications" / "A-LINK-INTEGRATION"
    expected = {"linkedin.com", "github.com"}
    assert _docx_hyperlink_targets(application_dir / "resume.docx") == expected
    assert _docx_hyperlink_targets(application_dir / "cover_letter.docx") == expected


def test_pdf_hyperlink_loss_isolated_to_libreoffice_conversion(tmp_path: Path) -> None:
    job = _backend_job()
    strategy = build_resume_tailoring_strategy(job, MASTER_CANDIDATE_PROFILE)
    DocumentGenerator(output_root=tmp_path).generate_application_documents(
        job_snapshot=job,
        master_profile=MASTER_CANDIDATE_PROFILE,
        tailoring_strategy=strategy,
        application_id="A-LINK-PDF",
    )
    application_dir = tmp_path / "generated" / "applications" / "A-LINK-PDF"
    PdfFinalizer(output_root=tmp_path).finalize_application("A-LINK-PDF")
    for pdf_name in ("resume.pdf", "cover_letter.pdf"):
        reader = PdfReader(str(application_dir / pdf_name))
        annotations = [
            annotation
            for page in reader.pages
            for annotation in page.get("/Annots", [])
        ]
        assert annotations == []
    completed = subprocess.run(
        ["libreoffice", "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "LibreOffice" in completed.stdout
