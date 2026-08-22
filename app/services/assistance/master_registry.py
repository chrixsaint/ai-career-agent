"""Approved master-document registry and Phase 1 domain-selection contract."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

VACANCY_TITLE_SENIORITY_RULE = (
    "The vacancy title may assist classification but must never determine domain "
    "selection by itself. Seniority labels such as Graduate, Trainee, Working "
    "Student, Intern, Junior, and Associate carry no domain identity. Domain "
    "selection must be derived from the vacancy's substantive responsibilities "
    "and their overlap with verified candidate evidence."
)
"""Governance rule for separating title seniority from domain evidence."""

SENIORITY_EMPLOYMENT_SIGNALS = frozenset(
    {"Graduate", "Trainee", "Working Student", "Intern", "Junior", "Associate"}
)


class ApprovedMasterDomain(str, Enum):
    """Approved domain masters available to the governed generation pipeline."""

    SOFTWARE_ENGINEERING = "software_engineering"
    BIOMEDICAL_SCIENTIFIC_RESEARCH = "biomedical_scientific_research"
    HEALTHCARE_TECHNOLOGY = "healthcare_technology"
    TECHNICAL_SUPPORT_CUSTOMER_SUCCESS = "technical_support_customer_success"
    OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL = (
        "operations_logistics_administrative_technical"
    )


class FallbackStrategy(str, Enum):
    """Fallback disposition for vacancies without an approved evidence match."""

    UNFAMILIAR_ROLE = "unfamiliar_role"


class DomainSelectionStatus(str, Enum):
    """Outcome of selecting an approved master or stopping generation."""

    SELECTED = "selected"
    FALLBACK = "fallback"
    HARD_STOP = "hard_stop"


class ApprovedMaster(BaseModel):
    """Paths and identity for one approved master-document pair."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    domain: ApprovedMasterDomain
    resume_path: Path
    cover_letter_path: Path
    version: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def _require_master_pair(self) -> ApprovedMaster:
        if self.resume_path.name != "master_resume.docx":
            raise ValueError("resume_path must point to master_resume.docx")
        if self.cover_letter_path.name != "master_cover_letter.docx":
            raise ValueError("cover_letter_path must point to master_cover_letter.docx")
        return self


class DomainEvidenceOverlap(BaseModel):
    """Evidence result supplied by the later vacancy-matching phase."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_ids: tuple[str, ...] = ()
    meaningful: bool = False
    score: float | None = None

    @model_validator(mode="after")
    def _require_evidence_for_meaningful_match(self) -> DomainEvidenceOverlap:
        if self.meaningful and not self.evidence_ids:
            raise ValueError("meaningful overlap requires evidence_ids")
        return self


class DomainSelectionResult(BaseModel):
    """Structured Phase 1 result consumed by later master-loading stages."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: DomainSelectionStatus
    selected_domain: ApprovedMasterDomain | None = None
    fallback_strategy: FallbackStrategy | None = None
    supporting_evidence_ids: tuple[str, ...] = ()
    competing_domains: tuple[ApprovedMasterDomain, ...] = ()
    confidence: float | None = None
    mandatory_gaps: tuple[str, ...] = ()
    reason: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def _validate_disposition(self) -> DomainSelectionResult:
        if self.status == DomainSelectionStatus.SELECTED:
            if self.selected_domain is None or self.fallback_strategy is not None:
                raise ValueError("selected result must identify exactly one domain")
        elif self.status == DomainSelectionStatus.FALLBACK:
            if self.selected_domain is not None:
                raise ValueError("fallback result cannot select a master domain")
            if self.fallback_strategy is None:
                raise ValueError("fallback result requires a fallback strategy")
        elif self.status == DomainSelectionStatus.HARD_STOP:
            if self.selected_domain is not None or self.fallback_strategy is not None:
                raise ValueError("hard-stop result cannot select a master or fallback")
        return self


_REGISTRY_DIRECTORY_BY_DOMAIN = {
    ApprovedMasterDomain.SOFTWARE_ENGINEERING: "software_engineering",
    ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH: (
        "biomedical_scientific_research"
    ),
    ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY: "healthcare_technology",
    ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS: (
        "technical_support_customer_success"
    ),
    ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL: (
        "operations_logistics_administrative_technical"
    ),
}


def approved_master_registry(
    repo_root: Path | None = None,
) -> dict[ApprovedMasterDomain, ApprovedMaster]:
    """Return the approved master registry without opening or modifying DOCX files."""
    root = repo_root or Path(__file__).resolve().parents[3]
    return {
        domain: ApprovedMaster(
            domain=domain,
            resume_path=root / "standards" / directory / "master_resume.docx",
            cover_letter_path=(
                root / "standards" / directory / "master_cover_letter.docx"
            ),
            version="1",
        )
        for domain, directory in _REGISTRY_DIRECTORY_BY_DOMAIN.items()
    }


def select_approved_master(
    overlaps: Mapping[ApprovedMasterDomain, DomainEvidenceOverlap],
    *,
    mandatory_gaps: Sequence[str] = (),
) -> DomainSelectionResult:
    """Select a master from precomputed evidence overlap, or stop safely.

    This Phase 1 interface deliberately does not inspect vacancy title keywords.
    Later evidence-matching code supplies the overlap result.
    """
    gaps = tuple(
        dict.fromkeys(str(gap).strip() for gap in mandatory_gaps if str(gap).strip())
    )
    if gaps:
        return DomainSelectionResult(
            status=DomainSelectionStatus.HARD_STOP,
            mandatory_gaps=gaps,
            reason=(
                "Mandatory vacancy requirements are not supported by verified evidence."
            ),
        )

    meaningful = {
        domain: overlap for domain, overlap in overlaps.items() if overlap.meaningful
    }
    if not meaningful:
        return DomainSelectionResult(
            status=DomainSelectionStatus.FALLBACK,
            fallback_strategy=FallbackStrategy.UNFAMILIAR_ROLE,
            reason="No approved domain has meaningful verified evidence overlap.",
        )

    ranked = sorted(
        meaningful.items(),
        key=lambda item: (
            item[1].score is not None,
            item[1].score or 0,
            len(item[1].evidence_ids),
        ),
        reverse=True,
    )
    best_domain, best_overlap = ranked[0]
    tied = [
        domain
        for domain, overlap in ranked
        if (overlap.score, len(overlap.evidence_ids))
        == (best_overlap.score, len(best_overlap.evidence_ids))
    ]
    if len(tied) > 1:
        return DomainSelectionResult(
            status=DomainSelectionStatus.HARD_STOP,
            competing_domains=tuple(tied),
            reason=(
                "Multiple approved domains have indistinguishable meaningful "
                "evidence overlap."
            ),
        )

    return DomainSelectionResult(
        status=DomainSelectionStatus.SELECTED,
        selected_domain=best_domain,
        supporting_evidence_ids=best_overlap.evidence_ids,
        competing_domains=tuple(domain for domain, _ in ranked[1:]),
        confidence=best_overlap.score,
        reason=(
            "Selected the approved domain with the strongest supplied evidence overlap."
        ),
    )


__all__ = [
    "ApprovedMaster",
    "ApprovedMasterDomain",
    "DomainEvidenceOverlap",
    "DomainSelectionResult",
    "DomainSelectionStatus",
    "FallbackStrategy",
    "SENIORITY_EMPLOYMENT_SIGNALS",
    "VACANCY_TITLE_SENIORITY_RULE",
    "approved_master_registry",
    "select_approved_master",
]
