from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

import pytest
from docx import Document

from app.cli import assistance as assistance_cli
from app.services.assistance import master_application_generation as generation
from app.services.assistance.document_generator import DocumentGenerator
from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.master_application_generation import (
    extract_vacancy_context,
    generate_master_first_documents,
)
from app.services.assistance.master_registry import (
    ApprovedMasterDomain,
    approved_master_registry,
)
from app.services.assistance.output_safety import UnsafeOutputRootError
from app.services.assistance.pdf_finalization import PdfFinalizer

ROOT = Path(__file__).resolve().parents[1]


def _backend_job() -> JobSnapshot:
    return JobSnapshot(
        id="master-first-test",
        company="Example Company",
        job_title="Junior SWE",
        source="test",
        job_url="https://example.test/job",
        original_url="https://example.test/job",
        original_description="Backend API role",
        requirements=JobRequirements(
            required_skills=[
                RequirementItem(name="Python", priority=RequirementPriority.REQUIRED),
                RequirementItem(name="FastAPI", priority=RequirementPriority.REQUIRED),
                RequirementItem(
                    name="PostgreSQL", priority=RequirementPriority.REQUIRED
                ),
            ],
            responsibilities=[
                RequirementItem(
                    name="Develop backend services and REST APIs",
                    priority=RequirementPriority.REQUIRED,
                )
            ],
        ),
    )


def test_master_first_service_uses_classification_and_mutation(tmp_path: Path) -> None:
    registry = approved_master_registry(ROOT)
    before = {
        path: sha256(path.read_bytes()).hexdigest()
        for master in registry.values()
        for path in (master.resume_path, master.cover_letter_path)
    }

    result = generate_master_first_documents(_backend_job(), output_root=tmp_path)

    assert result["classification"].selected_domain.value == "software_engineering"
    assert result["resume"].output_path.is_file()
    assert result["cover_letter"].output_path.is_file()
    assert {path: sha256(path.read_bytes()).hexdigest() for path in before} == before


def test_cli_generation_route_does_not_import_legacy_generator() -> None:
    source = Path(assistance_cli.__file__).read_text(encoding="utf-8")
    assert "DocumentGenerator" not in source
    assert "generate_master_first_documents" in source
    assert "build_resume_tailoring_strategy" not in source


def test_master_first_service_does_not_import_legacy_generator() -> None:
    source = Path(
        ROOT / "app/services/assistance/master_application_generation.py"
    ).read_text(encoding="utf-8")
    assert "DocumentGenerator" not in source
    assert "render_resume" not in source
    assert "render_cover_letter" not in source


def test_resume_generation_populates_only_role_title_and_preserves_other_placeholders(
    tmp_path: Path,
) -> None:
    result = generate_master_first_documents(_backend_job(), output_root=tmp_path)
    resume_replacements = result["resume"].replacements

    assert set(resume_replacements) == {"ROLE TITLE"}
    assert "PRIMARY VACANCY FOCUS" not in resume_replacements
    assert "ROLE ALIGNMENT" not in resume_replacements

    resume_doc = Document(result["resume"].output_path)
    resume_text = "\n".join(paragraph.text for paragraph in resume_doc.paragraphs)
    assert "<PLACEHOLDER:ROLE TITLE>" not in resume_text
    assert (
        "[PRIMARY VACANCY FOCUS]" in resume_text
        or "PRIMARY VACANCY FOCUS" in resume_text
    )


def test_cover_letter_generation_limit_and_preserves_alignments(
    tmp_path: Path,
) -> None:
    result = generate_master_first_documents(_backend_job(), output_root=tmp_path)
    cover_replacements = result["cover_letter"].replacements

    assert set(cover_replacements) == {"ROLE TITLE", "DATE", "COMPANY NAME"}
    assert "ROLE ALIGNMENT" not in cover_replacements
    assert "COMPANY ALIGNMENT" not in cover_replacements

    cover_doc = Document(result["cover_letter"].output_path)
    cover_text = "\n".join(paragraph.text for paragraph in cover_doc.paragraphs)
    assert "<PLACEHOLDER:ROLE TITLE>" not in cover_text
    assert "[ROLE ALIGNMENT]" in cover_text or "ROLE ALIGNMENT" in cover_text
    assert "[COMPANY ALIGNMENT]" in cover_text or "COMPANY ALIGNMENT" in cover_text


