"""Finalize editable application DOCX files as submission PDFs."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from app.services.assistance.output_safety import ensure_generated_output_root


class PdfFinalizationError(RuntimeError):
    """Raised when an application PDF package cannot be finalized."""


class PdfFinalizer:
    """Convert the current application DOCX files without re-rendering them."""

    def __init__(self, *, output_root: str | Path = "generated") -> None:
        self.output_root = ensure_generated_output_root(output_root)

    def finalize_application(self, application_id: str) -> dict[str, Path]:
        application_dir = (
            self.output_root / "generated" / "applications" / application_id
        )
        resume_docx = application_dir / "resume.docx"
        cover_letter_docx = application_dir / "cover_letter.docx"
        missing = [
            str(path.name)
            for path in (resume_docx, cover_letter_docx)
            if not path.is_file()
        ]
        if missing:
            raise PdfFinalizationError(
                f"Application {application_id} is missing required DOCX file(s): "
                f"{', '.join(missing)}. Generate or restore the DOCX files first."
            )

        executable = shutil.which("soffice") or shutil.which("libreoffice")
        if executable is None:
            raise PdfFinalizationError(
                "LibreOffice is unavailable: install LibreOffice so the 'soffice' "
                "or 'libreoffice' command is on PATH, then retry."
            )

        with tempfile.TemporaryDirectory(prefix="pdf-finalization-") as temporary:
            temporary_dir = Path(temporary)
            command = [
                executable,
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(temporary_dir),
                str(resume_docx),
                str(cover_letter_docx),
            ]
            try:
                completed = subprocess.run(
                    command,
                    check=False,
                    capture_output=True,
                    text=True,
                )
            except OSError as exc:
                raise PdfFinalizationError(
                    "Could not start LibreOffice. Confirm LibreOffice is installed "
                    "and executable from the current environment."
                ) from exc

            temporary_pdfs = {
                "resume_pdf": temporary_dir / "resume.pdf",
                "cover_letter_pdf": temporary_dir / "cover_letter.pdf",
            }
            if completed.returncode != 0 or not all(
                path.is_file() for path in temporary_pdfs.values()
            ):
                details = (completed.stderr or completed.stdout or "").strip()
                detail_text = f" Details: {details}" if details else ""
                raise PdfFinalizationError(
                    "LibreOffice could not convert both DOCX files to PDF."
                    f"{detail_text} Check the DOCX files and LibreOffice installation, "
                    "then retry."
                )

            output_paths = {
                "resume_pdf": application_dir / "resume.pdf",
                "cover_letter_pdf": application_dir / "cover_letter.pdf",
            }
            for key, temporary_pdf in temporary_pdfs.items():
                temporary_pdf.replace(output_paths[key])

        return output_paths


__all__ = ["PdfFinalizationError", "PdfFinalizer"]
