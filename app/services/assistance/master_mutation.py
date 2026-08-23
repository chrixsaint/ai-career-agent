"""Controlled placeholder-only mutation for approved master working copies."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
from enum import Enum
from pathlib import Path

from docx import Document
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.assistance.domain_classifier import (
    ClassificationResult,
    ClassificationStatus,
)
from app.services.assistance.master_loader import (
    LockedContentComparisonStatus,
    MasterDocumentType,
    MasterSnapshot,
    compare_locked_content,
    snapshot_document,
)
from app.services.assistance.master_registry import ApprovedMasterDomain
from app.services.assistance.placeholder_semantics import (
    detect_duplicated_concepts,
    validate_placeholder_source,
    validate_placeholder_value,
    validate_sentence_fit,
)


class MutationErrorCode(str, Enum):
    """Explicit failures from the controlled mutation boundary."""

    UNKNOWN_PLACEHOLDER = "UNKNOWN_PLACEHOLDER"
    PLACEHOLDER_NOT_IN_MASTER = "PLACEHOLDER_NOT_IN_MASTER"
    PLACEHOLDER_NOT_ALLOWED = "PLACEHOLDER_NOT_ALLOWED"
    PLACEHOLDER_DOCUMENT_TYPE_MISMATCH = "PLACEHOLDER_DOCUMENT_TYPE_MISMATCH"
    REPLACEMENT_REQUIRED = "REPLACEMENT_REQUIRED"
    INVALID_REPLACEMENT = "INVALID_REPLACEMENT"
    UNSUPPORTED_CANDIDATE_CLAIM = "UNSUPPORTED_CANDIDATE_CLAIM"
    COMPANY_INFORMATION_UNAVAILABLE = "COMPANY_INFORMATION_UNAVAILABLE"
    ROLE_INFORMATION_UNAVAILABLE = "ROLE_INFORMATION_UNAVAILABLE"
    LOCKED_CONTENT_CHANGED = "LOCKED_CONTENT_CHANGED"
    MASTER_SOURCE_CHANGED = "MASTER_SOURCE_CHANGED"
    MUTATION_FAILED = "MUTATION_FAILED"
    CLASSIFICATION_NOT_SELECTABLE = "CLASSIFICATION_NOT_SELECTABLE"
    OUTPUT_INSIDE_MASTER_DIRECTORY = "OUTPUT_INSIDE_MASTER_DIRECTORY"
    PLACEHOLDER_GRAMMAR_INVALID = "PLACEHOLDER_GRAMMAR_INVALID"
    PLACEHOLDER_SOURCE_INVALID = "PLACEHOLDER_SOURCE_INVALID"


class MasterMutationError(RuntimeError):
    """Non-recoverable controlled mutation error."""

    def __init__(self, code: MutationErrorCode, message: str) -> None:
        super().__init__(f"{code.value}: {message}")
        self.code = code


class MutationPolicy(BaseModel):
    """Versioned policy metadata for a controlled mutation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str = Field(default="phase3-placeholder-only-v1", min_length=1)
    evidence_references: tuple[str, ...] = ()
    vacancy_source_available: bool = True
    company_information_available: bool = True
    vacancy_reference_phrases: tuple[str, ...] = ()
    """Raw vacancy responsibility/workflow/requirement text, used only to
    detect [ROLE ALIGNMENT] values that reproduce vacancy wording instead of
    expressing verified candidate evidence. Never written to any document."""


class MutationPlan(BaseModel):
    """Validated request to replace existing placeholders in one master."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    domain: ApprovedMasterDomain
    document_type: MasterDocumentType
    master_version: str
    master_source_hash: str
    replacements: dict[str, str]
    classification_result: ClassificationResult
    policy: MutationPolicy = Field(default_factory=MutationPolicy)

    @model_validator(mode="after")
    def _classification_must_be_selectable(self) -> MutationPlan:
        if (
            self.classification_result.classification_status
            != ClassificationStatus.DOMAIN_SELECTED
        ):
            raise ValueError(
                "mutation requires a DOMAIN_SELECTED classification result"
            )
        if self.classification_result.selected_domain != self.domain:
            raise ValueError("mutation domain must match classification result")
        return self


class MutationResultStatus(str, Enum):
    """Mutation outcome."""

    MUTATION_SUCCESS = "MUTATION_SUCCESS"


class MutationResult(BaseModel):
    """Successful controlled mutation result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: MutationResultStatus
    domain: ApprovedMasterDomain
    document_type: MasterDocumentType
    master_version: str
    source_hash: str
    original_locked_content_hash: str
    result_locked_content_hash: str
    mutated_placeholders: tuple[str, ...]
    output_path: Path
    locked_content_changed: bool = False
    evidence_references: tuple[str, ...] = ()
    mutation_policy_version: str
    replacements: dict[str, str] = {}
    validation_original_runs: tuple[
        tuple[str, int, int, int, tuple[str, ...]], ...
    ] = ()


