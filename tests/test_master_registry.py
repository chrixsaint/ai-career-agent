from pathlib import Path

import pytest
from pydantic import ValidationError

from app.services.assistance.master_registry import (
    SENIORITY_EMPLOYMENT_SIGNALS,
    VACANCY_TITLE_SENIORITY_RULE,
    ApprovedMasterDomain,
    DomainEvidenceOverlap,
    DomainSelectionStatus,
    FallbackStrategy,
    approved_master_registry,
    select_approved_master,
)

EXPECTED_DOMAINS = {
    ApprovedMasterDomain.SOFTWARE_ENGINEERING,
    ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH,
    ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
    ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS,
    ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL,
}


def test_registry_contains_all_approved_master_pairs() -> None:
    registry = approved_master_registry(Path.cwd())

    assert set(registry) == EXPECTED_DOMAINS
    for master in registry.values():
        assert master.resume_path.name == "master_resume.docx"
        assert master.cover_letter_path.name == "master_cover_letter.docx"
        assert master.resume_path.is_file()
        assert master.cover_letter_path.is_file()
        assert master.version


def test_domain_selection_uses_supplied_evidence_overlap() -> None:
    result = select_approved_master(
        {
            ApprovedMasterDomain.SOFTWARE_ENGINEERING: DomainEvidenceOverlap(
                evidence_ids=("ev_python", "ev_project"),
                meaningful=True,
                score=0.8,
            ),
            ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH: DomainEvidenceOverlap(
                evidence_ids=("ev_research",),
                meaningful=True,
                score=0.4,
            ),
        }
    )

    assert result.status == DomainSelectionStatus.SELECTED
    assert result.selected_domain == ApprovedMasterDomain.SOFTWARE_ENGINEERING
    assert result.supporting_evidence_ids == ("ev_python", "ev_project")
    assert (
        ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH in result.competing_domains
    )


def test_domain_selection_has_no_vacancy_title_input() -> None:
    result = select_approved_master(
        {
            ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH: DomainEvidenceOverlap(
                evidence_ids=("ev_research",), meaningful=True, score=1.0
            )
        }
    )

    assert result.selected_domain == ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH


def test_seniority_labels_are_not_domain_identifiers() -> None:
    assert SENIORITY_EMPLOYMENT_SIGNALS == {
        "Graduate",
        "Trainee",
        "Working Student",
        "Intern",
        "Junior",
        "Associate",
    }
    assert VACANCY_TITLE_SENIORITY_RULE == (
        "The vacancy title may assist classification but must never determine domain "
        "selection by itself. Seniority labels such as Graduate, Trainee, Working "
        "Student, Intern, Junior, and Associate carry no domain identity. Domain "
        "selection must be derived from the vacancy's substantive responsibilities "
        "and their overlap with verified candidate evidence."
    )

    # A title made only from seniority/employment-type language has no evidence
    # overlap and therefore cannot select an approved domain.
    result = select_approved_master({})
    assert result.status == DomainSelectionStatus.FALLBACK
    assert result.selected_domain is None


def test_no_meaningful_overlap_returns_unfamiliar_role_fallback() -> None:
    result = select_approved_master(
        {domain: DomainEvidenceOverlap() for domain in EXPECTED_DOMAINS}
    )

    assert result.status == DomainSelectionStatus.FALLBACK
    assert result.fallback_strategy == FallbackStrategy.UNFAMILIAR_ROLE
    assert result.selected_domain is None


def test_missing_mandatory_requirement_hard_stops_before_fallback() -> None:
    result = select_approved_master({}, mandatory_gaps=("Required license",))

    assert result.status == DomainSelectionStatus.HARD_STOP
    assert result.mandatory_gaps == ("Required license",)
    assert result.fallback_strategy is None


def test_indistinguishable_domain_overlap_hard_stops() -> None:
    overlap = DomainEvidenceOverlap(
        evidence_ids=("ev_shared",), meaningful=True, score=0.5
    )
    result = select_approved_master(
        {
            ApprovedMasterDomain.SOFTWARE_ENGINEERING: overlap,
            ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY: overlap,
        }
    )

    assert result.status == DomainSelectionStatus.HARD_STOP
    assert set(result.competing_domains) == {
        ApprovedMasterDomain.SOFTWARE_ENGINEERING,
        ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
    }


def test_meaningful_overlap_requires_evidence_ids() -> None:
    with pytest.raises(ValidationError):
        DomainEvidenceOverlap(meaningful=True)