def test_generation_replacement_map_excludes_disallowed_placeholders(
    tmp_path: Path,
) -> None:
    result = generate_master_first_documents(_backend_job(), output_root=tmp_path)

    assert set(result["resume"].replacements) <= {"ROLE TITLE"}
    assert set(result["cover_letter"].replacements) <= {
        "ROLE TITLE",
        "DATE",
        "COMPANY NAME",
    }


def test_generated_documents_may_intentionally_retain_preserved_placeholders(
    tmp_path: Path,
) -> None:
    result = generate_master_first_documents(_backend_job(), output_root=tmp_path)

    resume_doc = Document(result["resume"].output_path)
    cover_doc = Document(result["cover_letter"].output_path)
    resume_text = "\n".join(paragraph.text for paragraph in resume_doc.paragraphs)
    cover_text = "\n".join(paragraph.text for paragraph in cover_doc.paragraphs)

    assert (
        "[PRIMARY VACANCY FOCUS]" in resume_text
        or "PRIMARY VACANCY FOCUS" in resume_text
    )
    assert "[ROLE ALIGNMENT]" in cover_text or "ROLE ALIGNMENT" in cover_text
    assert "[COMPANY ALIGNMENT]" in cover_text or "COMPANY ALIGNMENT" in cover_text


def test_company_role_context_sidecar_is_written_with_available_fields(
    tmp_path: Path,
) -> None:
    job = _backend_job().model_copy(
        update={
            "location": "Sofia, Bulgaria",
            "source": "sap",
            "original_description": (
                "Build backend APIs and data systems for AI products."
            ),
        }
    )
    result = generate_master_first_documents(job, output_root=tmp_path)

    context_path = result["company_role_context"]
    assert isinstance(context_path, Path)
    assert context_path.is_file()

    contents = context_path.read_text(encoding="utf-8")
    assert "Company: Example Company" in contents
    assert "Role: Junior SWE" in contents
    assert "Source: sap" in contents
    assert "Location: Sofia, Bulgaria" in contents
    assert "Vacancy URL: https://example.test/job" in contents
    assert (
        f"Application Date: {datetime.now(timezone.utc).date().isoformat()}" in contents
    )
    assert "Verified company description: Unavailable at this stage." in contents
    assert "Build backend APIs and data systems for AI products." in contents


def test_company_role_context_preserves_structured_vacancy_text_tmp(
    tmp_path: Path,
) -> None:
    job = _backend_job().model_copy(
        update={
            "original_description": (
                "Role: AI Engineer\n"
                "Company: Example Company\n"
                "## Key responsibilities\n"
                "- Build AI systems\n"
                "- Validate datasets\n"
                "\n"
                "Work with teams to ship production features."
            ),
        }
    )
    result = generate_master_first_documents(job, output_root=tmp_path)
    context_path = result["company_role_context"]

    contents = context_path.read_text(encoding="utf-8")
    assert "## Key responsibilities" in contents
    assert "- Build AI systems" in contents
    assert "- Validate datasets" in contents
    assert "Work with teams to ship production features." in contents
    assert "Role: AI Engineer" in contents
    assert "Company: Example Company" in contents