_BLOCKED_UNSUPPORTED_CLAIMS = (
    "customer support employment",
    "worked in customer support",
    "managed logistics operations",
    "operations manager",
    "handled patient data",
    "clinical informatics experience",
    "developed medical devices",
    "used zendesk",
    "used sap",
    "used salesforce",
    "fda/m dr",
    "fda/mdr",
)


def _canonical_name(value: str) -> str:
    stripped = value.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        stripped = stripped[1:-1]
    return " ".join(stripped.split()).upper()


def _validate_replacement_value(
    name: str, value: str, plan: MutationPlan, snapshot: MasterSnapshot
) -> None:
    if not isinstance(value, str) or not value.strip():
        raise MasterMutationError(
            MutationErrorCode.INVALID_REPLACEMENT,
            f"Replacement for [{name}] must be non-empty text",
        )
    lowered = value.lower()
    if any(phrase in lowered for phrase in _BLOCKED_UNSUPPORTED_CLAIMS):
        raise MasterMutationError(
            MutationErrorCode.UNSUPPORTED_CANDIDATE_CLAIM,
            f"Replacement for [{name}] contains an unsupported candidate claim",
        )
    if name == "COMPANY NAME" and not plan.policy.company_information_available:
        raise MasterMutationError(
            MutationErrorCode.COMPANY_INFORMATION_UNAVAILABLE,
            "Company information is required for [COMPANY NAME]",
        )
    if name == "ROLE TITLE" and not plan.policy.vacancy_source_available:
        raise MasterMutationError(
            MutationErrorCode.ROLE_INFORMATION_UNAVAILABLE,
            "Vacancy information is required for [ROLE TITLE]",
        )
    if (
        name in {"ROLE ALIGNMENT", "PRIMARY VACANCY FOCUS", "COMPANY ALIGNMENT"}
        and not plan.policy.evidence_references
        and name != "COMPANY ALIGNMENT"
    ):
        raise MasterMutationError(
            MutationErrorCode.UNSUPPORTED_CANDIDATE_CLAIM,
            f"[{name}] requires evidence references",
        )
    problems = validate_placeholder_value(name, value, document_type=plan.document_type)
    for paragraph in snapshot.paragraphs:
        problems.extend(validate_sentence_fit(paragraph.text, name, value))
    if problems:
        raise MasterMutationError(
            MutationErrorCode.PLACEHOLDER_GRAMMAR_INVALID,
            f"Replacement for [{name}] failed semantic contract validation: "
            + "; ".join(problems),
        )
    source_problems = validate_placeholder_source(
        name,
        value,
        vacancy_phrases=plan.policy.vacancy_reference_phrases,
        transferable_only=plan.classification_result.transferable_only,
        document_type=plan.document_type,
    )
    if source_problems:
        raise MasterMutationError(
            MutationErrorCode.PLACEHOLDER_SOURCE_INVALID,
            f"Replacement for [{name}] failed semantic source validation: "
            + "; ".join(source_problems),
        )


def _iter_document_paragraphs(
    document: Document,
) -> list[tuple[str, int, object]]:
    paragraphs: list[tuple[str, int, object]] = [
        ("body", index, paragraph)
        for index, paragraph in enumerate(document.paragraphs)
    ]
    for table_index, table in enumerate(document.tables):
        for cell_index, cell in enumerate(table._cells):
            paragraphs.extend(
                (
                    f"table:{table_index}:cell:{cell_index}",
                    paragraph_index,
                    paragraph,
                )
                for paragraph_index, paragraph in enumerate(cell.paragraphs)
            )
    for section_index, section in enumerate(document.sections):
        for kind, container in (("header", section.header), ("footer", section.footer)):
            paragraphs.extend(
                (f"{kind}:{section_index}", index, paragraph)
                for index, paragraph in enumerate(container.paragraphs)
            )
    return paragraphs


def _paragraph_for_scope(document: Document, scope: str, index: int) -> object:
    for candidate_scope, candidate_index, paragraph in _iter_document_paragraphs(
        document
    ):
        if candidate_scope == scope and candidate_index == index:
            return paragraph
    raise MasterMutationError(
        MutationErrorCode.PLACEHOLDER_NOT_IN_MASTER,
        f"Placeholder scope is unavailable: {scope}[{index}]",
    )


