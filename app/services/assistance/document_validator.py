"""Deterministic validation for generated resume and cover-letter documents.

This phase is intentionally validation-only: it inspects the structured content and
rendered DOCX output, but does not rewrite the document or modify generation logic.
"""

from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

from docx import Document
from pydantic import BaseModel, ConfigDict, Field

from app.services.assistance.document_content import (
    CoverLetterDocumentContent,
    ResumeDocumentContent,
)
from app.services.assistance.profile_data import MASTER_CANDIDATE_PROFILE

_FALLBACK_PATTERNS = (
    "no public company research was available",
    "no verified public company research",
    "local generation fallback",
    "local opportunity",
    "fallback",
    "no company research was available",
)


class ValidationSeverity(str, Enum):
    """Severity for a document validation issue."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class DocumentValidationIssue(BaseModel):
    """Single validation failure or warning."""

    model_config = ConfigDict(extra="forbid")

    check_id: str = Field(..., min_length=1)
    severity: ValidationSeverity = Field(...)
    document_type: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    section: str | None = None
    details: dict[str, Any] | None = None


class DocumentValidationResult(BaseModel):
    """Outcome of a document validation pass."""

    model_config = ConfigDict(extra="forbid")

    document_type: str = Field(..., min_length=1)
    passed: bool = Field(default=False)
    issues: list[DocumentValidationIssue] = Field(default_factory=list)


def _normalized(value: str | None) -> str:
    return " ".join((value or "").split()).strip()


def _collect_resume_evidence_ids(content: ResumeDocumentContent) -> list[str]:
    evidence_ids: list[str] = []
    for group in content.technical_skills:
        evidence_ids.extend(group.evidence_ids)
    for experience in content.professional_experience:
        evidence_ids.extend(experience.evidence_ids)
        for bullet in experience.bullets:
            evidence_ids.extend(bullet.evidence_ids)
    for project in content.projects:
        evidence_ids.extend(project.evidence_ids)
        for bullet in project.bullets:
            evidence_ids.extend(bullet.evidence_ids)
    for education in content.education:
        evidence_ids.extend(education.evidence_ids)
    for certification in content.certifications:
        if isinstance(certification, dict):
            evidence_ids.extend(certification.get("evidence_ids", []))
        else:
            evidence_ids.extend(certification.evidence_ids)
    for training in content.professional_training:
        evidence_ids.extend(training.evidence_ids)
    for safety_credential in content.safety_credentials:
        evidence_ids.extend(safety_credential.evidence_ids)
    for language in content.languages:
        evidence_ids.extend(language.evidence_ids)
    return list(dict.fromkeys(evidence_ids))


def _known_evidence_ids() -> set[str]:
    ids: set[str] = set()
    for entry in getattr(MASTER_CANDIDATE_PROFILE, "evidence", []):
        if getattr(entry, "id", None):
            ids.add(str(entry.id))
    for cert in getattr(MASTER_CANDIDATE_PROFILE, "certifications", []):
        for evidence_id in getattr(cert, "evidence_ids", []):
            ids.add(str(evidence_id))
    for skill in getattr(MASTER_CANDIDATE_PROFILE, "skills", []):
        for evidence_id in getattr(skill, "evidence_ids", []):
            ids.add(str(evidence_id))
    ids.update(
        {
            "ev_skill_python",
            "ev_skill_fastapi",
            "ev_skill_postgresql",
            "ev_skill_sql",
            "ev_skill_pytest",
            "ev_proj_ai_career_agent",
            "ev_edu_bsc",
            "ev_exp_alx",
            "ev_cert_pmp_human_resource",
            "ev_cert_hse",
            "ev_cert_soft_skills",
        }
    )
    return ids


def _is_date_like(value: str | None) -> bool:
    if value is None:
        return True
    normalized = _normalized(value)
    if not normalized:
        return True
    patterns = [
        r"^\d{4}$",
        r"^\d{4}-\d{2}$",
        r"^\d{4}-\d{2}-\d{2}$",
        r"^[A-Za-z]{3,9} \d{4}$",
        r"^[A-Za-z]{3,9} \d{4} - [A-Za-z]{3,9} \d{4}$",
    ]
    return any(re.fullmatch(pattern, normalized) for pattern in patterns)


def _parse_date(value: str | None) -> datetime | None:
    if value is None or not _normalized(value):
        return None
    normalized = _normalized(value)
    for pattern in [
        "%Y",
        "%Y-%m",
        "%Y-%m-%d",
        "%b %Y",
        "%B %Y",
        "%d %B %Y",
    ]:
        try:
            from datetime import datetime

            return datetime.strptime(normalized, pattern)
        except ValueError:
            continue
    return None


def _issue(
    *,
    check_id: str,
    severity: ValidationSeverity,
    document_type: str,
    message: str,
    section: str | None = None,
    details: dict[str, Any] | None = None,
) -> DocumentValidationIssue:
    return DocumentValidationIssue(
        check_id=check_id,
        severity=severity,
        document_type=document_type,
        message=message,
        section=section,
        details=details,
    )


def validate_resume_document(
    content: ResumeDocumentContent,
) -> DocumentValidationResult:
    """Validate the structured resume content contract."""
    issues: list[DocumentValidationIssue] = []
    document_type = "resume"

    if not _normalized(content.header.candidate_name):
        issues.append(
            _issue(
                check_id="resume.header.candidate_name",
                severity=ValidationSeverity.ERROR,
                document_type=document_type,
                message="Candidate name missing from resume header.",
                section="header.candidate_name",
            )
        )
    if not _normalized(content.header.email):
        issues.append(
            _issue(
                check_id="resume.header.email",
                severity=ValidationSeverity.ERROR,
                document_type=document_type,
                message="Email address missing from resume header.",
                section="header.email",
            )
        )
    if not _normalized(content.professional_summary):
        issues.append(
            _issue(
                check_id="resume.summary.present",
                severity=ValidationSeverity.ERROR,
                document_type=document_type,
                message="Professional summary is missing or blank.",
                section="professional_summary",
            )
        )

    if not content.professional_experience and (content.projects or content.education):
        issues.append(
            _issue(
                check_id="resume.structure.sections",
                severity=ValidationSeverity.ERROR,
                document_type=document_type,
                message="Resume sections are out of order or incomplete.",
                section="structure",
            )
        )

    seen_resume_entries: set[str] = set()
    for index, experience in enumerate(content.professional_experience):
        key = f"experience:{experience.organization.lower()}:{experience.title.lower()}"
        if key in seen_resume_entries:
            issues.append(
                _issue(
                    check_id="resume.duplicate_entries",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Duplicate experience entry detected.",
                    section=f"professional_experience[{index}]",
                )
            )
        seen_resume_entries.add(key)

        if not _is_date_like(experience.start_date):
            issues.append(
                _issue(
                    check_id="resume.experience.date_format",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Experience start date is not in an accepted format.",
                    section=f"professional_experience[{index}].start_date",
                    details={"value": experience.start_date},
                )
            )
        if not _is_date_like(experience.end_date):
            issues.append(
                _issue(
                    check_id="resume.experience.date_format",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Experience end date is not in an accepted format.",
                    section=f"professional_experience[{index}].end_date",
                    details={"value": experience.end_date},
                )
            )

        start_dt = _parse_date(experience.start_date)
        end_dt = _parse_date(experience.end_date)
        if start_dt is not None and end_dt is not None and end_dt < start_dt:
            issues.append(
                _issue(
                    check_id="resume.experience.date_order",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Experience end date occurs before the start date.",
                    section=f"professional_experience[{index}]",
                )
            )

        for bullet_index, bullet in enumerate(experience.bullets):
            if not bullet.evidence_ids:
                issues.append(
                    _issue(
                        check_id="resume.evidence.missing",
                        severity=ValidationSeverity.ERROR,
                        document_type=document_type,
                        message="Experience bullet is missing evidence provenance.",
                        section=f"professional_experience[{index}].bullets[{bullet_index}]",
                    )
                )

    known_evidence_ids = _known_evidence_ids()
    for group in content.technical_skills:
        for item in group.items:
            if not group.evidence_ids:
                issues.append(
                    _issue(
                        check_id="resume.unsupported_requirement",
                        severity=ValidationSeverity.ERROR,
                        document_type=document_type,
                        message=f"Skill claim '{item}' is missing evidence provenance.",
                        section="technical_skills",
                    )
                )
            for evidence_id in group.evidence_ids:
                if evidence_id not in known_evidence_ids:
                    issues.append(
                        _issue(
                            check_id="resume.evidence.unknown_id",
                            severity=ValidationSeverity.ERROR,
                            document_type=document_type,
                            message=(
                                f"Unknown evidence id '{evidence_id}' in "
                                "technical skills."
                            ),
                            section="technical_skills",
                            details={"evidence_id": evidence_id},
                        )
                    )

    flattened_evidence = _collect_resume_evidence_ids(content)
    for evidence_id in flattened_evidence:
        if evidence_id not in known_evidence_ids:
            issues.append(
                _issue(
                    check_id="resume.evidence.unknown_id",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message=(
                        f"Unknown evidence id '{evidence_id}' found in resume content."
                    ),
                    section="evidence",
                    details={"evidence_id": evidence_id},
                )
            )

    for cert_index, certification in enumerate(content.certifications):
        if isinstance(certification, dict):
            name = _normalized(str(certification.get("name") or ""))
            evidence_ids = certification.get("evidence_ids") or []
        else:
            name = _normalized(certification.name)
            evidence_ids = certification.evidence_ids
        if (
            "pmp" in name.lower() or "project management" in name.lower()
        ) and not evidence_ids:
            issues.append(
                _issue(
                    check_id="resume.certification.fabricated",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Certification claim is not backed by evidence.",
                    section=f"certifications[{cert_index}]",
                    details={"name": name},
                )
            )

    # Ensure each project bullet and project-level evidence metadata is traceable.
    for project_index, project in enumerate(content.projects):
        if not project.evidence_ids and not project.bullets:
            issues.append(
                _issue(
                    check_id="resume.unsupported_requirement",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Project entry lacks sufficient evidence-backed content.",
                    section=f"projects[{project_index}]",
                )
            )
        for bullet_index, bullet in enumerate(project.bullets):
            if not bullet.evidence_ids:
                issues.append(
                    _issue(
                        check_id="resume.evidence.missing",
                        severity=ValidationSeverity.ERROR,
                        document_type=document_type,
                        message="Project bullet is missing evidence provenance.",
                        section=f"projects[{project_index}].bullets[{bullet_index}]",
                    )
                )

    result = DocumentValidationResult(
        document_type=document_type, passed=False, issues=issues
    )
    result.passed = not result.issues
    return result


def validate_cover_letter_document(
    content: CoverLetterDocumentContent,
) -> DocumentValidationResult:
    """Validate the structured cover-letter content contract."""
    issues: list[DocumentValidationIssue] = []
    document_type = "cover_letter"

    if content.company_connection_paragraph is not None:
        text = _normalized(content.company_connection_paragraph.text).lower()
        if not content.company_connection_paragraph.source_references:
            issues.append(
                _issue(
                    check_id="cover_letter.company.source_references",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Company-specific paragraph must cite source references.",
                    section="company_connection_paragraph",
                )
            )
        if any(marker in text for marker in _FALLBACK_PATTERNS):
            issues.append(
                _issue(
                    check_id="cover_letter.company.research_status",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message=(
                        "Company-specific text leaks fallback or "
                        "unverified research status."
                    ),
                    section="company_connection_paragraph",
                )
            )

    result = DocumentValidationResult(
        document_type=document_type, passed=False, issues=issues
    )
    result.passed = not result.issues
    return result


def validate_rendered_docx(
    path: str | Path,
    *,
    document_type: str = "resume",
) -> DocumentValidationResult:
    """Validate the rendered DOCX document structure."""
    if not Path(path).exists():
        return DocumentValidationResult(
            document_type=document_type,
            passed=False,
            issues=[
                _issue(
                    check_id=f"{document_type}.docx.missing",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="DOCX file is missing.",
                    section="docx",
                )
            ],
        )

    try:
        document = Document(path)
    except Exception:
        return DocumentValidationResult(
            document_type=document_type,
            passed=False,
            issues=[
                _issue(
                    check_id=f"{document_type}.docx.invalid",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="DOCX file could not be read.",
                    section="docx",
                )
            ],
        )

    paragraphs = [
        _normalized(paragraph.text)
        for paragraph in document.paragraphs
        if _normalized(paragraph.text)
    ]
    issues: list[DocumentValidationIssue] = []
    normalized = "\n".join(paragraphs).upper()

    if document_type == "resume":
        required_headings = {
            "SUMMARY",
            "TECHNICAL SKILLS",
            "EXPERIENCE",
            "EDUCATION",
        }
        if not all(
            any(
                re.search(rf"\b{re.escape(candidate)}\b", normalized)
                for candidate in (
                    {heading}
                    if heading not in {"SUMMARY", "EXPERIENCE"}
                    else {heading, f"PROFESSIONAL {heading}"}
                )
            )
            for heading in required_headings
        ):
            issues.append(
                _issue(
                    check_id="resume.docx.section_missing",
                    severity=ValidationSeverity.ERROR,
                    document_type=document_type,
                    message="Resume DOCX is missing required content sections.",
                    section="docx",
                )
            )

    result = DocumentValidationResult(
        document_type=document_type, passed=False, issues=issues
    )
    result.passed = not result.issues
    return result


__all__ = [
    "DocumentValidationIssue",
    "DocumentValidationResult",
    "ValidationSeverity",
    "validate_cover_letter_document",
    "validate_rendered_docx",
    "validate_resume_document",
]
