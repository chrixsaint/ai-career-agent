"""Single source of truth for the master-first placeholder semantic contract.

Every approved placeholder is a strongly typed semantic interface: a fixed
name, a fixed information source, an expected grammatical role, and explicit
prohibited content. This module is the ONLY place that defines the approved
placeholder vocabulary and builds placeholder values. No other module may
define a competing placeholder dictionary, alias, or fallback mapping.

Governing rule: MASTER SENTENCE + TYPED PLACEHOLDER VALUE = FINAL SENTENCE.
The generated value must adapt to the master's fixed surrounding words; the
master is never rewritten to accommodate a value.
"""

from __future__ import annotations

import re
from datetime import date as _date

RESUME_PLACEHOLDER_VOCABULARY = frozenset(
    {"ROLE TITLE", "ROLE ALIGNMENT", "PRIMARY VACANCY FOCUS"}
)
COVER_LETTER_PLACEHOLDER_VOCABULARY = frozenset(
    {"ROLE TITLE", "DATE", "COMPANY NAME", "ROLE ALIGNMENT", "COMPANY ALIGNMENT"}
)

PLACEHOLDER_VOCABULARY_BY_DOCUMENT_TYPE: dict[str, frozenset[str]] = {
    "resume": RESUME_PLACEHOLDER_VOCABULARY,
    "cover_letter": COVER_LETTER_PLACEHOLDER_VOCABULARY,
}


def _normalize_document_type(document_type: str | object | None) -> str:
    """Normalize the existing master document type to the canonical artifact value."""
    if document_type is None:
        return "resume"
    value = getattr(document_type, "value", document_type)
    if not isinstance(value, str):
        return "resume"
    normalized = value.strip().lower()
    if normalized in {"resume", "cover_letter"}:
        return normalized
    return "resume"


PLACEHOLDER_CONTRACTS: dict[str, dict[str, dict[str, str]]] = {
    "resume": {
        "ROLE TITLE": {
            "source": "exact job title from the vacancy",
            "meaning": "the exact job title from the vacancy",
        },
        "PRIMARY VACANCY FOCUS": {
            "source": (
                "substantive vacancy responsibilities, workflows, technical "
                "requirements, and deliverables"
            ),
            "meaning": (
                "what the vacancy actually does based on substantive vacancy evidence"
            ),
        },
        "ROLE ALIGNMENT": {
            "source": "verified candidate evidence relevant to the vacancy",
            "meaning": "candidate evidence connected to the specific vacancy context",
        },
    },
    "cover_letter": {
        "ROLE TITLE": {
            "source": "exact job title from the vacancy",
            "meaning": "the exact job title from the vacancy",
        },
        "DATE": {
            "source": "application/document date",
            "meaning": "the application or document date",
        },
        "COMPANY NAME": {
            "source": "actual employer/company from the vacancy",
            "meaning": "the actual employer or company name",
        },
        "ROLE ALIGNMENT": {
            "source": (
                "verified candidate evidence naturally expressed within the "
                "surrounding cover-letter sentence"
            ),
            "meaning": (
                "candidate evidence connected to the vacancy in natural "
                "cover-letter prose"
            ),
        },
        "COMPANY ALIGNMENT": {
            "source": (
                "concise, factual connection between verified candidate "
                "evidence and the company context"
            ),
            "meaning": (
                "candidate-to-company connection without marketing or copied "
                "vacancy language"
            ),
        },
    },
}


class PlaceholderSemanticError(RuntimeError):
    """Raised when a placeholder value cannot be safely built or is invalid."""


_SENIORITY_WORDS = frozenset(
    {
        "graduate",
        "trainee",
        "working",
        "student",
        "intern",
        "junior",
        "associate",
        "senior",
        "lead",
        "principal",
    }
)

_MAX_FOCUS_WORDS = 10
_MAX_ALIGNMENT_WORDS = 25

# --- generic, non-job-specific grammar/formatting guards --------------------