def _placeholder_occurrences(
    document: Document, raw_tokens: tuple[str, ...]
) -> list[tuple[str, int, int, int, str, int]]:
    occurrences: list[tuple[str, int, int, int, str, int]] = []
    for scope, paragraph_index, paragraph in _iter_document_paragraphs(document):
        joined = "".join(run.text for run in paragraph.runs)
        for target in raw_tokens:
            start = 0
            while True:
                found = joined.find(target, start)
                if found < 0:
                    break
                run_start: int | None = None
                run_end: int | None = None
                cursor = 0
                for run_index, run in enumerate(paragraph.runs):
                    next_cursor = cursor + len(run.text)
                    if next_cursor > found and run_start is None:
                        run_start = run_index
                    if next_cursor >= found + len(target):
                        run_end = run_index
                        break
                    cursor = next_cursor
                if run_start is not None and run_end is not None:
                    occurrences.append(
                        (scope, paragraph_index, run_start, run_end, target, found)
                    )
                start = found + len(target)
    return occurrences


def _replace_occurrence(
    document: Document,
    name: str,
    replacement: str,
    occurrence: tuple[str, int, int, int, str, int],
) -> None:
    scope, paragraph_index, run_start, run_end, target, target_start = occurrence
    paragraph = _paragraph_for_scope(document, scope, paragraph_index)
    joined = "".join(run.text for run in paragraph.runs)
    if target_start < 0 or target_start + len(target) > len(joined):
        raise MasterMutationError(
            MutationErrorCode.PLACEHOLDER_NOT_IN_MASTER,
            f"[{name}] was not found in the working copy",
        )
    prefix = "".join(run.text for run in paragraph.runs[:run_start])
    span_text = "".join(run.text for run in paragraph.runs[run_start : run_end + 1])
    local_start = target_start - len(prefix)
    local_end = local_start + len(target)
    replacement_text = span_text[:local_start] + replacement + span_text[local_end:]
    paragraph.runs[run_start].text = replacement_text
    for index in range(run_start + 1, run_end + 1):
        paragraph.runs[index].text = ""


def _restore_placeholder_tokens(
    path: Path,
    original_runs: tuple[tuple[str, int, int, int, tuple[str, ...]], ...],
) -> None:
    document = Document(path)
    for scope, paragraph_index, run_start, _run_end, texts in original_runs:
        paragraph = _paragraph_for_scope(document, scope, paragraph_index)
        for offset, text in enumerate(texts):
            paragraph.runs[run_start + offset].text = text
    document.save(path)


def _preserved_placeholders(document_type: MasterDocumentType) -> frozenset[str]:
    """Return placeholders intentionally left untouched by the application generator."""
    if document_type == MasterDocumentType.RESUME:
        return frozenset({"PRIMARY VACANCY FOCUS", "ROLE ALIGNMENT"})
    if document_type == MasterDocumentType.COVER_LETTER:
        return frozenset({"ROLE ALIGNMENT", "COMPANY ALIGNMENT"})
    return frozenset()


