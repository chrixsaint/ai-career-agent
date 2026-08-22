"""Structured vacancy-to-domain classification contract for Phase 1.5."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.assistance.master_registry import ApprovedMasterDomain


class ClassificationStatus(str, Enum):
    """Terminal outcomes of vacancy classification."""

    DOMAIN_SELECTED = "DOMAIN_SELECTED"
    FALLBACK_TRANSFERABLE = "FALLBACK_TRANSFERABLE"
    NO_SAFE_DOMAIN_MATCH = "NO_SAFE_DOMAIN_MATCH"
    MANDATORY_QUALIFICATION_MISSING = "MANDATORY_QUALIFICATION_MISSING"
    AMBIGUOUS_DOMAIN_REQUIRES_REVIEW = "AMBIGUOUS_DOMAIN_REQUIRES_REVIEW"


class ClassificationEmphasis(str, Enum):
    """Emphasis modes that do not create additional master domains."""

    SOFTWARE_DATA = "SOFTWARE_DATA"
    SOFTWARE_QA = "SOFTWARE_QA"
    BIOMEDICAL_LAB = "BIOMEDICAL_LAB"


class EvidenceDimensions(BaseModel):
    """Structured overlap dimensions supplied by verified-evidence matching."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    responsibility_overlap: bool = False
    workflow_overlap: bool = False
    technical_overlap: bool = False
    domain_overlap: bool = False
    deliverable_overlap: bool = False
    qualification_overlap: bool = False

    @property
    def meaningful(self) -> bool:
        return any(self.model_dump().values())


class VerifiedDomainEvidence(BaseModel):
    """Verified candidate evidence supporting one approved domain."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_ids: tuple[str, ...] = ()
    dimensions: EvidenceDimensions = Field(default_factory=EvidenceDimensions)
    directly_verified: bool = False
    transferable: bool = False

    @model_validator(mode="after")
    def _require_evidence_for_match(self) -> VerifiedDomainEvidence:
        if (self.directly_verified or self.transferable) and not self.evidence_ids:
            raise ValueError("matched evidence requires evidence_ids")
        return self


class VacancyClassificationInput(BaseModel):
    """Vacancy facts extracted before domain selection."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = ""
    responsibilities: tuple[str, ...] = ()
    technical_requirements: tuple[str, ...] = ()
    workflows: tuple[str, ...] = ()
    domain_context: tuple[str, ...] = ()
    deliverables: tuple[str, ...] = ()
    mandatory_qualifications: tuple[str, ...] = ()
    missing_mandatory_qualifications: tuple[str, ...] = ()

    @property
    def substantive_text(self) -> str:
        return _normalize(
            " ".join(
                [
                    *self.responsibilities,
                    *self.technical_requirements,
                    *self.workflows,
                    *self.domain_context,
                    *self.deliverables,
                    *self.mandatory_qualifications,
                ]
            )
        )


