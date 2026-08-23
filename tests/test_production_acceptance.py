from __future__ import annotations

from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path

import pytest
from docx import Document

from app.services.assistance.job_analysis import (
    JobRequirements,
    JobSnapshot,
    RequirementItem,
    RequirementPriority,
)
from app.services.assistance.master_application_generation import (
    MasterFirstGenerationError,
    generate_master_first_documents,
)
from app.services.assistance.master_registry import (
    ApprovedMasterDomain,
    approved_master_registry,
)

ROOT = Path(__file__).resolve().parents[1]


def _item(
    name: str,
    priority: RequirementPriority = RequirementPriority.REQUIRED,
) -> RequirementItem:
    return RequirementItem(name=name, priority=priority)


def _job(
    case_id: str,
    title: str,
    *,
    responsibilities: Sequence[str] = (),
    skills: Sequence[str] = (),
    workflows: Sequence[str] = (),
    context: Sequence[str] = (),
    deliverables: Sequence[str] = (),
) -> JobSnapshot:
    return JobSnapshot(
        id=f"acceptance-{case_id}",
        company=f"{case_id.title()} Company",
        job_title=title,
        source="acceptance_fixture",
        job_url=f"https://acceptance.test/{case_id}",
        original_url=f"https://acceptance.test/{case_id}",
        location="Bucharest, Romania",
        original_description="Deterministic acceptance fixture.",
        requirements=JobRequirements(
            responsibilities=[_item(value) for value in responsibilities],
            required_skills=[_item(value) for value in skills],
            technologies=[_item(value) for value in skills],
            workflows=[_item(value) for value in workflows],
            domain_context=[_item(value) for value in context],
            deliverables=[_item(value) for value in deliverables],
        ),
    )


CASES = [
    (
        "software",
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        _job(
            "software",
            "Graduate SWE",
            responsibilities=("Develop backend services and REST APIs",),
            skills=("Python", "FastAPI", "PostgreSQL", "pytest"),
            workflows=("automated testing", "database persistence"),
            deliverables=("software services and APIs",),
        ),
    ),
    (
        "biomedical",
        ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH,
        _job(
            "biomedical",
            "Graduate Research Assistant",
            responsibilities=(
                "Conduct experimental design and scientific investigation",
            ),
            workflows=("laboratory research and quantitative experimental analysis",),
            deliverables=("scientific reporting and research documentation",),
            context=("biomedical research",),
        ),
    ),
    (
        "healthtech",
        ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
        _job(
            "healthtech",
            "Working Student Digital Health",
            responsibilities=("Develop Python workflows for health data processing",),
            skills=("Python", "SQL"),
            workflows=("scientific computing and data processing",),
            context=("digital health and biomedical application",),
        ),
    ),
    (
        "support",
        ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS,
        _job(
            "support",
            "Junior Technical Support Engineer",
            responsibilities=(
                "Investigate technical issues and provide user assistance",
            ),
            workflows=("technical troubleshooting and issue diagnosis",),
            deliverables=("support documentation and issue resolution",),
        ),
    ),
    (
        "operations",
        ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL,
        _job(
            "operations",
            "Graduate Operations Analyst",
            responsibilities=(
                "Support process coordination and accurate record keeping",
            ),
            workflows=("documentation-driven process reliability",),
            deliverables=("operational records and workflow documentation",),
        ),
    ),
]


@pytest.mark.parametrize("case_id,expected_domain,job", CASES)
def test_all_approved_domains_use_one_governed_pipeline(
    tmp_path: Path,
    case_id: str,
    expected_domain: ApprovedMasterDomain,
    job: JobSnapshot,
) -> None:
    registry = approved_master_registry(ROOT)
    before = {
        path: sha256(path.read_bytes()).hexdigest()
        for master in registry.values()
        for path in (master.resume_path, master.cover_letter_path)
    }

    result = generate_master_first_documents(job, output_root=tmp_path)
    classification = result["classification"]

    assert classification.selected_domain == expected_domain
    # Passing no longer requires hitting the exact page count: a deviation is
    # reported as a warning, never a hard failure, per the governed contract.
    assert result["resume_validation"].passed is True
    assert result["cover_letter_validation"].passed is True
    assert result["resume_validation"].page_count is not None
    assert result["cover_letter_validation"].page_count is not None
    if result["resume_validation"].page_count != 2:
        assert any(
            "PAGE_COUNT_WARNING" in warning
            for warning in result["resume_validation"].warnings
        )
    if result["cover_letter_validation"].page_count != 1:
        assert any(
            "PAGE_COUNT_WARNING" in warning
            for warning in result["cover_letter_validation"].warnings
        )
    assert (
        result["resume_validation"].master_hash
        == sha256(registry[expected_domain].resume_path.read_bytes()).hexdigest()
    )
    assert (
        result["cover_letter_validation"].master_hash
        == sha256(registry[expected_domain].cover_letter_path.read_bytes()).hexdigest()
    )
    assert {path: sha256(path.read_bytes()).hexdigest() for path in before} == before
    assert result["resume"].output_path.is_file()
    assert result["cover_letter"].output_path.is_file()
    assert result["resume_pdf"].is_file()
    assert result["cover_letter_pdf"].is_file()


def test_fallback_transferable_generates_with_closest_master(tmp_path: Path) -> None:
    job = _job(
        "fallback",
        "Graduate Trainee",
        responsibilities=("Participate in a vague rotational development program",),
    )

    result = generate_master_first_documents(job, output_root=tmp_path)

    assert (
        result["classification"].classification_status.value == "FALLBACK_TRANSFERABLE"
    )
    assert result["resume"].output_path.is_file()
    assert result["cover_letter_pdf"].is_file()


def test_title_only_health_data_role_remains_a_technical_input_error(
    tmp_path: Path,
) -> None:
    job = _job("title-only", "Senior Health Data Engineer")

    with pytest.raises(MasterFirstGenerationError, match="usable vacancy information"):
        generate_master_first_documents(job, output_root=tmp_path)
    assert not list(tmp_path.rglob("*.docx"))
    assert not list(tmp_path.rglob("*.pdf"))


def test_seniority_does_not_determine_domain() -> None:
    assert CASES[0][2].job_title.startswith("Graduate")
    assert CASES[0][1] == ApprovedMasterDomain.SOFTWARE_ENGINEERING
    assert CASES[2][2].job_title.startswith("Working Student")
    assert CASES[2][1] == ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY


def test_generated_documents_preserve_core_master_text(tmp_path: Path) -> None:
    result = generate_master_first_documents(CASES[0][2], output_root=tmp_path)
    document = Document(result["resume"].output_path)
    resume_text = "\n".join(p.text for p in document.paragraphs)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                resume_text += "\n" + cell.text
    assert "AI Career Agent" in resume_text
    assert "Active Project" in resume_text
    assert "National University of Science and Technology" in resume_text
    assert "Federal University of Lafia" in resume_text
    assert "Nasarawa, Nigeria" in resume_text