def test_company_role_context_receives_structured_representation(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    object.__setattr__(
        job,
        "_structured_vacancy_markdown",
        "## Responsibilities\n\n- Build systems\n\n1. Validate outputs",
    )

    result = generate_master_first_documents(job, output_root=tmp_path)
    contents = result["company_role_context"].read_text(encoding="utf-8")

    assert "## Responsibilities" in contents
    assert "- Build systems" in contents
    assert "1. Validate outputs" in contents


def test_extract_vacancy_context_removes_navigation_before_vacancy() -> None:
    structured = (
        "- MyHipo\n\n- Adauga CV\n\n## Intra in cont CANDIDAT\n\n"
        "## Intra in cont ANGAJATOR\n\n## Software Developer in Automation\n\n"
        "## A Snapshot of Your Day\n\nVacancy text."
    )

    assert extract_vacancy_context(structured, "Software Developer in Automation") == (
        "## Software Developer in Automation\n\n## A Snapshot of Your Day\n\n"
        "Vacancy text."
    )


def test_extract_vacancy_context_preserves_vacancy_and_removes_footer() -> None:
    structured = (
        "- English\n\n## Software Engineer\n\n"
        "## Responsibilities\n\n- Build APIs\n- Test services\n\n"
        "## Company information\n\nWe build software for hospitals.\n\n"
        "Requisition ID: 42\n\n## Quick links\n\n- Careers\n\n"
        "## Site information\n\n- Privacy"
    )

    result = extract_vacancy_context(structured, "Software Engineer")
    assert result == (
        "## Software Engineer\n\n## Responsibilities\n\n- Build APIs\n"
        "- Test services\n\n## Company information\n\n"
        "We build software for hospitals.\n\nRequisition ID: 42"
    )


def test_extract_vacancy_context_stops_at_related_jobs_boundary() -> None:
    structured = (
        "- navigation\n\n## Software Developer in Automation\n\n"
        "## Rewards/Benefits\n\nActual benefits wording.\n\n"
        "## Job-uri similare care te-ar putea interesa:\n\n"
        "BUCURESTI,\n\n## Hybrid\n\nBUCURESTI,\n\n"
        "- HIPO\n- Joburi pe domenii\n- Confidentialitate"
    )

    result = extract_vacancy_context(structured, "Software Developer in Automation")

    assert result == (
        "## Software Developer in Automation\n\n## Rewards/Benefits\n\n"
        "Actual benefits wording."
    )
    assert "## Job-uri similare care te-ar putea interesa:" not in result
    assert "## Hybrid" not in result
    assert "Joburi pe domenii" not in result


def test_extract_vacancy_context_removes_post_title_page_metadata() -> None:
    structured = (
        "## Software Developer in Automation\n\n"
        "Internet - eCommerce\n\nIT Hardware\n\nIT Software\n\nBUCURESTI\n\n"
        "## Location Siemens Energy's location in Bucharest.\n\n"
        "## A Snapshot of Your Day\n\n"
        "You will develop automation software."
    )

    result = extract_vacancy_context(structured, "Software Developer in Automation")

    assert result == (
        "## Software Developer in Automation\n\n"
        "## Location Siemens Energy's location in Bucharest.\n\n"
        "## A Snapshot of Your Day\n\nYou will develop automation software."
    )


def test_extract_vacancy_context_falls_back_without_safe_role_boundary() -> None:
    structured = "- English\n\n## Responsibilities\n\n- Build APIs\n\n## Quick links"

    assert extract_vacancy_context(structured, "Software Engineer") == (structured)


def test_extract_vacancy_context_preserves_order_and_wording() -> None:
    structured = (
        "## Data Engineer\n\nFirst exact sentence.\n\n"
        "## Qualifications\n\n1. Use Python.\n\n## Contact\n\n- Email"
    )

    assert extract_vacancy_context(structured, "Data Engineer") == (
        "## Data Engineer\n\nFirst exact sentence.\n\n"
        "## Qualifications\n\n1. Use Python."
    )


def test_company_role_context_applies_vacancy_context_cleanup(
    tmp_path: Path,
) -> None:
    job = _backend_job()
    object.__setattr__(
        job,
        "_structured_vacancy_markdown",
        "- English\n\n## Junior SWE\n\n- Build APIs\n\n## Quick links\n\n- Careers",
    )

    result = generate_master_first_documents(job, output_root=tmp_path)
    contents = result["company_role_context"].read_text(encoding="utf-8")

    assert "## Junior SWE" in contents
    assert "- Build APIs" in contents
    assert "- English" not in contents
    assert "## Quick links" not in contents


def test_fallback_transferable_uses_closest_software_master(tmp_path: Path) -> None:
    job = _backend_job().model_copy(
        update={
            "job_title": "Junior SWE",
            "requirements": JobRequirements(
                responsibilities=[
                    RequirementItem(
                        name=(
                            "Build features, review code, and maintain cloud "
                            "infrastructure"
                        ),
                        priority=RequirementPriority.REQUIRED,
                    )
                ]
            ),
        }
    )

    result = generate_master_first_documents(job, output_root=tmp_path)

    assert (
        result["classification"].classification_status.value == "FALLBACK_TRANSFERABLE"
    )
    assert (
        result["generation_classification"].selected_domain
        == ApprovedMasterDomain.SOFTWARE_ENGINEERING
    )
    assert result["resume"].output_path.is_file()
    assert result["cover_letter_pdf"].is_file()


def test_substantive_local_description_generates_with_sparse_requirements(
    tmp_path: Path,
) -> None:
    job = _backend_job().model_copy(
        update={
            "job_title": "PASTRY MAKER",
            "original_description": (
                "Prepares raw and auxiliary materials necessary for the manufacturing "
                "process. Weighs and doses ingredients according to recipes and "
                "technological sheets. Prepares doughs and fillings for pastry "
                "products."
            ),
            "requirements": JobRequirements(),
        }
    )

    result = generate_master_first_documents(job, output_root=tmp_path)

    assert result["generation_classification"].selected_domain is not None
    assert result["resume"].output_path.is_file()
    assert result["cover_letter_pdf"].is_file()


def test_fallback_transferable_uses_closest_support_master(tmp_path: Path) -> None:
    job = _backend_job().model_copy(
        update={
            "job_title": "Technical Support Specialist",
            "requirements": JobRequirements(
                responsibilities=[
                    RequirementItem(
                        name="Handle customer cases and resolve application problems",
                        priority=RequirementPriority.REQUIRED,
                    )
                ]
            ),
        }
    )

    result = generate_master_first_documents(job, output_root=tmp_path)

    assert (
        result["classification"].classification_status.value == "FALLBACK_TRANSFERABLE"
    )
    assert (
        result["generation_classification"].selected_domain
        == ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS
    )
    assert result["resume_pdf"].is_file()


def test_no_safe_domain_match_uses_closest_operations_master(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(generation, "_verified_evidence", lambda: {})
    job = _backend_job().model_copy(
        update={
            "job_title": "Operations Coordinator",
            "requirements": JobRequirements(
                responsibilities=[
                    RequirementItem(
                        name="Coordinate operational workflows and reporting",
                        priority=RequirementPriority.REQUIRED,
                    )
                ]
            ),
        }
    )

    result = generate_master_first_documents(job, output_root=tmp_path)

    assert (
        result["classification"].classification_status.value == "NO_SAFE_DOMAIN_MATCH"
    )
    assert (
        result["generation_classification"].selected_domain
        == ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL
    )
    assert result["cover_letter"].output_path.is_file()


def test_missing_mandatory_qualification_does_not_block_generation(
    tmp_path: Path,
) -> None:
    job = _backend_job().model_copy(
        update={
            "requirements": JobRequirements(
                responsibilities=[
                    RequirementItem(
                        name="Develop backend services and REST APIs",
                        priority=RequirementPriority.REQUIRED,
                    )
                ],
                missing_mandatory_qualifications=[
                    RequirementItem(
                        name="Professional license",
                        priority=RequirementPriority.REQUIRED,
                    )
                ],
            )
        }
    )

    result = generate_master_first_documents(job, output_root=tmp_path)

    assert (
        result["classification"].classification_status.value
        == "MANDATORY_QUALIFICATION_MISSING"
    )
    assert (
        result["generation_classification"].selected_domain
        == ApprovedMasterDomain.SOFTWARE_ENGINEERING
    )
    assert result["resume_pdf"].is_file()


def test_standards_output_root_is_rejected() -> None:
    with pytest.raises(UnsafeOutputRootError):
        DocumentGenerator(output_root=ROOT / "standards")
    with pytest.raises(UnsafeOutputRootError):
        PdfFinalizer(output_root=ROOT / "standards")


def test_generated_output_is_not_under_standards(tmp_path: Path) -> None:
    result = generate_master_first_documents(_backend_job(), output_root=tmp_path)
    assert all(
        ROOT / "standards" not in path.parents
        for path in (result["resume"].output_path, result["cover_letter"].output_path)
    )
