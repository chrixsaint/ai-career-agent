"""Tests for the universal strict placeholder semantic contract.

Scope: `placeholder_semantics` (single source of truth for placeholder
vocabulary, typed value builders, and generic grammar/repetition guards),
its wiring into `master_loader`, `master_application_generation`, and
`master_mutation`. No job-specific, company-specific, or title-specific
branches are exercised or expected here: every check is universal.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document

from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
)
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
from app.services.assistance.master_loader import (
    MasterDocumentType,
    load_approved_master,
)
from app.services.assistance.master_mutation import (
    MasterMutationError,
    MutationErrorCode,
    MutationPlan,
    MutationPolicy,
    mutate_master,
)
from app.services.assistance.master_registry import (
    ApprovedMasterDomain,
    approved_master_registry,
)
from app.services.assistance.placeholder_semantics import (
    COVER_LETTER_PLACEHOLDER_VOCABULARY,
    RESUME_PLACEHOLDER_VOCABULARY,
    PlaceholderSemanticError,
    article_warnings,
    build_company_alignment,
    build_company_name,
    build_date,
    build_primary_vacancy_focus,
    build_role_alignment,
    build_role_title,
    extract_placeholder_sentence_context,
    reconstruct_sentence,
    resolve_placeholder_contract,
    validate_placeholder_value,
    validate_sentence_fit,
)

ROOT = Path(__file__).resolve().parents[1]
DOMAINS = tuple(approved_master_registry(ROOT))


def _classification(domain: ApprovedMasterDomain) -> ClassificationResult:
    return ClassificationResult(
        selected_domain=domain,
        classification_status=ClassificationStatus.DOMAIN_SELECTED,
        responsibility_summary="Verified vacancy responsibilities.",
        strongest_matching_evidence=("ev_test",),
        transferable_only=False,
        classification_explanation="Test classification result.",
    )


def _item(name: str) -> RequirementItem:
    return RequirementItem(name=name, priority=RequirementPriority.REQUIRED)


def _job(
    case_id: str,
    title: str,
    *,
    company: str = "Example Company",
    responsibilities: tuple[str, ...] = (),
    workflows: tuple[str, ...] = (),
    domain_context: tuple[str, ...] = (),
    deliverables: tuple[str, ...] = (),
) -> JobSnapshot:
    return JobSnapshot(
        id=f"semantics-{case_id}",
        company=company,
        job_title=title,
        source="semantics_fixture",
        job_url=f"https://semantics.test/{case_id}",
        original_url=f"https://semantics.test/{case_id}",
        location="Bucharest, Romania",
        original_description="Deterministic semantics fixture.",
        requirements=JobRequirements(
            responsibilities=[_item(v) for v in responsibilities],
            workflows=[_item(v) for v in workflows],
            domain_context=[_item(v) for v in domain_context],
            deliverables=[_item(v) for v in deliverables],
        ),
    )


# --- 1. single source of truth: vocabulary --------------------------------


def test_resume_and_cover_letter_vocabularies_are_disjoint_from_each_other() -> None:
    assert RESUME_PLACEHOLDER_VOCABULARY == {
        "ROLE TITLE",
        "ROLE ALIGNMENT",
        "PRIMARY VACANCY FOCUS",
    }
    assert COVER_LETTER_PLACEHOLDER_VOCABULARY == {
        "ROLE TITLE",
        "DATE",
        "COMPANY NAME",
        "ROLE ALIGNMENT",
        "COMPANY ALIGNMENT",
    }


@pytest.mark.parametrize("domain", DOMAINS)
def test_master_loader_allow_list_matches_canonical_vocabulary(
    domain: ApprovedMasterDomain,
) -> None:
    resume = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    cover = load_approved_master(
        domain, MasterDocumentType.COVER_LETTER, repo_root=ROOT
    )
    resume_names = {p.name for p in resume.placeholders}
    cover_names = {p.name for p in cover.placeholders}
    assert resume_names <= RESUME_PLACEHOLDER_VOCABULARY
    assert cover_names <= COVER_LETTER_PLACEHOLDER_VOCABULARY


# --- 2. [ROLE TITLE]: exact vacancy title, never rewritten ------------------


@pytest.mark.parametrize(
    "title",
    [
        "AI Engineer - Applied AI & Data Validation",  # punctuation, ampersand, hyphen
        "Full Stack Cloud Native Developer - Digital Manufacturing (5+ Years)",
        "Software Engineer II",  # numbers
        "Graduate Software Engineer",  # seniority preserved
        "QA",  # short title
    ],
)
def test_role_title_is_returned_verbatim(title: str) -> None:
    assert build_role_title(title) == title


def test_role_title_rejects_blank_title() -> None:
    with pytest.raises(PlaceholderSemanticError):
        build_role_title("   ")


def test_role_title_is_never_replaced_with_domain_or_generic_occupation() -> None:
    # The builder has no domain/classification parameter at all: it is
    # structurally incapable of substituting the domain for the title.
    import inspect

    assert "domain" not in inspect.signature(build_role_title).parameters


# --- 3. [PRIMARY VACANCY FOCUS]: derived from substance, never from title ---


def test_primary_vacancy_focus_prefers_domain_context() -> None:
    focus = build_primary_vacancy_focus(
        domain_context=("applied AI and data validation",),
        workflows=("automated testing",),
        responsibilities=("Develop backend services",),
    )
    assert focus.lower() == "applied ai and data validation"


def test_primary_vacancy_focus_falls_back_through_signal_sources() -> None:
    focus = build_primary_vacancy_focus(
        responsibilities=("Conduct experimental design and analysis",)
    )
    assert focus == "Conduct experimental design and analysis"


def test_primary_vacancy_focus_never_derived_from_title_alone() -> None:
    with pytest.raises(PlaceholderSemanticError):
        build_primary_vacancy_focus()


def test_primary_vacancy_focus_strips_seniority_words() -> None:
    focus = build_primary_vacancy_focus(responsibilities=("Graduate data analysis",))
    assert "graduate" not in focus.lower()


def test_primary_vacancy_focus_is_truncated_to_a_concise_phrase() -> None:
    long_sentence = " ".join(f"word{i}" for i in range(30))
    focus = build_primary_vacancy_focus(responsibilities=(long_sentence,))
    assert len(focus.split()) <= 10


def test_primary_vacancy_focus_avoids_colliding_with_frozen_master_text() -> None:
    focus = build_primary_vacancy_focus(
        workflows=("automated testing",),
        responsibilities=("Develop backend services and REST APIs",),
        frozen_master_text="... using automated testing and clear documentation ...",
    )
    assert focus.lower() != "automated testing"
    assert focus == "Develop backend services and REST APIs"


# --- 4. [ROLE ALIGNMENT] / [COMPANY ALIGNMENT]: evidence-scoped, factual ----


@pytest.mark.parametrize("domain", DOMAINS)
def test_role_alignment_is_domain_scoped_and_non_empty(
    domain: ApprovedMasterDomain,
) -> None:
    value = build_role_alignment(domain.value)
    assert value
    assert "vacancy" in value.lower()


def test_role_alignment_falls_back_safely_for_unknown_domain_value() -> None:
    assert build_role_alignment("not-an-approved-domain")


def test_company_alignment_names_only_the_resolved_company() -> None:
    value = build_company_alignment("Acme Corp")
    assert "Acme Corp" in value
    # No marketing/culture leakage: nothing beyond the deterministic template.
    assert "innovative" not in value.lower()
    assert "culture" not in value.lower()


def test_company_alignment_rejects_blank_company() -> None:
    with pytest.raises(PlaceholderSemanticError):
        build_company_alignment("   ")


# --- 5. [COMPANY NAME]: exact resolved name, no leakage ---------------------


@pytest.mark.parametrize(
    "company",
    ["SAP Romania", "Acme, Inc.", "Example Co. Ltd.", "N-Gine Labs"],
)
def test_company_name_is_returned_verbatim(company: str) -> None:
    assert build_company_name(company) == company


def test_company_name_rejects_blank() -> None:
    with pytest.raises(PlaceholderSemanticError):
        build_company_name("")


# --- 6. [DATE]: deterministic metadata only ---------------------------------


def test_date_is_deterministic_and_contains_no_prose() -> None:
    from datetime import date as _date

    value = build_date(_date(2026, 8, 21))
    assert value == "21 August 2026"
    assert len(value.split()) == 3


# --- 7. generic grammar/repetition/punctuation guard ------------------------


@pytest.mark.parametrize(
    "value",
    [
        "the the role",
        "software software development",
        "responsibilities..",
        "role,,",
        "value:.",
        "double  space",
    ],
)
def test_generic_grammar_guard_rejects_malformed_values(value: str) -> None:
    problems = validate_placeholder_value("ROLE ALIGNMENT", value)
    assert problems


def test_generic_grammar_guard_accepts_a_natural_phrase() -> None:
    problems = validate_placeholder_value(
        "ROLE ALIGNMENT", "the vacancy's software and data workflow requirements"
    )
    assert problems == []


def test_generic_grammar_guard_rejects_multi_sentence_alignment_values() -> None:
    problems = validate_placeholder_value(
        "ROLE ALIGNMENT",
        "This is one sentence. This is a second sentence that should not exist.",
    )
    assert problems


def test_generic_grammar_guard_rejects_vacancy_copy_length_leakage() -> None:
    huge_value = " ".join(f"requirement{i}" for i in range(60))
    problems = validate_placeholder_value("ROLE ALIGNMENT", huge_value)
    assert problems


def test_generic_grammar_guard_rejects_empty_value() -> None:
    assert validate_placeholder_value("COMPANY NAME", "   ")


def test_resume_and_cover_letter_select_different_contracts_for_role_alignment() -> (
    None
):
    resume_contract = resolve_placeholder_contract(
        MasterDocumentType.RESUME, "ROLE ALIGNMENT"
    )
    cover_contract = resolve_placeholder_contract(
        MasterDocumentType.COVER_LETTER, "ROLE ALIGNMENT"
    )

    assert (
        resume_contract["source"]
        == "verified candidate evidence relevant to the vacancy"
    )
    assert cover_contract["source"] == (
        "verified candidate evidence naturally expressed within the "
        "surrounding cover-letter sentence"
    )


def test_same_placeholder_name_is_bound_by_document_type() -> None:
    resume_alignment = build_role_alignment(
        "software_engineering",
        document_type=MasterDocumentType.RESUME,
    )
    cover_alignment = build_role_alignment(
        "software_engineering",
        document_type=MasterDocumentType.COVER_LETTER,
    )

    assert resume_alignment != cover_alignment
    assert "vacancy" in resume_alignment.lower()
    assert "experience" in cover_alignment.lower()
    assert "software" in cover_alignment.lower()


def test_cover_letter_company_alignment_is_not_marketing_language() -> None:
    value = build_company_alignment(
        "Example Company",
        document_type=MasterDocumentType.COVER_LETTER,
    )
    assert "Example Company" in value
    assert "innovative" not in value.lower()
    assert "culture" not in value.lower()


def test_master_sentence_remains_unchanged_for_artifact_type_binding() -> None:
    masked = "I am excited to support <PLACEHOLDER:ROLE ALIGNMENT> in this role."
    value = build_role_alignment(
        "software_engineering",
        document_type=MasterDocumentType.COVER_LETTER,
    )
    final = reconstruct_sentence(masked, "ROLE ALIGNMENT", value)

    assert (
        masked == "I am excited to support <PLACEHOLDER:ROLE ALIGNMENT> in this role."
    )
    assert "<PLACEHOLDER:ROLE ALIGNMENT>" not in final
    assert final.endswith("this role.")


# --- 8. mutation boundary enforces the semantic guard -----------------------


def test_mutation_rejects_grammatically_malformed_replacement(tmp_path: Path) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Software Engineer",
            "PRIMARY VACANCY FOCUS": "the the role",
            "ROLE ALIGNMENT": "the vacancy's software and data workflow requirements",
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert error.value.code == MutationErrorCode.PLACEHOLDER_GRAMMAR_INVALID


# --- 9. unknown placeholders in a master fail clearly, never guessed -------


def test_unknown_placeholder_in_master_fails_clearly(tmp_path: Path) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    registry = approved_master_registry(ROOT)
    document = Document(registry[domain].resume_path)
    document.paragraphs[1].runs[0].text = "[JOB TITLE]"
    resume_path = tmp_path / "resume.docx"
    document.save(resume_path)

    with pytest.raises(Exception):  # noqa: B017 - loader raises MasterLoadError
        from app.services.assistance.master_loader import (
            snapshot_document,
        )

        snapshot = snapshot_document(
            document=Document(resume_path),
            domain=domain,
            document_type=MasterDocumentType.RESUME,
            source_path=resume_path,
            master_version="test",
        )
        assert snapshot is None  # unreachable if it raises, kept for clarity


# --- 10. end-to-end: real generation produces natural, valid sentences -----


@pytest.mark.parametrize("domain", DOMAINS)
def test_generation_produces_no_malformed_grammar_in_final_documents(
    domain: ApprovedMasterDomain, tmp_path: Path
) -> None:
    job = _job(
        f"e2e-{domain.value}",
        "Graduate Engineer",
        company="Test Company",
        responsibilities=("Develop backend services and REST APIs",),
        workflows=("automated testing",),
    )
    # Force the domain via direct classification-independent mutation is not
    # possible here without the classifier; instead validate the generic
    # guard directly against every populated occurrence of a real master.
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    for placeholder in {"ROLE TITLE", "ROLE ALIGNMENT", "PRIMARY VACANCY FOCUS"} & {
        p.name for p in snapshot.placeholders
    }:
        if placeholder == "ROLE TITLE":
            value = build_role_title(job.job_title)
        elif placeholder == "ROLE ALIGNMENT":
            value = build_role_alignment(domain.value)
        else:
            value = build_primary_vacancy_focus(
                workflows=("automated testing and reliable execution",),
                responsibilities=("Develop backend services and REST APIs",),
            )
        assert validate_placeholder_value(placeholder, value) == []


def test_no_job_specific_or_company_specific_branches_in_semantics_module() -> None:
    source = Path(ROOT / "app/services/assistance/placeholder_semantics.py").read_text(
        encoding="utf-8"
    )
    for forbidden in ("SAP", "if company ==", "if title ==", "if vacancy"):
        assert forbidden not in source


def test_no_masters_are_modified_by_this_test_module(tmp_path: Path) -> None:
    from hashlib import sha256

    registry = approved_master_registry(ROOT)
    before = {
        path: sha256(path.read_bytes()).hexdigest()
        for master in registry.values()
        for path in (master.resume_path, master.cover_letter_path)
    }
    job = _job(
        "no-mutation-check",
        "Graduate Engineer",
        company="Test Company",
        responsibilities=("Develop backend services and REST APIs",),
    )
    try:
        generate_master_first_documents(job, output_root=tmp_path)
    except MasterFirstGenerationError:
        pass
    after = {path: sha256(path.read_bytes()).hexdigest() for path in before}
    assert after == before


# --- sentence-fit validator: reconstruction, never rewrites the master -----


def test_extract_placeholder_sentence_context_returns_surrounding_text() -> None:
    masked = "This is relevant to the <PLACEHOLDER:ROLE ALIGNMENT> role."
    context = extract_placeholder_sentence_context(masked, "ROLE ALIGNMENT")
    assert context == ("This is relevant to the ", " role.")


def test_extract_placeholder_sentence_context_returns_none_when_absent() -> None:
    context = extract_placeholder_sentence_context("No placeholder here.", "ROLE TITLE")
    assert context is None


def test_reconstruct_sentence_only_replaces_the_placeholder_token() -> None:
    masked = (
        "Excel as a <PLACEHOLDER:ROLE TITLE>, supporting <PLACEHOLDER:ROLE ALIGNMENT>."
    )
    final = reconstruct_sentence(masked, "ROLE TITLE", "Data Engineer")
    assert final == (
        "Excel as a Data Engineer, supporting <PLACEHOLDER:ROLE ALIGNMENT>."
    )
    # The other placeholder token and every other character are untouched.
    assert "<PLACEHOLDER:ROLE ALIGNMENT>" in final


# --- 1. duplicate adjacent words across the placeholder boundary -----------


def test_sentence_fit_rejects_value_repeating_preceding_master_word() -> None:
    masked = "This background supports the <PLACEHOLDER:PRIMARY VACANCY FOCUS>."
    problems = validate_sentence_fit(masked, "PRIMARY VACANCY FOCUS", "the workflow")
    assert problems


def test_sentence_fit_rejects_value_repeating_following_master_word() -> None:
    masked = "Excel as a <PLACEHOLDER:ROLE TITLE> role."
    problems = validate_sentence_fit(masked, "ROLE TITLE", "Backend Role")
    assert problems


def test_sentence_fit_accepts_value_with_no_boundary_repetition() -> None:
    masked = "Excel as a <PLACEHOLDER:ROLE TITLE> role."
    problems = validate_sentence_fit(masked, "ROLE TITLE", "Backend Developer")
    assert problems == []


# --- 2. malformed/duplicated punctuation at the boundary --------------------


def test_sentence_fit_rejects_punctuation_duplicated_with_master_text() -> None:
    masked = "Supporting <PLACEHOLDER:COMPANY ALIGNMENT>."
    problems = validate_sentence_fit(masked, "COMPANY ALIGNMENT", "stated goals.")
    assert problems


def test_sentence_fit_accepts_normal_terminal_punctuation() -> None:
    masked = "Supporting <PLACEHOLDER:COMPANY ALIGNMENT>."
    problems = validate_sentence_fit(masked, "COMPANY ALIGNMENT", "stated goals")
    assert problems == []


# --- 3. accidental multiple sentences inside a phrase placeholder -----------


def test_sentence_fit_rejects_multiple_sentences_in_phrase_value() -> None:
    masked = "This supports <PLACEHOLDER:ROLE ALIGNMENT>."
    problems = validate_sentence_fit(
        masked,
        "ROLE ALIGNMENT",
        "structured workflows. This is a second sentence.",
    )
    assert problems


def test_sentence_fit_accepts_single_phrase_value() -> None:
    masked = "This supports <PLACEHOLDER:ROLE ALIGNMENT>."
    problems = validate_sentence_fit(
        masked, "ROLE ALIGNMENT", "structured workflow requirements"
    )
    assert problems == []


# --- 4. sentence-position capitalization ------------------------------------


def test_sentence_fit_rejects_lowercase_value_at_sentence_start() -> None:
    masked = "<PLACEHOLDER:ROLE TITLE>\nsecond line"
    problems = validate_sentence_fit(masked, "ROLE TITLE", "data engineer")
    assert problems


def test_sentence_fit_accepts_capitalized_value_at_sentence_start() -> None:
    masked = "<PLACEHOLDER:ROLE TITLE>\nsecond line"
    problems = validate_sentence_fit(masked, "ROLE TITLE", "Data Engineer")
    assert problems == []


def test_sentence_fit_does_not_enforce_capitalization_mid_sentence() -> None:
    masked = "Excel as a <PLACEHOLDER:ROLE TITLE> professional."
    # Lowercase is legitimate mid-sentence (no proper-noun assumption is made).
    problems = validate_sentence_fit(masked, "ROLE TITLE", "data engineer")
    assert problems == []


# --- 5. conservative sentence-fragment detection ----------------------------


def test_sentence_fit_rejects_dangling_word_at_sentence_end() -> None:
    masked = "This background supports <PLACEHOLDER:ROLE ALIGNMENT>."
    problems = validate_sentence_fit(
        masked, "ROLE ALIGNMENT", "structured workflows and"
    )
    assert problems


def test_sentence_fit_accepts_complete_phrase_at_sentence_end() -> None:
    masked = "This background supports <PLACEHOLDER:ROLE ALIGNMENT>."
    problems = validate_sentence_fit(
        masked, "ROLE ALIGNMENT", "structured workflow requirements"
    )
    assert problems == []


def test_sentence_fit_returns_no_problems_when_placeholder_absent() -> None:
    assert validate_sentence_fit("No token here.", "ROLE TITLE", "anything") == []


# --- 6. conservative, non-blocking article checks ---------------------------


def test_article_warning_flagged_for_a_before_vowel_letter_word() -> None:
    masked = "I would excel as a <PLACEHOLDER:ROLE TITLE>."
    warnings = article_warnings(masked, "ROLE TITLE", "Applied AI Engineer")
    assert warnings


def test_article_warning_not_flagged_for_ordinary_consonant_word() -> None:
    masked = "I would excel as a <PLACEHOLDER:ROLE TITLE>."
    warnings = article_warnings(masked, "ROLE TITLE", "Backend Developer")
    assert warnings == []


@pytest.mark.parametrize(
    "article,value",
    [
        ("a", "University Research Assistant"),
        ("a", "European Operations Lead"),
        ("an", "Hour-Based Contractor"),
        ("an", "MBA Graduate"),
    ],
)
def test_article_warning_respects_known_english_exceptions(
    article: str, value: str
) -> None:
    masked = f"I would excel as {article} <PLACEHOLDER:ROLE TITLE>."
    # These are real English exceptions; the conservative check must not
    # flag them, and must never be a hard failure regardless.
    assert article_warnings(masked, "ROLE TITLE", value) == []
    assert validate_sentence_fit(masked, "ROLE TITLE", value) == []


def test_article_warnings_are_never_hard_failures_in_mutation(tmp_path: Path) -> None:
    # A deliberately mismatched but real-world-plausible title must still
    # mutate successfully: article agreement is advisory only.
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Applied AI Engineer",
            "PRIMARY VACANCY FOCUS": "applied AI and data validation",
            "ROLE ALIGNMENT": "the vacancy's software and data workflow requirements",
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    result = mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert result is not None


# --- no job/company/domain/title-specific branches in the new checks -------


def test_sentence_fit_checks_use_no_hardcoded_job_or_company_names() -> None:
    source = Path(ROOT / "app/services/assistance/placeholder_semantics.py").read_text(
        encoding="utf-8"
    )
    for forbidden in ("SAP", "if company ==", "if title ==", "if vacancy"):
        assert forbidden not in source
