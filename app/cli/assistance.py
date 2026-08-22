from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from app.database.session import get_session_factory
from app.services.assistance.document_inspector import (
    DocumentInspectionError,
    compare_documents,
    write_inspection_report,
)
from app.services.assistance.docx_pdf_diagnostic import diagnose_docx_pdf
from app.services.assistance.job_analysis import JobSnapshot
from app.services.assistance.job_input_resolver import JobInputError, JobInputResolver
from app.services.assistance.master_application_generation import (
    MasterFirstGenerationError,
    diagnose_master_first_classification,
    generate_master_first_documents,
)
from app.services.assistance.pdf_finalization import (
    PdfFinalizationError,
    PdfFinalizer,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assistance",
        description="Generate evidence-backed application documents.",
    )
    parser.add_argument(
        "job_file",
        nargs="?",
        type=Path,
        help="Compatibility path for a local job description text file.",
    )
    parser.add_argument(
        "--job-id", type=str, default=None, help="ID of a job stored in the database."
    )
    parser.add_argument(
        "--url", type=str, default=None, help="URL containing a job description."
    )
    parser.add_argument(
        "--description-file",
        type=Path,
        default=None,
        help="Path to a local full job description text file.",
    )
    parser.add_argument(
        "--company", type=str, default=None, help="Override company name."
    )
    parser.add_argument(
        "--job-title", type=str, default=None, help="Override job title."
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("generated"),
        help="Directory used for generated application packages.",
    )
    parser.add_argument(
        "--diagnose-classification",
        action="store_true",
        help="Print vacancy and Phase 1.5 classification diagnostics only.",
    )
    return parser


def _build_finalize_pdf_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assistance finalize-pdf",
        description="Convert the current application DOCX files to PDF.",
    )
    parser.add_argument(
        "--application-id",
        required=True,
        help="Application directory ID, for example A-001.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("generated"),
        help="Directory containing generated application packages.",
    )
    return parser


def _build_docx_pdf_diagnostic_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assistance diagnose-docx-pdf",
        description="Inspect an existing DOCX/PDF mismatch without regenerating it.",
    )
    parser.add_argument("--application-dir", type=Path, required=True)
    parser.add_argument(
        "--document-type",
        choices=("resume", "cover_letter"),
        required=True,
    )
    parser.add_argument("--domain", required=True)
    return parser


def _diagnose_docx_pdf_main(argv: list[str]) -> int:
    parser = _build_docx_pdf_diagnostic_parser()
    args = parser.parse_args(argv)
    docx_name = f"{args.document_type}.docx"
    pdf_name = f"{args.document_type}.pdf"
    report = diagnose_docx_pdf(
        docx_path=args.application_dir / docx_name,
        pdf_path=args.application_dir / pdf_name,
        document_type=args.document_type,
        domain=args.domain,
    )
    print(json.dumps(report, indent=2, default=str))
    return 0


def _build_inspect_document_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assistance inspect-document",
        description="Produce a read-only DOCX formatting/structure specification.",
    )
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path("document_inspection"),
        help="Directory used for inspection reports.",
    )
    return parser


def _inspect_document_main(argv: list[str]) -> int:
    parser = _build_inspect_document_parser()
    args = parser.parse_args(argv)
    try:
        paths = write_inspection_report(args.file, args.output_root)
    except DocumentInspectionError as exc:
        parser.error(str(exc))

    print(paths["json"])
    print(paths["markdown"])
    return 0


def _build_compare_documents_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assistance compare-documents",
        description="Deterministically compare the structure of two DOCX files.",
    )
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    return parser


def _compare_documents_main(argv: list[str]) -> int:
    parser = _build_compare_documents_parser()
    args = parser.parse_args(argv)
    try:
        report = compare_documents(args.reference, args.candidate)
    except DocumentInspectionError as exc:
        parser.error(str(exc))

    print(json.dumps(report, indent=2, default=str))
    return 0 if report["result"] == "PASS" else 1


def _finalize_pdf_main(argv: list[str]) -> int:
    parser = _build_finalize_pdf_parser()
    args = parser.parse_args(argv)
    try:
        paths = PdfFinalizer(output_root=args.output_root).finalize_application(
            args.application_id
        )
    except PdfFinalizationError as exc:
        parser.error(str(exc))

    print(paths["resume_pdf"])
    print(paths["cover_letter_pdf"])
    return 0


async def _resolve_snapshot(args: argparse.Namespace) -> JobSnapshot:
    resolver = JobInputResolver()
    description_file = args.description_file or args.job_file
    sources = sum(
        value is not None for value in (args.job_id, args.url, description_file)
    )
    if sources != 1:
        raise JobInputError(
            "Provide exactly one of --job-id, --url, --description-file, "
            "or the positional local file."
        )

    if args.job_id:
        async with get_session_factory()() as session:
            return await resolver.from_database_job(
                args.job_id,
                session=session,
                company=args.company,
                job_title=args.job_title,
            )
    if args.url:
        async with get_session_factory()() as session:
            return await resolver.from_url(
                args.url,
                session=session,
                company=args.company,
                job_title=args.job_title,
            )
    return resolver.from_description_file(
        description_file,
        company=args.company,
        job_title=args.job_title,
    )


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments and arguments[0] == "finalize-pdf":
        return _finalize_pdf_main(arguments[1:])
    if arguments and arguments[0] == "diagnose-docx-pdf":
        return _diagnose_docx_pdf_main(arguments[1:])
    if arguments and arguments[0] == "inspect-document":
        return _inspect_document_main(arguments[1:])
    if arguments and arguments[0] == "compare-documents":
        return _compare_documents_main(arguments[1:])

    parser = _build_parser()
    args = parser.parse_args(arguments)
    try:
        job_snapshot = asyncio.run(_resolve_snapshot(args))
    except JobInputError as exc:
        parser.error(str(exc))

    if args.diagnose_classification:
        print(
            json.dumps(
                diagnose_master_first_classification(job_snapshot),
                indent=2,
                default=str,
            )
        )
        return 0

    try:
        result = generate_master_first_documents(
            job_snapshot,
            output_root=args.output_root,
        )
    except MasterFirstGenerationError as exc:
        parser.error(str(exc))

    print(result["classification"].classification_status.value)
    print(result["resume"].output_path)
    print(result["cover_letter"].output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
