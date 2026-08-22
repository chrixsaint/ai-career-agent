"""Tests for semantic SOURCE validation and final-sentence coherence.

Extends the existing deterministic placeholder semantic contract
(`placeholder_semantics.py`) with checks that a placeholder value's
INFORMATION SOURCE matches its fixed semantic contract, and that the
reconstructed final sentence remains coherent. Every fixture here is
synthetic and generic: no test depends on one specific real vacancy,
company, or domain.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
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
)
from app.services.assistance.placeholder_semantics import (
    PlaceholderSemanticError,
    build_primary_vacancy_focus,
    detect_duplicated_concepts,
    detect_marketing_language,
    detect_overclaiming,
    detect_vacancy_copy,
    extract_placeholder_sentence_context,
    reconstruct_sentence,
    validate_sentence_fit,
)

ROOT = Path(__file__).resolve().parents[1]


def _classification(
    domain: ApprovedMasterDomain, *, transferable_only: bool = False
) -> ClassificationResult:
    return ClassificationResult(
        selected_domain=domain,
        classification_status=ClassificationStatus.DOMAIN_SELECTED,
        responsibility_summary="Verified vacancy responsibilities.",
        strongest_matching_evidence=("ev_test",),
        transferable_only=transferable_only,
        classification_explanation="Test classification result.",
    )


# --- 1. candidate domain must not determine PRIMARY VACANCY FOCUS -----------


def test_primary_vacancy_focus_ignores_candidate_domain_signal() -> None:
    # build_primary_vacancy_focus has no domain/candidate parameter at all:
    # it is structurally incapable of deriving the focus from the candidate.
    import inspect

    params = inspect.signature(build_primary_vacancy_focus).parameters
    assert "domain" not in params
    assert "candidate" not in params


def test_primary_vacancy_focus_rejects_single_ambiguous_word() -> None:
    # A lone word (e.g. leaked from an unrelated context) is too ambiguous
    # to describe a vacancy's substantive function.
    with pytest.raises(PlaceholderSemanticError):
        build_primary_vacancy_focus(domain_context=("healthcare",))


# --- 2. vacancy evidence determines PRIMARY VACANCY FOCUS -------------------


def test_primary_vacancy_focus_uses_multi_word_vacancy_signal() -> None:
    focus = build_primary_vacancy_focus(
        domain_context=("applied AI and data validation",)
    )
    assert focus.lower() == "applied ai and data validation"


def test_primary_vacancy_focus_prefers_richer_signal_over_ambiguous_one() -> None:
    focus = build_primary_vacancy_focus(
        domain_context=("healthcare",),  # single word: skipped
        workflows=("applied AI and data validation workflows",),
    )
    assert "healthcare" not in focus.lower()
    assert "applied ai" in focus.lower()


# --- 3. ROLE ALIGNMENT requires candidate evidence (existing enforcement) --


def test_role_alignment_requires_evidence_references(tmp_path: Path) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Backend Developer",
            "PRIMARY VACANCY FOCUS": "backend service development",
            "ROLE ALIGNMENT": "the vacancy's software requirements",
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=()),
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert error.value.code == MutationErrorCode.UNSUPPORTED_CANDIDATE_CLAIM


# --- 4. vacancy requirements cannot become candidate claims -----------------


def test_vacancy_copy_detected_when_role_alignment_reproduces_vacancy_text() -> None:
    vacancy_text = (
        "Build scalable AI systems and validate data across distributed services"
    )
    role_alignment = (
        "Build scalable AI systems and validate data across distributed services"
    )
    problems = detect_vacancy_copy(role_alignment, (vacancy_text,))
    assert problems


def test_vacancy_copy_not_flagged_for_shared_keywords_only() -> None:
    vacancy_text = "Experience with Python, SQL, and automated testing required."
    role_alignment = "my experience with Python-based software development and testing"
    problems = detect_vacancy_copy(role_alignment, (vacancy_text,))
    assert problems == []


def test_vacancy_copy_wired_into_mutation_boundary(tmp_path: Path) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    vacancy_sentence = "Build scalable AI systems and validate data end to end"
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Backend Developer",
            "PRIMARY VACANCY FOCUS": "backend service development",
            "ROLE ALIGNMENT": vacancy_sentence,
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(
            evidence_references=("ev_test",),
            vacancy_reference_phrases=(vacancy_sentence,),
        ),
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert error.value.code == MutationErrorCode.PLACEHOLDER_SOURCE_INVALID


# --- 5. COMPANY ALIGNMENT cannot contain marketing copy ---------------------


@pytest.mark.parametrize(
    "value",
    [
        "we are passionate about empowering our people",
        "join our dynamic team on an exciting journey",
        "our culture is all about unleashing your potential",
    ],
)
def test_marketing_language_detected_in_company_alignment(value: str) -> None:
    assert detect_marketing_language(value)


def test_factual_company_alignment_has_no_marketing_language() -> None:
    value = "the vacancy's stated responsibilities at Acme"
    assert detect_marketing_language(value) == []


def test_marketing_language_rejected_at_mutation_boundary(tmp_path: Path) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(
        domain, MasterDocumentType.COVER_LETTER, repo_root=ROOT
    )
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.COVER_LETTER,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Backend Developer",
            "DATE": "21 August 2026",
            "COMPANY NAME": "Acme",
            "ROLE ALIGNMENT": "the vacancy's software requirements",
            "COMPANY ALIGNMENT": "our exciting journey to unlock your potential",
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "cover_letter.docx")
    assert error.value.code == MutationErrorCode.PLACEHOLDER_SOURCE_INVALID


# --- 6. placeholder cross-contamination (duplicated concepts) --------------


def test_duplicated_concept_detected_across_two_placeholders() -> None:
    values = {
        "ROLE ALIGNMENT": "structured backend service development practices",
        "PRIMARY VACANCY FOCUS": "structured backend service development",
    }
    assert detect_duplicated_concepts(values)


def test_distinct_placeholder_values_are_not_flagged() -> None:
    values = {
        "ROLE ALIGNMENT": "my experience with Python-based software development",
        "PRIMARY VACANCY FOCUS": "applied AI and data validation",
    }
    assert detect_duplicated_concepts(values) == []


# --- 7. final sentence reconstruction ---------------------------------------


def test_final_sentence_reconstruction_replaces_only_the_placeholder() -> None:
    masked = (
        "This background equips me to excel in the <PLACEHOLDER:ROLE TITLE> "
        "role, specifically supporting <PLACEHOLDER:ROLE ALIGNMENT> within "
        "<PLACEHOLDER:PRIMARY VACANCY FOCUS>."
    )
    final = reconstruct_sentence(masked, "ROLE TITLE", "AI Engineer")
    assert final == (
        "This background equips me to excel in the AI Engineer "
        "role, specifically supporting <PLACEHOLDER:ROLE ALIGNMENT> within "
        "<PLACEHOLDER:PRIMARY VACANCY FOCUS>."
    )


# --- 8. final sentence coherence --------------------------------------------


def test_final_sentence_is_coherent_for_a_realistic_master_template() -> None:
    masked = (
        "This background equips me to excel in the <PLACEHOLDER:ROLE TITLE> "
        "role, specifically supporting <PLACEHOLDER:ROLE ALIGNMENT> within "
        "<PLACEHOLDER:PRIMARY VACANCY FOCUS>."
    )
    role_title = "AI Engineer - Applied AI & Data Validation"
    role_alignment = (
        "my experience with Python-based software development and "
        "structured data workflows"
    )
    focus = "applied AI and data validation"

    for name, value in (
        ("ROLE TITLE", role_title),
        ("ROLE ALIGNMENT", role_alignment),
        ("PRIMARY VACANCY FOCUS", focus),
    ):
        assert validate_sentence_fit(masked, name, value) == []

    final = masked
    for name, value in (
        ("ROLE TITLE", role_title),
        ("ROLE ALIGNMENT", role_alignment),
        ("PRIMARY VACANCY FOCUS", focus),
    ):
        final = reconstruct_sentence(final, name, value)
    assert "<PLACEHOLDER:" not in final
    assert final.count(". ") + final.rstrip().endswith(".") <= 2


def test_final_sentence_coherence_rejects_the_observed_contamination_pattern() -> None:
    # Structurally analogous to the real regression: a stray single-word
    # domain signal must never have become the vacancy focus in the first
    # place (enforced by the min-word-count rule), and if it somehow did,
    # duplicated-concept detection still catches the repeated "healthcare"
    # motif surfacing in more than one placeholder.
    values = {
        "ROLE ALIGNMENT": "the vacancy's healthcare and computational requirements",
        "PRIMARY VACANCY FOCUS": "healthcare and computational requirements",
    }
    assert detect_duplicated_concepts(values)


# --- 9. vacancy-copy detection (conservative) -------------------------------


def test_vacancy_copy_detection_is_conservative_about_shared_terminology() -> None:
    vacancy_text = "Experience with Python and SQL for data validation testing."
    value = "my background in Python, SQL, and systematic testing practices"
    assert detect_vacancy_copy(value, (vacancy_text,)) == []


def test_vacancy_copy_detection_flags_sustained_reproduction() -> None:
    vacancy_text = (
        "Lead the design and delivery of complex cloud native product features"
    )
    value = "Lead the design and delivery of complex cloud native product features"
    assert detect_vacancy_copy(value, (vacancy_text,))


# --- 10. transferable evidence remains transferable -------------------------


def test_overclaiming_not_flagged_when_evidence_is_direct() -> None:
    value = "years of experience leading complex engineering initiatives"
    assert detect_overclaiming(value, transferable_only=False) == []


def test_overclaiming_flagged_when_evidence_is_only_transferable() -> None:
    value = "years of experience leading complex engineering initiatives"
    assert detect_overclaiming(value, transferable_only=True)


def test_transferable_only_alignment_passes_when_conservative() -> None:
    value = "my experience with Python-based software development"
    assert detect_overclaiming(value, transferable_only=True) == []


# --- 11. unsupported direct claims are rejected -----------------------------


def test_overclaiming_rejected_at_mutation_boundary_for_transferable_evidence(
    tmp_path: Path,
) -> None:
    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Backend Developer",
            "PRIMARY VACANCY FOCUS": "backend service development",
            "ROLE ALIGNMENT": "my years of experience leading engineering teams",
        },
        classification_result=_classification(domain, transferable_only=True),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    with pytest.raises(MasterMutationError) as error:
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    assert error.value.code == MutationErrorCode.PLACEHOLDER_SOURCE_INVALID


# --- 12. master surrounding text remains unchanged --------------------------


def test_master_source_hash_unchanged_after_rejected_mutation(tmp_path: Path) -> None:
    from hashlib import sha256

    domain = ApprovedMasterDomain.SOFTWARE_ENGINEERING
    snapshot = load_approved_master(domain, MasterDocumentType.RESUME, repo_root=ROOT)
    before_hash = sha256(snapshot.source_path.read_bytes()).hexdigest()
    plan = MutationPlan(
        domain=domain,
        document_type=MasterDocumentType.RESUME,
        master_version=snapshot.master_version,
        master_source_hash=snapshot.source_hash,
        replacements={
            "ROLE TITLE": "Backend Developer",
            "PRIMARY VACANCY FOCUS": "backend service development",
            "ROLE ALIGNMENT": "our exciting journey to unlock your potential",
        },
        classification_result=_classification(domain),
        policy=MutationPolicy(evidence_references=("ev_test",)),
    )
    with pytest.raises(MasterMutationError):
        mutate_master(snapshot, plan, tmp_path / "resume.docx")
    after_hash = sha256(snapshot.source_path.read_bytes()).hexdigest()
    assert after_hash == before_hash


def test_reconstruct_sentence_never_alters_text_outside_the_token() -> None:
    masked = "Fixed prefix <PLACEHOLDER:ROLE TITLE> fixed suffix."
    final = reconstruct_sentence(masked, "ROLE TITLE", "Anything At All")
    assert final.startswith("Fixed prefix ")
    assert final.endswith(" fixed suffix.")


# --- 13, 14, 15. no company/vacancy/domain-specific branches ---------------


def test_no_company_vacancy_or_domain_specific_branches_in_source_module() -> None:
    source = Path(ROOT / "app/services/assistance/placeholder_semantics.py").read_text(
        encoding="utf-8"
    )
    for forbidden in (
        "SAP",
        "if company ==",
        "if title ==",
        "if vacancy",
        "if domain ==",
    ):
        assert forbidden not in source


def test_marketing_markers_contain_no_company_names() -> None:
    from app.services.assistance.placeholder_semantics import (
        _MARKETING_LANGUAGE_MARKERS,
    )

    known_company_names = {"sap", "google", "microsoft", "amazon", "acme"}
    assert not (
        {marker.lower() for marker in _MARKETING_LANGUAGE_MARKERS} & known_company_names
    )


def test_extract_placeholder_sentence_context_is_reusable_for_any_placeholder() -> None:
    names = ("ROLE TITLE", "ROLE ALIGNMENT", "PRIMARY VACANCY FOCUS", "COMPANY NAME")
    for name in names:
        masked = f"Prefix <PLACEHOLDER:{name}> suffix."
        context = extract_placeholder_sentence_context(masked, name)
        assert context == ("Prefix ", " suffix.")