def mutate_master(
    snapshot: MasterSnapshot,
    plan: MutationPlan,
    output_path: Path,
) -> MutationResult:
    """Create a copy and replace only placeholders already present in snapshot."""
    if plan.domain != snapshot.domain or plan.document_type != snapshot.document_type:
        raise MasterMutationError(
            MutationErrorCode.MUTATION_FAILED,
            "Mutation plan does not match the loaded master snapshot",
        )
    if plan.master_version != snapshot.master_version:
        raise MasterMutationError(
            MutationErrorCode.MASTER_SOURCE_CHANGED, "Master version mismatch"
        )
    if plan.master_source_hash != snapshot.source_hash:
        raise MasterMutationError(
            MutationErrorCode.MASTER_SOURCE_CHANGED, "Master source hash mismatch"
        )
    source_path = snapshot.source_path.resolve()
    output_resolved = output_path.resolve()
    source_is_approved = "standards" in {parent.name for parent in source_path.parents}
    if output_resolved == source_path or (
        source_is_approved and output_resolved.is_relative_to(source_path.parent)
    ):
        raise MasterMutationError(
            MutationErrorCode.OUTPUT_INSIDE_MASTER_DIRECTORY,
            "Working output must be outside the approved master directory",
        )

    approved = {item.name for item in snapshot.placeholders}
    replacements = {
        _canonical_name(key): value for key, value in plan.replacements.items()
    }
    unknown = sorted(set(replacements) - approved)
    if unknown:
        raise MasterMutationError(
            MutationErrorCode.UNKNOWN_PLACEHOLDER,
            f"Unknown or document-incompatible placeholder(s): {', '.join(unknown)}",
        )
    preserved = _preserved_placeholders(snapshot.document_type)
    missing = sorted(approved - set(replacements))
    missing_required = [name for name in missing if name not in preserved]
    if missing_required:
        raise MasterMutationError(
            MutationErrorCode.REPLACEMENT_REQUIRED,
            f"Replacement required for: {', '.join(missing_required)}",
        )
    for name, value in replacements.items():
        _validate_replacement_value(name, value, plan, snapshot)
    duplicated_concepts = detect_duplicated_concepts(replacements)
    if duplicated_concepts:
        raise MasterMutationError(
            MutationErrorCode.PLACEHOLDER_SOURCE_INVALID,
            "; ".join(duplicated_concepts),
        )

    source_hash_before = hashlib.sha256(snapshot.source_path.read_bytes()).hexdigest()
    if source_hash_before != snapshot.source_hash:
        raise MasterMutationError(
            MutationErrorCode.MASTER_SOURCE_CHANGED, "Master changed after snapshot"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()
    with tempfile.TemporaryDirectory(prefix="master-mutation-") as temp_dir:
        working_path = Path(temp_dir) / output_path.name
        shutil.copy2(snapshot.source_path, working_path)
        document = Document(working_path)
        original_document = Document(working_path)
        original_runs: list[tuple[str, int, int, int, tuple[str, ...]]] = []
        for name in replacements:
            raw_tokens = tuple(
                dict.fromkeys(
                    item.raw_text for item in snapshot.placeholders if item.name == name
                )
            )
            occurrences = _placeholder_occurrences(document, raw_tokens)
            if not occurrences:
                raise MasterMutationError(
                    MutationErrorCode.PLACEHOLDER_NOT_IN_MASTER,
                    f"[{name}] was not found in the working copy",
                )
            for occurrence in reversed(occurrences):
                scope, paragraph_index, run_start, run_end, _target, _start = occurrence
                original_paragraph = _paragraph_for_scope(
                    original_document,
                    scope,
                    paragraph_index,
                )
                original_runs.append(
                    (
                        scope,
                        paragraph_index,
                        run_start,
                        run_end,
                        tuple(
                            run.text
                            for run in original_paragraph.runs[run_start : run_end + 1]
                        ),
                    )
                )
                _replace_occurrence(document, name, replacements[name], occurrence)
        document.save(working_path)
        restored_snapshot = snapshot_mutated_document(
            snapshot,
            working_path,
            tuple(original_runs),
        )
        comparison = compare_locked_content(snapshot, restored_snapshot)
        if comparison.status == LockedContentComparisonStatus.LOCKED_CONTENT_CHANGED:
            raise MasterMutationError(
                MutationErrorCode.LOCKED_CONTENT_CHANGED,
                "Working copy differs from the approved master after "
                "placeholder masking",
            )
        shutil.copy2(working_path, output_path)

    if (
        hashlib.sha256(snapshot.source_path.read_bytes()).hexdigest()
        != snapshot.source_hash
    ):
        raise MasterMutationError(
            MutationErrorCode.MASTER_SOURCE_CHANGED,
            "Master changed during mutation",
        )
    return MutationResult(
        status=MutationResultStatus.MUTATION_SUCCESS,
        domain=snapshot.domain,
        document_type=snapshot.document_type,
        master_version=snapshot.master_version,
        source_hash=snapshot.source_hash,
        original_locked_content_hash=snapshot.locked_content_hash,
        result_locked_content_hash=snapshot.locked_content_hash,
        mutated_placeholders=tuple(sorted(replacements)),
        output_path=output_path,
        evidence_references=plan.policy.evidence_references,
        mutation_policy_version=plan.policy.version,
        replacements=replacements,
        validation_original_runs=tuple(original_runs),
    )


def snapshot_mutated_document(
    snapshot: MasterSnapshot,
    output_path: Path,
    original_runs: tuple[tuple[str, int, int, int, tuple[str, ...]], ...],
) -> MasterSnapshot:
    """Snapshot a mutated copy after restoring its approved placeholder tokens."""
    if not output_path.is_file():
        raise MasterMutationError(
            MutationErrorCode.MUTATION_FAILED,
            "Mutated document does not exist",
        )
    with tempfile.TemporaryDirectory(prefix="master-validation-") as temp_dir:
        validation_path = Path(temp_dir) / output_path.name
        shutil.copy2(output_path, validation_path)
        _restore_placeholder_tokens(validation_path, original_runs)
        return snapshot_document(
            document=Document(validation_path),
            domain=snapshot.domain,
            document_type=snapshot.document_type,
            source_path=validation_path,
            master_version=snapshot.master_version,
        )


__all__ = [
    "MasterMutationError",
    "MutationErrorCode",
    "MutationPlan",
    "MutationPolicy",
    "MutationResult",
    "MutationResultStatus",
    "mutate_master",
    "snapshot_mutated_document",
]
