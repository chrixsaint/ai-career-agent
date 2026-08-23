"""Master-first application document orchestration.

This service is the production bridge from a classified vacancy to the Phase 3
controlled mutation result. It does not synthesize document content or render
PDFs.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from app.services.assistance.document_validation_gate import (
    require_valid_final_document,
)
from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
    EvidenceDimensions,
    VacancyClassificationInput,
    VerifiedDomainEvidence,
    classify_vacancy,
)
from app.services.assistance.job_analysis import JobSnapshot, RequirementItem
from app.services.assistance.master_loader import (
    MasterDocumentType,
    MasterSnapshot,
    load_approved_master,
)
from app.services.assistance.master_mutation import (
    MutationPlan,
    MutationPolicy,
    mutate_master,
)
from app.services.assistance.master_registry import ApprovedMasterDomain
from app.services.assistance.output_safety import ensure_generated_output_root
from app.services.assistance.pdf_finalization import PdfFinalizer
from app.services.assistance.placeholder_semantics import (
    build_company_name,
    build_date,
    build_role_title,
)


class MasterFirstGenerationError(RuntimeError):
    """Raised when master-first generation cannot safely proceed."""


class PageBudgetExceededError(MasterFirstGenerationError):
    """Deprecated: page count is no longer a generation hard stop.

    Kept only so any lingering `except PageBudgetExceededError` clauses do not
    break at import time. This error is never raised by this module anymore;
    page-count deviations surface as `PAGE_COUNT_WARNING` entries on the
    validation result instead.
    """


def _requirements(job: JobSnapshot) -> VacancyClassificationInput:
    requirements = job.requirements

    def names(
        items: tuple[RequirementItem, ...] | list[RequirementItem],
    ) -> tuple[str, ...]:
        return tuple(item.name for item in items)

    return VacancyClassificationInput(
        title=job.job_title,
        responsibilities=names(requirements.responsibilities),
        technical_requirements=names(
            [
                *requirements.required_skills,
                *requirements.preferred_skills,
                *requirements.technologies,
            ]
        ),
        workflows=names(requirements.workflows),
        domain_context=names(requirements.domain_context),
        deliverables=names(requirements.deliverables),
        mandatory_qualifications=names(
            [
                *requirements.required_qualifications,
                *requirements.certifications,
            ]
        ),
        missing_mandatory_qualifications=names(
            requirements.missing_mandatory_qualifications
        ),
    )


def _verified_evidence() -> dict[ApprovedMasterDomain, VerifiedDomainEvidence]:
    dimensions = EvidenceDimensions(
        responsibility_overlap=True,
        workflow_overlap=True,
        technical_overlap=True,
        domain_overlap=True,
        deliverable_overlap=True,
        qualification_overlap=True,
    )
    return {
        ApprovedMasterDomain.SOFTWARE_ENGINEERING: VerifiedDomainEvidence(
            evidence_ids=(
                "ev_exp_alx",
                "ev_proj_ai_career_agent",
                "ev_skill_fastapi",
                "ev_skill_pytest",
            ),
            dimensions=dimensions,
            directly_verified=True,
        ),
        ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH: VerifiedDomainEvidence(
            evidence_ids=("ev_exp_msc_research", "ev_edu_msc", "ev_ach_reports"),
            dimensions=dimensions,
            directly_verified=True,
        ),
        ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY: VerifiedDomainEvidence(
            evidence_ids=("ev_exp_msc_research", "ev_proj_ai_career_agent"),
            dimensions=dimensions,
            transferable=True,
        ),
        ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS: VerifiedDomainEvidence(
            evidence_ids=("ev_proj_ai_career_agent", "ev_exp_alx"),
            dimensions=dimensions,
            transferable=True,
        ),
        ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL: (
            VerifiedDomainEvidence(
                evidence_ids=("ev_proj_ai_career_agent", "ev_exp_akim"),
                dimensions=dimensions,
                transferable=True,
            )
        ),
    }


def diagnose_master_first_classification(
    job_snapshot: JobSnapshot,
) -> dict[str, object]:
    """Return read-only vacancy/classification diagnostics before generation."""
    classification_input = _requirements(job_snapshot)
    evidence = _verified_evidence()
    classification = classify_vacancy(classification_input, evidence)
    return {
        "vacancy": {
            "source": job_snapshot.source,
            "url": job_snapshot.job_url,
            "company": job_snapshot.company,
            "title": job_snapshot.job_title,
            "location": job_snapshot.location,
            "description": job_snapshot.original_description,
        },
        "substantive_responsibilities": classification_input.responsibilities,
        "technical_requirements": classification_input.technical_requirements,
        "workflows": classification_input.workflows,
        "domain_context": classification_input.domain_context,
        "deliverables": classification_input.deliverables,
        "mandatory_qualifications": classification_input.mandatory_qualifications,
        "missing_mandatory_qualifications": (
            classification_input.missing_mandatory_qualifications
        ),
        "evidence_overlap": {
            domain.value: item.model_dump(mode="json")
            for domain, item in evidence.items()
        },
        "domain_decision_inputs": {
            domain.value: {
                "meaningful": item.dimensions.meaningful,
                "evidence_ids": item.evidence_ids,
                "directly_verified": item.directly_verified,
                "transferable": item.transferable,
            }
            for domain, item in evidence.items()
        },
        "competing_domains": classification.competing_domains,
        "classification_result": classification.model_dump(mode="json"),
        "fallback_reason": (
            classification.hard_stop_reason
            if classification.classification_status.value
            in {"FALLBACK_TRANSFERABLE", "NO_SAFE_DOMAIN_MATCH"}
            else None
        ),
    }


_MARKDOWN_HEADING_RE = re.compile(r"^#{1,6}\s+(.*?)\s*$")
_GENERATION_DOMAIN_SIGNALS: dict[ApprovedMasterDomain, tuple[str, ...]] = {
    ApprovedMasterDomain.SOFTWARE_ENGINEERING: (
        r"\b(?:software|backend|frontend|full[ -]?stack|api|application)\b",
        r"\b(?:code|debug|refactor|platform|cloud|infrastructure)\b",
        r"\b(?:django|fastapi|react|node(?:\.js)?|typescript|javascript)\b",
    ),
    ApprovedMasterDomain.BIOMEDICAL_SCIENTIFIC_RESEARCH: (
        r"\b(?:research|laboratory|experiment|scientific|biomedical)\b",
        r"\b(?:biomaterial|scaffold|spectroscopy|microscopy|protocol)\b",
    ),
    ApprovedMasterDomain.HEALTHCARE_TECHNOLOGY: (
        r"\b(?:healthcare|clinical|patient|medical|interoperability)\b",
        r"\b(?:health data|health information|medical data)\b",
    ),
    ApprovedMasterDomain.TECHNICAL_SUPPORT_CUSTOMER_SUCCESS: (
        r"\b(?:technical support|troubleshoot|ticket|incident|escalat)\w*\b",
        r"\b(?:support request|issue diagnosis|customer support)\b",
    ),
    ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL: (
        r"\b(?:operations?|workflow|process|administrative|logistics)\b",
        r"\b(?:record|procedure|coordination|reporting|quality control)\b",
    ),
}
_GENERATION_DOMAIN_TIEBREAK = tuple(ApprovedMasterDomain)
_VACANCY_FOOTER_HEADINGS = {
    "quick links",
    "site information",
    "contact",
    "how is your experience with this page?",
}
_VACANCY_RELATED_HEADING_PATTERNS = (
    re.compile(
        r"\b(?:similar|related|recommended|suggested|matching)\w*\b"
        r".*\b(?:jobs?|roles?|positions?|opportunities|vacancies|job[- ]uri)\b"
    ),
    re.compile(
        r"\b(?:jobs?|roles?|positions?|opportunities|vacancies|job[- ]uri)\b"
        r".*\b(?:similar|related|recommended|suggested|matching)\w*\b"
    ),
)
_VACANCY_LOCATION_HEADINGS = {"location", "locations", "job location"}


def extract_vacancy_context(
    structured_markdown: str,
    job_title: str,
) -> str:
    """Keep the structurally bounded vacancy portion of webpage Markdown."""
    if not structured_markdown or not job_title.strip():
        return structured_markdown

    lines = structured_markdown.splitlines()
    role_heading = job_title.strip()
    start = next(
        (
            index
            for index, line in enumerate(lines)
            if (match := _MARKDOWN_HEADING_RE.match(line))
            and match.group(1).strip() == role_heading
        ),
        None,
    )
    if start is None:
        return structured_markdown

    first_heading_after_start = next(
        (
            index
            for index in range(start + 1, len(lines))
            if _MARKDOWN_HEADING_RE.match(lines[index])
        ),
        None,
    )
    if first_heading_after_start is not None:
        first_heading = _MARKDOWN_HEADING_RE.match(lines[first_heading_after_start])
        metadata_lines = lines[start + 1 : first_heading_after_start]
        nonempty_metadata = [line.strip() for line in metadata_lines if line.strip()]
        first_heading_text = (
            first_heading.group(1).strip().casefold() if first_heading else ""
        )
        is_location_heading = first_heading_text in _VACANCY_LOCATION_HEADINGS or any(
            first_heading_text.startswith(f"{label} ")
            for label in _VACANCY_LOCATION_HEADINGS
        )
        if (
            first_heading
            and is_location_heading
            and len(nonempty_metadata) >= 2
            and all(
                len(line) <= 80 and not line.endswith((".", "!", "?"))
                for line in nonempty_metadata
            )
        ):
            lines = lines[: start + 1] + [""] + lines[first_heading_after_start:]

    end = len(lines)
    for index in range(start + 1, len(lines)):
        match = _MARKDOWN_HEADING_RE.match(lines[index])
        if not match:
            continue
        heading = match.group(1).strip().casefold()
        if heading in _VACANCY_FOOTER_HEADINGS or any(
            pattern.search(heading) for pattern in _VACANCY_RELATED_HEADING_PATTERNS
        ):
            end = index
            break
    return "\n".join(lines[start:end]).strip()


def _vacancy_generation_text(vacancy: VacancyClassificationInput) -> str:
    return " ".join(
        (
            vacancy.title,
            *vacancy.responsibilities,
            *vacancy.technical_requirements,
            *vacancy.workflows,
            *vacancy.domain_context,
            *vacancy.deliverables,
        )
    ).strip()


def _has_substantive_description(job_snapshot: JobSnapshot) -> bool:
    return len(job_snapshot.original_description.split()) >= 12


def resolve_generation_domain(
    classification: ClassificationResult,
    vacancy: VacancyClassificationInput,
    *,
    has_substantive_description: bool = False,
) -> ClassificationResult:
    """Select a master domain from vacancy facts when diagnosis is uncertain."""
    if classification.selected_domain is not None:
        return classification

    vacancy_text = _vacancy_generation_text(vacancy)
    function_text = " ".join(
        (
            *vacancy.responsibilities,
            *vacancy.technical_requirements,
            *vacancy.workflows,
            *vacancy.domain_context,
            *vacancy.deliverables,
        )
    ).strip()
    if not vacancy_text or (not function_text and not has_substantive_description):
        raise MasterFirstGenerationError(
            "Generation requires usable vacancy information for master selection"
        )

    scores = {
        domain: (
            2
            * sum(
                bool(re.search(pattern, vacancy.title, re.IGNORECASE))
                for pattern in signals
            )
            + sum(
                bool(re.search(pattern, function_text, re.IGNORECASE))
                for pattern in signals
            )
        )
        for domain, signals in _GENERATION_DOMAIN_SIGNALS.items()
    }
    domain = max(
        _GENERATION_DOMAIN_TIEBREAK,
        key=lambda item: (scores[item], -_GENERATION_DOMAIN_TIEBREAK.index(item)),
    )
    if not any(scores.values()):
        domain = ApprovedMasterDomain.OPERATIONS_LOGISTICS_ADMINISTRATIVE_TECHNICAL

    return classification.model_copy(
        update={
            "selected_domain": domain,
            "classification_status": ClassificationStatus.DOMAIN_SELECTED,
            "fallback_required": False,
            "hard_stop_reason": None,
            "classification_explanation": (
                f"Generation selected {domain.value} from vacancy information "
                f"after diagnostic status {classification.classification_status.value}."
            ),
        }
    )


def _replacements(
    snapshot: MasterSnapshot,
    job: JobSnapshot,
    classification: ClassificationResult,
) -> dict[str, str]:
    """Populate only the artifact-authorized placeholders.

    The application generator is intentionally reduced in scope: it may fill
    only the current artifact's generation allowlist. All other placeholders are
    preserved exactly as they exist in the approved master; they are not
    generated, rewritten, or interpreted by this phase.
    """
    allowlist_by_type = {
        MasterDocumentType.RESUME: {"ROLE TITLE"},
        MasterDocumentType.COVER_LETTER: {"ROLE TITLE", "DATE", "COMPANY NAME"},
    }
    allowed = allowlist_by_type.get(snapshot.document_type, set())
    replacements: dict[str, str] = {}
    if "ROLE TITLE" in allowed:
        replacements["ROLE TITLE"] = build_role_title(job.job_title)
    if "DATE" in allowed:
        replacements["DATE"] = build_date()
    if "COMPANY NAME" in allowed:
        replacements["COMPANY NAME"] = build_company_name(job.company)
    if set(replacements) - allowed:
        raise MasterFirstGenerationError(
            "Generation replacement map contains placeholders outside the "
            "artifact allowlist"
        )
    return replacements


def _vacancy_reference_phrases(job: JobSnapshot) -> tuple[str, ...]:
    """Raw vacancy text used only for conservative vacancy-copy detection."""
    requirements = job.requirements
    return tuple(
        item.name
        for item in (
            *requirements.responsibilities,
            *requirements.workflows,
            *requirements.domain_context,
            *requirements.deliverables,
            *requirements.required_skills,
            *requirements.preferred_skills,
            *requirements.technologies,
        )
    )


def _write_company_role_context(
    job_snapshot: JobSnapshot,
    application_dir: Path,
) -> Path:
    """Persist the available vacancy context next to the generated docs."""
    context_path = application_dir / "company_role_context.md"
    company = job_snapshot.company.strip()
    role = job_snapshot.job_title.strip()
    source = job_snapshot.source or "unknown"
    location = (
        job_snapshot.location.strip() if job_snapshot.location else "Not specified"
    )

    summary_lines = [
        "# Company and Role Context",
        "",
        f"- Company: {company}",
        f"- Role: {role}",
        f"- Source: {source}",
        f"- Location: {location}",
        f"- Vacancy URL: {job_snapshot.job_url}",
        f"- Application Date: {datetime.now(timezone.utc).date().isoformat()}",
        "- Verified company description: Unavailable at this stage.",
        "",
        "## Vacancy context",
    ]

    structured_vacancy = (
        getattr(job_snapshot, "_structured_vacancy_markdown", None)
        or job_snapshot.original_description.strip()
    )
    if structured_vacancy:
        structured_vacancy = extract_vacancy_context(
            structured_vacancy,
            role,
        )
        summary_lines.extend(["", structured_vacancy])
    else:
        summary_lines.extend(
            ["", "No vacancy description was available in the current snapshot."]
        )

    context_path.write_text(
        "\n".join(summary_lines) + "\n",
        encoding="utf-8",
    )
    return context_path


def _mutation_plan(
    *,
    domain: ApprovedMasterDomain,
    document_type: MasterDocumentType,
    snapshot: MasterSnapshot,
    replacements: dict[str, str],
    classification: ClassificationResult,
    job_snapshot: JobSnapshot,
) -> MutationPlan:
    return MutationPlan(
        domain=domain,
        document_type=document_type,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements=replacements,
        classification_result=classification,
        policy=MutationPolicy(
            evidence_references=classification.strongest_matching_evidence,
            company_information_available=bool(job_snapshot.company.strip()),
            vacancy_source_available=bool(job_snapshot.job_title.strip()),
            vacancy_reference_phrases=_vacancy_reference_phrases(job_snapshot),
        ),
    )


def generate_master_first_documents(
    job_snapshot: JobSnapshot,
    *,
    output_root: str | Path = "generated",
) -> dict[str, object]:
    """Classify and mutate approved masters; no fresh document synthesis occurs.

    Page count is a post-generation quality signal, not a generation gate:
    each document is mutated and validated once with the real, unaltered
    placeholder values. A page-count deviation surfaces as a
    `PAGE_COUNT_WARNING` on the returned validation result and never blocks
    generation; genuine hard failures (locked-content changes,
    unresolved/unknown placeholders, DOCX/PDF content mismatch, structural or
    identity mismatches) still raise, exactly as before.
    """
    diagnostic_classification = classify_vacancy(
        _requirements(job_snapshot),
        _verified_evidence(),
    )
    classification = resolve_generation_domain(
        diagnostic_classification,
        _requirements(job_snapshot),
        has_substantive_description=_has_substantive_description(job_snapshot),
    )
    domain = classification.selected_domain
    if domain is None:
        raise MasterFirstGenerationError("Classification selected no approved domain")

    safe_root = ensure_generated_output_root(output_root)
    application_id = f"classified-{job_snapshot.id}"
    application_dir = safe_root / "generated" / "applications" / application_id
    application_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, object] = {
        "classification": diagnostic_classification,
        "generation_classification": classification,
    }
    snapshots: dict[MasterDocumentType, MasterSnapshot] = {}
    document_plan = (
        (MasterDocumentType.RESUME, "resume.docx", "resume", "resume_pdf"),
        (
            MasterDocumentType.COVER_LETTER,
            "cover_letter.docx",
            "cover_letter",
            "cover_letter_pdf",
        ),
    )

    # Both DOCX files must exist before either is rendered, because
    # PdfFinalizer converts both DOCX files together in one pass.
    for document_type, filename, result_key, _pdf_key in document_plan:
        snapshot = load_approved_master(domain, document_type)
        snapshots[document_type] = snapshot
        replacements = _replacements(snapshot, job_snapshot, classification)
        plan = _mutation_plan(
            domain=domain,
            document_type=document_type,
            snapshot=snapshot,
            replacements=replacements,
            classification=classification,
            job_snapshot=job_snapshot,
        )
        results[result_key] = mutate_master(snapshot, plan, application_dir / filename)

    pdf_paths = PdfFinalizer(output_root=safe_root).finalize_application(application_id)
    for document_type, _filename, result_key, pdf_key in document_plan:
        mutation = results[result_key]
        pdf_path = pdf_paths[pdf_key]
        validation = require_valid_final_document(
            snapshot=snapshots[document_type],
            mutation=mutation,
            docx_path=mutation.output_path,
            pdf_path=pdf_path,
        )
        results[f"{result_key}_validation"] = validation
        results[f"{result_key}_pdf"] = pdf_path

    results["company_role_context"] = _write_company_role_context(
        job_snapshot,
        application_dir,
    )
    return results


__all__ = [
    "MasterFirstGenerationError",
    "PageBudgetExceededError",
    "diagnose_master_first_classification",
    "generate_master_first_documents",
]