_DUPLICATED_WORD = re.compile(r"\b(\w+)\s+\1\b", re.IGNORECASE)
_DUPLICATED_PUNCTUATION = re.compile(r"[.,;:]{2,}")
_MULTIPLE_SPACES = re.compile(r"  +")
_SENTENCE_END_PUNCTUATION = (".", "!", "?")
_DANGLING_END_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "but",
        "with",
        "to",
        "of",
        "in",
        "on",
        "for",
        "as",
        "at",
        "by",
        "from",
        "through",
        "within",
        "supporting",
    }
)
# Words whose spelling starts with a vowel letter but a consonant sound
# (or vice versa), so "a"/"an" agreement cannot be judged by letter alone.
_ARTICLE_VOWEL_LETTER_CONSONANT_SOUND = frozenset(
    {"university", "european", "unique", "unicorn", "user", "one-off", "useful"}
)
_ARTICLE_CONSONANT_LETTER_VOWEL_SOUND = frozenset(
    {"hour", "honest", "honor", "honour", "heir", "mba", "msc", "faq", "mri"}
)

# A single bare word (e.g. a stray domain-context match) is too ambiguous to
# describe a vacancy's substantive function; require a real phrase instead.
_MIN_FOCUS_PHRASE_WORDS = 2

# Generic recruitment-marketing / culture-copy language. Not company-specific:
# these are common careers-page phrasing patterns, never a company name.
_MARKETING_LANGUAGE_MARKERS = frozenset(
    {
        "passionate",
        "thrive",
        "unleash",
        "empower",
        "empowering",
        "cutting-edge",
        "cutting edge",
        "world-class",
        "world class",
        "best-in-class",
        "dynamic team",
        "fast-paced",
        "fast paced",
        "join us",
        "join our",
        "we believe",
        "our mission",
        "our culture",
        "our values",
        "bring your best",
        "bring out your best",
        "exciting opportunity",
        "exciting journey",
        "make an impact",
        "changing the world",
        "game-changing",
        "game changing",
        "industry-leading",
        "industry leading",
        "innovative culture",
        "unlock your potential",
    }
)

# Overclaiming keywords: safe to flag only when the classifier has already
# marked the evidence as transferable-only (never a direct-experience claim).
_OVERCLAIMING_MARKERS = frozenset(
    {
        "years of experience",
        "extensive experience",
        "proven track record",
        "led a team",
        "managed a team",
        "certified",
        "expert in",
        "expert-level",
        "industry experience",
    }
)


def _bare_word(word: str) -> str:
    return word.strip(".,;:!?()").lower()


def build_role_title(job_title: str) -> str:
    """[ROLE TITLE]: the exact resolved vacancy title, verbatim.

    Never upgraded, downgraded, generalized, or replaced with the domain.
    """
    title = job_title.strip()
    if not title:
        raise PlaceholderSemanticError("[ROLE TITLE] requires a resolved job title")
    return title


def build_company_name(company: str) -> str:
    """[COMPANY NAME]: the exact resolved employer name, verbatim."""
    name = company.strip()
    if not name:
        raise PlaceholderSemanticError("[COMPANY NAME] requires a resolved company")
    return name


def build_date(today: _date | None = None) -> str:
    """[DATE]: deterministic application/document date, nothing else."""
    return (today or _date.today()).strftime("%d %B %Y")


def _phrase_words(name: str) -> tuple[str, ...]:
    return tuple(word for word in name.strip().split() if word)