class ClassificationResult(BaseModel):
    """Explainable result consumed by later master-selection stages."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    selected_domain: ApprovedMasterDomain | None = None
    classification_status: ClassificationStatus
    responsibility_summary: str = ""
    strongest_matching_evidence: tuple[str, ...] = ()
    evidence_dimensions: EvidenceDimensions = Field(default_factory=EvidenceDimensions)
    emphasis: ClassificationEmphasis | None = None
    competing_domains: tuple[ApprovedMasterDomain, ...] = ()
    mandatory_requirements: tuple[str, ...] = ()
    missing_mandatory_requirements: tuple[str, ...] = ()
    transferable_only: bool = False
    fallback_required: bool = False
    hard_stop_reason: str | None = None
    classification_explanation: str = ""

    @model_validator(mode="after")
    def _validate_status_contract(self) -> ClassificationResult:
        selected = self.classification_status == ClassificationStatus.DOMAIN_SELECTED
        if selected != (self.selected_domain is not None):
            raise ValueError(
                "DOMAIN_SELECTED must identify a domain and other statuses must not"
            )
        if self.classification_status == ClassificationStatus.FALLBACK_TRANSFERABLE:
            if not self.fallback_required or self.transferable_only is not True:
                raise ValueError(
                    "FALLBACK_TRANSFERABLE requires fallback_required and "
                    "transferable_only"
                )
        if (
            self.classification_status
            in {
                ClassificationStatus.NO_SAFE_DOMAIN_MATCH,
                ClassificationStatus.MANDATORY_QUALIFICATION_MISSING,
                ClassificationStatus.AMBIGUOUS_DOMAIN_REQUIRES_REVIEW,
            }
            and not self.hard_stop_reason
        ):
            raise ValueError("unsafe classification statuses require hard_stop_reason")
        return self


_SENIORITY_RE = re.compile(
    r"\b(?:graduate|trainee|working student|intern|junior|associate)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class _FunctionalProfile:
    core: tuple[str, ...]
    supporting: tuple[str, ...]
    distinguishing: tuple[str, ...]


def _normalize(value: str) -> str:
    return " ".join(value.lower().split())


def _has_any(text: str, terms: Sequence[str]) -> bool:
    return any(term in text for term in terms)


def _substantive_signals(vacancy: VacancyClassificationInput) -> str:
    """Return functional vacancy text, excluding title-only seniority labels."""
    return vacancy.substantive_text


_SHARED_SKILLS = (
    r"\bpython\b",
    r"\bsql\b",
    r"\bgit(?:hub)?\b",
    r"\btesting\b",
    r"\bpytest\b",
    r"\bdocumentation\b",
    r"\bdata validation\b",
)
_FUNCTIONAL_PROFILES = {
    ApprovedMasterDomain.SOFTWARE_ENGINEERING: _FunctionalProfile(
        core=(
            r"\b(?:develop|build|maintain|design|implement)\w*"
            r"(?:\s+\w+){0,3}\s+software\b(?!\s+testing\b)",
            r"\bsoftware\s+(?:development|developer|engineering)\b",
            r"\b(?:backend|apis?|application logic|service layer)\b",
            r"\b(?:integrat|orchestrat)\w*\b",
            r"\b(?:data ingestion|data processing|data persistence)\b",
        ),
        supporting=(
            r"\b(?:database|normalization)\b",
            r"\b(?:deploy|deployment|release|production readiness)\b",
        ),
        distinguishing=(
            r"\b(?:rest api|microservices?|software architecture|"
            r"automation software|software development)\b",
        ),
    ),
    ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH: _FunctionalProfile(
        core=(
            r"\b(?:scientific investigation|experimental design|laboratory research)\b",
            r"\b(?:experimental analysis|research methodology|scientific reporting)\b",
            r"\b(?:fabricat|electrospin|crosslink|characteriz)\w*\b",
        ),
        supporting=(
            r"\b(?:sem|atr[- ]ftir|gravimetric analysis|quantitative data analysis)\b",
            r"\b(?:reproducible procedures?|statistical analysis)\b",
        ),
        distinguishing=(
            r"\b(?:biomaterials?|tissue engineering|scaffold\w*|biomimetic)\b",
        ),
    ),
    ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY: _FunctionalProfile(
        core=(
            r"\b(?:healthcare|health data|healthcare data|digital health|"
            r"medical technology)\b",
            r"\bbiomedical\b",
            r"\b(?:interoperability|clinical systems?|patient data)\b",
            r"\bbiomedical research data\b",
        ),
        supporting=(
            r"\b(?:structured documentation|data governance|data privacy)\b",
            r"\b(?:rest api|database design|data validation)\b",
        ),
        distinguishing=(r"\b(?:health|medical|clinical|patient)\w*\b",),
    ),
    ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS: _FunctionalProfile(
        core=(
            r"\btechnical support\b",
            r"\bcustomer support\b",
            r"\bissue investigation\b",
            r"\b(?:troubleshoot|diagnos|investigat)\w*"
            r"(?:\s+\w+){0,2}\s+(?:technical issues?|incidents?|problems?)\b",
            r"\b(?:customer|support)\s+(?:tickets?|requests?)\b",
        ),
        supporting=(
            r"\b(?:sla|escalat|help desk|issue reproduction|user assistance)\w*\b",
            r"\b(?:support resolution|incident investigation)\b",
        ),
        distinguishing=(r"\b(?:zendesk|ticketing|end users?|customers?)\b",),
    ),
    ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL: (
        _FunctionalProfile(
            core=(
                r"\b(?:process coordination|workflow management|process management|"
                r"structured workflows?)\b",
                r"\b(?:administrative coordination|record keeping)\b",
                r"\b(?:operations support|technical coordination)\b",
            ),
            supporting=(
                r"\b(?:process documentation|procedure documentation|"
                r"technical reporting|"
                r"technical reports?)\b",
                r"\b(?:systematic evaluation|quality control|process reliability)\b",
            ),
            distinguishing=(
                r"\b(?:administrative|workflow|operational|logistics)\w*\b",
            ),
        )
    ),
}


def _matched_signals(text: str, signals: Sequence[str]) -> int:
    return sum(bool(re.search(signal, text, re.IGNORECASE)) for signal in signals)


def _profile_score(text: str, profile: _FunctionalProfile) -> tuple[int, int, int]:
    core = _matched_signals(text, profile.core)
    supporting = _matched_signals(text, profile.supporting)
    distinguishing = _matched_signals(text, profile.distinguishing)
    return core, supporting, distinguishing


def _score_is_confident(score: tuple[int, int, int]) -> bool:
    core, supporting, distinguishing = score
    return (
        core >= 1
        or (core >= 1 and distinguishing >= 1)
        or (core >= 1 and supporting >= 1)
    )


def _classify_function(
    vacancy: VacancyClassificationInput,
) -> tuple[ApprovedMasterDomain | None, ClassificationEmphasis | None, str]:
    text = _substantive_signals(vacancy)
    scores = {
        domain: _profile_score(text, profile)
        for domain, profile in _FUNCTIONAL_PROFILES.items()
    }
    software_score = scores[ApprovedMasterDomain.SOFTWARE_ENGINEERING]
    software_action = _matched_signals(
        text, _FUNCTIONAL_PROFILES[ApprovedMasterDomain.SOFTWARE_ENGINEERING].core[:4]
    ) > 0
    software_quality = _has_any(
        text,
        (
            "test automation",
            "automated testing",
            "software testing",
            "pytest",
            "quality checks",
            "defect prevention",
            "verification",
        ),
    )
    software_data = software_score[1] > 0
    software_context = (
        _score_is_confident(software_score)
        or software_quality
        or ("python" in text and "data" in text)
    )
    health_score = scores[ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY]
    health_context = health_score[0] >= 2 or (
        health_score[0] >= 1 and health_score[1] >= 1
    )
    research_score = scores[ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH]
    research_work = _score_is_confident(research_score)
    support_score = scores[ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS]
    support_work = _score_is_confident(support_score)
    operations_score = scores[
        ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL
    ]
    operations_work = _score_is_confident(operations_score)

    hybrid_computational_work = software_context
    if health_context and software_context and hybrid_computational_work:
        return (
            ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
            None,
            "Substantive biomedical context is combined with software/data work.",
        )
    if health_context:
        return (
            ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY,
            None,
            "Dominant responsibilities concern healthcare data, systems, "
            "or technology.",
        )
    if software_context:
        emphasis = (
            ClassificationEmphasis.SOFTWARE_QA
            if software_quality and not software_action
            else ClassificationEmphasis.SOFTWARE_DATA
            if software_data and not software_action
            else None
        )
        return (
            ApprovedMasterDomain.SOFTWARE_ENGINEERING,
            emphasis,
            (
                "Dominant responsibilities are software, data, API, database, "
                "or verification work."
            ),
        )
    if research_work:
        emphasis = (
            ClassificationEmphasis.BIOMEDICAL_LAB if "laboratory" in text else None
        )
        return (
            ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH,
            emphasis,
            (
                "Dominant responsibilities are scientific investigation, "
                "experimental work, or research reporting."
            ),
        )
    if support_work:
        return (
            ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS,
            None,
            (
                "Dominant responsibilities are technical investigation, "
                "troubleshooting, or support assistance."
            ),
        )
    if operations_work:
        return (
            ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL,
            None,
            (
                "Dominant responsibilities are process, records, or technical "
                "coordination work."
            ),
        )
    return (
        None,
        None,
        "Substantive responsibilities do not establish an approved domain.",
    )


def classify_vacancy(
    vacancy: VacancyClassificationInput,
    evidence_by_domain: Mapping[ApprovedMasterDomain, VerifiedDomainEvidence],
) -> ClassificationResult:
    """Classify a vacancy from substantive function and verified evidence overlap."""
    missing = tuple(dict.fromkeys(vacancy.missing_mandatory_qualifications))
    if missing:
        return ClassificationResult(
            classification_status=ClassificationStatus.MANDATORY_QUALIFICATION_MISSING,
            responsibility_summary=" ".join(vacancy.responsibilities),
            mandatory_requirements=vacancy.mandatory_qualifications,
            missing_mandatory_requirements=missing,
            hard_stop_reason=(
                "Mandatory qualification is absent from verified evidence."
            ),
            classification_explanation="Generation must stop before domain selection.",
        )

    selected, emphasis, reason = _classify_function(vacancy)
    if selected is None:
        transferable = any(item.transferable for item in evidence_by_domain.values())
        if transferable:
            return ClassificationResult(
                classification_status=ClassificationStatus.FALLBACK_TRANSFERABLE,
                responsibility_summary=" ".join(vacancy.responsibilities),
                transferable_only=True,
                fallback_required=True,
                strongest_matching_evidence=tuple(
                    evidence_id
                    for item in evidence_by_domain.values()
                    for evidence_id in item.evidence_ids
                    if item.transferable
                ),
                hard_stop_reason=(
                    "No direct domain function was established; transferable "
                    "evidence may be reviewed conservatively."
                ),
                classification_explanation=reason,
            )
        return ClassificationResult(
            classification_status=ClassificationStatus.NO_SAFE_DOMAIN_MATCH,
            responsibility_summary=" ".join(vacancy.responsibilities),
            hard_stop_reason="No safe approved-domain evidence match exists.",
            classification_explanation=reason,
        )

    evidence = evidence_by_domain.get(selected, VerifiedDomainEvidence())
    if not evidence.directly_verified and not evidence.transferable:
        return ClassificationResult(
            classification_status=ClassificationStatus.NO_SAFE_DOMAIN_MATCH,
            responsibility_summary=" ".join(vacancy.responsibilities),
            competing_domains=tuple(evidence_by_domain),
            hard_stop_reason=(
                "The vacancy function lacks verified candidate evidence overlap."
            ),
            classification_explanation=reason,
        )

    return ClassificationResult(
        selected_domain=selected,
        classification_status=ClassificationStatus.DOMAIN_SELECTED,
        responsibility_summary=" ".join(vacancy.responsibilities),
        strongest_matching_evidence=evidence.evidence_ids,
        evidence_dimensions=evidence.dimensions,
        emphasis=emphasis,
        competing_domains=tuple(
            domain for domain in evidence_by_domain if domain != selected
        ),
        mandatory_requirements=vacancy.mandatory_qualifications,
        transferable_only=not evidence.directly_verified,
        classification_explanation=reason,
    )


__all__ = [
    "ClassificationEmphasis",
    "ClassificationResult",
    "ClassificationStatus",
    "EvidenceDimensions",
    "VacancyClassificationInput",
    "VerifiedDomainEvidence",
    "classify_vacancy",
]