def _strip_seniority(words: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(
        word for word in words if word.strip(",.").lower() not in _SENIORITY_WORDS
    )


def build_primary_vacancy_focus(
    *,
    domain_context: tuple[str, ...] = (),
    workflows: tuple[str, ...] = (),
    responsibilities: tuple[str, ...] = (),
    deliverables: tuple[str, ...] = (),
    frozen_master_text: str = "",
) -> str:
    """[PRIMARY VACANCY FOCUS]: substantive professional work/function.

    Derived from substantive vacancy signals (never from the title alone,
    never from seniority labels). Preference order: domain context, then
    workflows, then a concise responsibility phrase, then deliverables.
    Truncated at a word boundary to a concise noun-phrase length; never a
    full copied sentence. A candidate phrase that already appears verbatim
    in the master's own frozen (non-placeholder) text is skipped, to keep
    the value distinguishable from frozen content during locked-content
    verification.
    """
    frozen_lower = frozen_master_text.lower()
    for source in (domain_context, workflows, responsibilities, deliverables):
        for candidate in source:
            words = _strip_seniority(_phrase_words(candidate))
            if len(words) < _MIN_FOCUS_PHRASE_WORDS:
                continue
            phrase = " ".join(words[:_MAX_FOCUS_WORDS]).rstrip(".,;:")
            if phrase and phrase.lower() not in frozen_lower:
                return phrase
    raise PlaceholderSemanticError(
        "[PRIMARY VACANCY FOCUS] requires substantive vacancy signal "
        "(domain context, workflows, responsibilities, or deliverables) "
        "that is not already frozen master text"
    )


_DOMAIN_ALIGNMENT_PHRASES: dict[str, str] = {
    "software_engineering": "the vacancy's software and data workflow requirements",
    "biomedical_scientific_research": (
        "the vacancy's scientific investigation and documentation requirements"
    ),
    "healthcare_technology": "the vacancy's biomedical and computational requirements",
    "technical_support_customer_success": (
        "the vacancy's technical investigation and communication requirements"
    ),
    "operations_logistics_administrative_technical": (
        "the vacancy's structured workflow and technical requirements"
    ),
}
_DEFAULT_ALIGNMENT_PHRASE = (
    "the vacancy's structured workflow and technical requirements"
)


def resolve_placeholder_contract(
    document_type: str | object, placeholder_name: str
) -> dict[str, str]:
    """Return the authoritative semantic contract for one placeholder in context."""
    normalized_document_type = _normalize_document_type(document_type)
    contract = PLACEHOLDER_CONTRACTS.get(normalized_document_type, {})
    name = " ".join(str(placeholder_name).strip().split()).upper()
    if name not in contract:
        raise PlaceholderSemanticError(
            f"[{name}] is not valid for {normalized_document_type}"
        )
    return dict(contract[name])


def build_role_alignment(
    domain_value: str, *, document_type: str | object = "resume"
) -> str:
    """[ROLE ALIGNMENT]: candidate evidence tied to the current artifact contract.

    Resume contract: vacancy-relevant evidence.
    Cover letter contract: candidate evidence phrased naturally in cover-letter prose.
    """
    normalized_document_type = _normalize_document_type(document_type)
    if normalized_document_type == "cover_letter":
        cover_letter_phrases = {
            "software_engineering": (
                "my experience supporting software and data workflows"
            ),
            "biomedical_scientific_research": (
                "my scientific investigation and documentation experience"
            ),
            "healthcare_technology": (
                "my experience connecting biomedical and computational work"
            ),
            "technical_support_customer_success": (
                "my experience supporting technical investigations and "
                "customer communication"
            ),
            "operations_logistics_administrative_technical": (
                "my experience in structured technical workflows and "
                "operational coordination"
            ),
        }
        return cover_letter_phrases.get(
            domain_value, "my relevant experience in structured technical workflows"
        )
    return _DOMAIN_ALIGNMENT_PHRASES.get(domain_value, _DEFAULT_ALIGNMENT_PHRASE)


def build_company_alignment(
    company: str, *, document_type: str | object = "resume"
) -> str:
    """[COMPANY ALIGNMENT]: a factual, artifact-aware company connection.

    Resume contract keeps this anchored to the vacancy context; cover-letter
    contract keeps it factual and natural without company marketing.
    """
    name = build_company_name(company)
    if _normalize_document_type(document_type) == "cover_letter":
        return f"my interest in {name} and the role"
    return f"the vacancy's stated responsibilities at {name}"


def validate_placeholder_value(
    name: str,
    value: str,
    *,
    document_type: str | object | None = None,
) -> list[str]:
    """Return a list of contract violations for `value`, empty if none.

    Generic, universal checks only: no per-job, per-company, or per-title
    branches. Applies to every placeholder value before it is accepted by
    the controlled mutation boundary.
    """
    problems: list[str] = []
    stripped = value.strip()
    if not stripped:
        problems.append(f"[{name}] value must not be empty")
        return problems

    if _DUPLICATED_WORD.search(stripped):
        problems.append(f"[{name}] value contains a duplicated word")
    if _DUPLICATED_PUNCTUATION.search(stripped):
        problems.append(f"[{name}] value contains duplicated punctuation")
    if _MULTIPLE_SPACES.search(stripped):
        problems.append(f"[{name}] value contains repeated whitespace")

    if name in {"ROLE ALIGNMENT", "COMPANY ALIGNMENT", "PRIMARY VACANCY FOCUS"}:
        sentence_count = stripped.count(". ") + (
            1 if stripped.rstrip().endswith(".") else 0
        )
        if sentence_count > 1:
            problems.append(
                f"[{name}] must be a concise phrase, not multiple sentences"
            )
        word_count = len(stripped.split())
        limit = (
            _MAX_FOCUS_WORDS
            if name == "PRIMARY VACANCY FOCUS"
            else _MAX_ALIGNMENT_WORDS
        )
        if word_count > limit * 2:
            problems.append(
                f"[{name}] value is too long ({word_count} words); "
                "vacancy text must be interpreted, not copied"
            )
    return problems


def detect_marketing_language(value: str) -> list[str]:
    """Return generic recruitment-marketing/culture-copy phrases found in `value`.

    The marker list is company-agnostic careers-page phrasing, never a
    specific employer's name or slogan. Used to keep [COMPANY ALIGNMENT] and
    [ROLE ALIGNMENT] factual, never marketing copy.
    """
    lowered = value.lower()
    return sorted(
        {marker for marker in _MARKETING_LANGUAGE_MARKERS if marker in lowered}
    )


def _word_ngrams(text: str, size: int) -> set[tuple[str, ...]]:
    words = [_bare_word(w) for w in text.split() if _bare_word(w)]
    if len(words) < size:
        return set()
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def detect_vacancy_copy(
    value: str, vacancy_phrases: tuple[str, ...], *, min_run: int = 5
) -> list[str]:
    """Return a conservative list of vacancy-language copying violations.

    Flags only a contiguous run of `min_run` or more shared words between
    `value` and any `vacancy_phrases` entry (case-insensitive). Individual
    shared keywords (e.g. "Python", "API", "SQL") never trigger this check;
    only sustained multi-word reproduction of vacancy wording does.
    """
    if not vacancy_phrases:
        return []
    value_ngrams = _word_ngrams(value, min_run)
    if not value_ngrams:
        return []
    problems: list[str] = []
    for phrase in vacancy_phrases:
        if value_ngrams & _word_ngrams(phrase, min_run):
            problems.append(
                "value appears to reproduce vacancy wording rather than "
                "express verified candidate evidence"
            )
            break
    return problems


def detect_overclaiming(value: str, *, transferable_only: bool) -> list[str]:
    """Return overclaiming markers found in `value` when evidence is only
    transferable (never directly verified for this domain).

    Conservative and generic: only checks for a fixed set of strong claim
    phrases (years of experience, certifications, leadership, industry
    experience). Does nothing when `transferable_only` is False.
    """
    if not transferable_only:
        return []
    lowered = value.lower()
    return sorted({marker for marker in _OVERCLAIMING_MARKERS if marker in lowered})


def detect_duplicated_concepts(
    values: dict[str, str], *, min_run: int = 3
) -> list[str]:
    """Return a conservative list of concept-duplication violations across
    different placeholder values destined for the same document.

    Flags a contiguous run of `min_run` or more shared words between two
    DIFFERENT placeholders' values; each placeholder should express a
    distinct semantic contribution to the final sentence(s).
    """
    problems: list[str] = []
    names = sorted(values)
    for i, first_name in enumerate(names):
        first_ngrams = _word_ngrams(values[first_name], min_run)
        if not first_ngrams:
            continue
        for second_name in names[i + 1 :]:
            second_ngrams = _word_ngrams(values[second_name], min_run)
            if first_ngrams & second_ngrams:
                problems.append(
                    f"[{first_name}] and [{second_name}] values repeat the "
                    "same phrase; each placeholder must express a distinct "
                    "concept"
                )
    return problems


def validate_placeholder_source(
    name: str,
    value: str,
    *,
    vacancy_phrases: tuple[str, ...] = (),
    transferable_only: bool = False,
    document_type: str | object | None = None,
) -> list[str]:
    """Return semantic-source contract violations for `value`, empty if none.

    Verifies the value's information source matches its placeholder's fixed
    semantic contract: [ROLE ALIGNMENT] and [COMPANY ALIGNMENT] must remain
    factual candidate-to-vacancy/company alignment, never vacancy-copy or
    marketing language; overclaiming is rejected when evidence is only
    transferable. Purely generic, structural checks: no job, company, or
    domain-specific branching.
    """
    problems: list[str] = []
    if name in {"ROLE ALIGNMENT", "COMPANY ALIGNMENT"}:
        for marker in detect_marketing_language(value):
            problems.append(
                f'[{name}] value contains marketing/culture-copy language: "{marker}"'
            )
        problems.extend(detect_overclaiming(value, transferable_only=transferable_only))
    if name == "ROLE ALIGNMENT":
        problems.extend(detect_vacancy_copy(value, vacancy_phrases))
    if (
        name == "COMPANY ALIGNMENT"
        and _normalize_document_type(document_type) == "cover_letter"
    ):
        if "our " in value.lower() or "we " in value.lower():
            problems.append(
                f"[{name}] value must remain factual candidate-to-company "
                "alignment, not company marketing"
            )
    return problems


def extract_placeholder_sentence_context(
    masked_paragraph_text: str, placeholder_name: str
) -> tuple[str, str] | None:
    """Return (text_before, text_after) the FIRST occurrence of the masked
    placeholder token in `masked_paragraph_text`, or None if absent.

    `masked_paragraph_text` is the master's own paragraph text with every
    placeholder already represented as `<PLACEHOLDER:NAME>` (the same
    representation already produced by `master_loader.snapshot_document`).
    This function never modifies that text.
    """
    token = f"<PLACEHOLDER:{placeholder_name}>"
    index = masked_paragraph_text.find(token)
    if index < 0:
        return None
    return masked_paragraph_text[:index], masked_paragraph_text[index + len(token) :]


def reconstruct_sentence(
    masked_paragraph_text: str, placeholder_name: str, value: str
) -> str:
    """Return the final sentence: the masked placeholder token(s) replaced by
    `value`, with every other character of the master text left untouched.
    """
    token = f"<PLACEHOLDER:{placeholder_name}>"
    return masked_paragraph_text.replace(token, value)


def validate_sentence_fit(
    masked_paragraph_text: str, placeholder_name: str, value: str
) -> list[str]:
    """Universal, deterministic sentence-fit checks against the master's own
    fixed surrounding text. Never rewrites, shortens, or reorders that text;
    only inspects it.

    Deliberately excludes article ("a"/"an") agreement: see
    `article_warnings` for that conservative, non-blocking check.
    """
    problems: list[str] = []
    context = extract_placeholder_sentence_context(
        masked_paragraph_text, placeholder_name
    )
    if context is None:
        return problems
    before, after = context
    stripped_value = value.strip()
    if not stripped_value:
        return problems
    value_words = stripped_value.split()
    before_words = before.strip().split()
    after_words = after.strip().split()

    # 1. duplicate adjacent word across the placeholder boundary
    if before_words and _bare_word(before_words[-1]) == _bare_word(value_words[0]):
        problems.append(
            f"[{placeholder_name}] value repeats the preceding master word "
            f'"{before_words[-1]}"'
        )
    if after_words and _bare_word(value_words[-1]) == _bare_word(after_words[0]):
        problems.append(
            f"[{placeholder_name}] value repeats the following master word "
            f'"{after_words[0]}"'
        )

    # 2. malformed/duplicated punctuation created at either boundary
    boundary_before = (before[-1:] if before else "") + stripped_value[:1]
    boundary_after = stripped_value[-1:] + (after[:1] if after else "")
    if _DUPLICATED_PUNCTUATION.search(
        boundary_before
    ) or _DUPLICATED_PUNCTUATION.search(boundary_after):
        problems.append(
            f"[{placeholder_name}] value creates duplicated punctuation with "
            "the surrounding master text"
        )

    # 3. multiple sentences inside a phrase-type placeholder value
    sentence_count = stripped_value.count(". ") + (
        1 if stripped_value.rstrip().endswith((".", "!", "?")) else 0
    )
    if sentence_count > 1:
        problems.append(
            f"[{placeholder_name}] value must be a concise phrase, not "
            "multiple sentences"
        )

    # 4. sentence-position capitalization: placeholder starts the sentence
    if (
        not before.strip()
        and stripped_value[0].isalpha()
        and stripped_value[0].islower()
    ):
        problems.append(
            f"[{placeholder_name}] value must be capitalized at the start of "
            "the master's sentence"
        )

    # 5. conservative sentence-fragment detection: placeholder ends the
    # sentence and the value's last word is a dangling function word
    after_stripped = after.lstrip()
    at_sentence_end = (
        not after_stripped or after_stripped[0] in _SENTENCE_END_PUNCTUATION
    )
    last_word = value_words[-1].strip(".,;:").lower()
    if at_sentence_end and last_word in _DANGLING_END_WORDS:
        problems.append(
            f"[{placeholder_name}] value ends with a dangling word before "
            "the master's sentence end"
        )

    return problems


def article_warnings(
    masked_paragraph_text: str, placeholder_name: str, value: str
) -> list[str]:
    """Conservative, non-blocking "a"/"an" agreement observations.

    Deliberately never a hard failure: English pronunciation has real
    spelling exceptions ("a university", "an hour", "a European", "an MBA").
    Callers must treat this as advisory only and must never fail generation
    or reject a replacement value because of it.
    """
    warnings: list[str] = []
    context = extract_placeholder_sentence_context(
        masked_paragraph_text, placeholder_name
    )
    if context is None:
        return warnings
    before, _after = context
    before_words = before.strip().split()
    if not before_words:
        return warnings
    last_word = before_words[-1].lower()
    if last_word not in {"a", "an"}:
        return warnings
    first_word = value.strip().split()[0] if value.strip() else ""
    if not first_word:
        return warnings
    bare_word = first_word.strip(".,;:()").lower()
    lead_word = bare_word.split("-")[0]
    starts_with_vowel_letter = bare_word[:1] in "aeiou"
    if (
        last_word == "a"
        and starts_with_vowel_letter
        and bare_word not in _ARTICLE_VOWEL_LETTER_CONSONANT_SOUND
        and lead_word not in _ARTICLE_VOWEL_LETTER_CONSONANT_SOUND
    ):
        warnings.append(
            f'[{placeholder_name}] value "{value}" follows "a"; verify the '
            'pronunciation agrees (English has exceptions, e.g. "a university")'
        )
    if (
        last_word == "an"
        and not starts_with_vowel_letter
        and bare_word not in _ARTICLE_CONSONANT_LETTER_VOWEL_SOUND
        and lead_word not in _ARTICLE_CONSONANT_LETTER_VOWEL_SOUND
    ):
        warnings.append(
            f'[{placeholder_name}] value "{value}" follows "an"; verify the '
            'pronunciation agrees (English has exceptions, e.g. "an MBA")'
        )
    return warnings


__all__ = [
    "COVER_LETTER_PLACEHOLDER_VOCABULARY",
    "PLACEHOLDER_VOCABULARY_BY_DOCUMENT_TYPE",
    "RESUME_PLACEHOLDER_VOCABULARY",
    "PlaceholderSemanticError",
    "article_warnings",
    "build_company_alignment",
    "build_company_name",
    "build_date",
    "build_primary_vacancy_focus",
    "build_role_alignment",
    "build_role_title",
    "detect_duplicated_concepts",
    "resolve_placeholder_contract",
    "detect_marketing_language",
    "detect_overclaiming",
    "detect_vacancy_copy",
    "extract_placeholder_sentence_context",
    "reconstruct_sentence",
    "validate_placeholder_source",
    "validate_placeholder_value",
    "validate_sentence_fit",
]
