"""Read-only loading and integrity snapshots for approved master DOCX files."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from enum import Enum
from pathlib import Path
from typing import Any

from docx import Document
from docx.document import Document as DocumentObject
from docx.text.paragraph import Paragraph
from pydantic import BaseModel, ConfigDict

from app.services.assistance.master_registry import (
    ApprovedMaster,
    ApprovedMasterDomain,
    approved_master_registry,
)
from app.services.assistance.placeholder_semantics import (
    PLACEHOLDER_VOCABULARY_BY_DOCUMENT_TYPE,
)


class MasterDocumentType(str, Enum):
    """Approved master document kinds supported by the loader."""

    RESUME = "resume"
    COVER_LETTER = "cover_letter"


class MasterErrorCode(str, Enum):
    """Structured failures from read-only master loading and comparison."""

    MASTER_NOT_FOUND = "MASTER_NOT_FOUND"
    MASTER_INVALID = "MASTER_INVALID"
    MASTER_SOURCE_CHANGED = "MASTER_SOURCE_CHANGED"
    MASTER_PLACEHOLDER_CONTRACT_INVALID = "MASTER_PLACEHOLDER_CONTRACT_INVALID"
    UNKNOWN_PLACEHOLDER = "UNKNOWN_PLACEHOLDER"
    LOCKED_CONTENT_CHANGED = "LOCKED_CONTENT_CHANGED"


class MasterLoadError(RuntimeError):
    """Explicit, non-recoverable master governance error."""

    def __init__(
        self, code: MasterErrorCode, message: str, *, path: Path | None = None
    ) -> None:
        super().__init__(f"{code.value}: {message}")
        self.code = code
        self.path = path


class PlaceholderLocation(BaseModel):
    """Precise structural location of an approved placeholder."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    raw_text: str
    scope: str
    paragraph_index: int
    run_start: int
    run_end: int
    text_start: int
    text_end: int


class RunSnapshot(BaseModel):
    """Run text/formatting captured without reducing the master to plain text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    bold: bool | None = None
    italic: bool | None = None
    underline: str | bool | None = None
    font_name: str | None = None
    font_size_emu: int | None = None


class TabStopSnapshot(BaseModel):
    """Paragraph tab-stop contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    position: int | None = None
    alignment: str | None = None
    leader: str | None = None


class ParagraphSnapshot(BaseModel):
    """Paragraph text, run structure, and formatting contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    scope: str
    index: int
    text: str
    style: str | None = None
    alignment: str | None = None
    keep_with_next: bool | None = None
    keep_together: bool | None = None
    space_before: int | None = None
    space_after: int | None = None
    line_spacing: str | float | None = None
    left_indent: int | None = None
    right_indent: int | None = None
    first_line_indent: int | None = None
    tab_stops: tuple[TabStopSnapshot, ...] = ()
    runs: tuple[RunSnapshot, ...] = ()


class MasterFormattingContract(BaseModel):
    """Document-level formatting and page contract recorded for later phases."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    page_width_emu: int
    page_height_emu: int
    top_margin_emu: int
    bottom_margin_emu: int
    left_margin_emu: int
    right_margin_emu: int
    required_page_count: int


class MasterSnapshot(BaseModel):
    """Immutable read-only representation of an approved master document."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    domain: ApprovedMasterDomain
    document_type: MasterDocumentType
    source_path: Path
    master_version: str
    source_hash: str
    locked_content_hash: str
    placeholders: tuple[PlaceholderLocation, ...]
    paragraphs: tuple[ParagraphSnapshot, ...]
    formatting: MasterFormattingContract


class LockedContentComparisonStatus(str, Enum):
    """Distinguish safe placeholder changes from protected-content changes."""

    UNCHANGED = "UNCHANGED"
    APPROVED_PLACEHOLDER_CHANGE = "APPROVED_PLACEHOLDER_CHANGE"
    LOCKED_CONTENT_CHANGED = "LOCKED_CONTENT_CHANGED"


class LockedContentComparison(BaseModel):
    """Deterministic comparison result for future working-copy validation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: LockedContentComparisonStatus
    before_locked_hash: str
    after_locked_hash: str
    changed_placeholders: tuple[str, ...] = ()


_ALLOWED_PLACEHOLDERS = {
    MasterDocumentType.RESUME: PLACEHOLDER_VOCABULARY_BY_DOCUMENT_TYPE["resume"],
    MasterDocumentType.COVER_LETTER: (
        PLACEHOLDER_VOCABULARY_BY_DOCUMENT_TYPE["cover_letter"]
    ),
}
_PLACEHOLDER_PATTERN = re.compile(r"\[[^\[\]\r\n]+\]")


def _enum_value(value: object) -> str | None:
    if value is None:
        return None
    return str(getattr(value, "value", value))


def _length_value(value: object) -> int | None:
    return int(value) if value is not None else None


def _canonical_placeholder_name(raw_text: str) -> str:
    return " ".join(raw_text[1:-1].split()).upper()


def _source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _paragraph_format_snapshot(paragraph: Paragraph) -> dict[str, Any]:
    formatting = paragraph.paragraph_format
    return {
        "style": paragraph.style.name if paragraph.style else None,
        "alignment": _enum_value(paragraph.alignment),
        "keep_with_next": formatting.keep_with_next,
        "keep_together": formatting.keep_together,
        "space_before": _length_value(formatting.space_before),
        "space_after": _length_value(formatting.space_after),
        "line_spacing": _enum_value(formatting.line_spacing_rule)
        if formatting.line_spacing_rule is not None
        else formatting.line_spacing,
        "left_indent": _length_value(formatting.left_indent),
        "right_indent": _length_value(formatting.right_indent),
        "first_line_indent": _length_value(formatting.first_line_indent),
        "tab_stops": tuple(
            TabStopSnapshot(
                position=_length_value(stop.position),
                alignment=_enum_value(stop.alignment),
                leader=_enum_value(stop.leader),
            )
            for stop in formatting.tab_stops
        ),
    }


def _run_snapshot(run: object, text: str | None = None) -> RunSnapshot:
    font = run.font
    return RunSnapshot(
        text=run.text if text is None else text,
        bold=run.bold,
        italic=run.italic,
        underline=run.underline,
        font_name=font.name,
        font_size_emu=_length_value(font.size),
    )


def _paragraph_placeholders(
    paragraph: Paragraph, scope: str, index: int
) -> tuple[PlaceholderLocation, ...]:
    joined = "".join(run.text for run in paragraph.runs)
    locations: list[PlaceholderLocation] = []
    for match in _PLACEHOLDER_PATTERN.finditer(joined):
        run_start: int | None = None
        run_end: int | None = None
        cursor = 0
        for run_index, run in enumerate(paragraph.runs):
            next_cursor = cursor + len(run.text)
            if next_cursor > match.start() and run_start is None:
                run_start = run_index
            if next_cursor >= match.end():
                run_end = run_index
                break
            cursor = next_cursor
        if run_start is None or run_end is None:
            continue
        locations.append(
            PlaceholderLocation(
                name=_canonical_placeholder_name(match.group()),
                raw_text=match.group(),
                scope=scope,
                paragraph_index=index,
                run_start=run_start,
                run_end=run_end,
                text_start=match.start(),
                text_end=match.end(),
            )
        )
    return tuple(locations)


def _masked_run_text(
    paragraph: Paragraph, run_index: int, placeholders: tuple[PlaceholderLocation, ...]
) -> str:
    run = paragraph.runs[run_index]
    run_start = sum(len(item.text) for item in paragraph.runs[:run_index])
    run_end = run_start + len(run.text)
    pieces: list[str] = []
    cursor = run_start
    for placeholder in sorted(placeholders, key=lambda item: item.text_start):
        if placeholder.text_end <= run_start or placeholder.text_start >= run_end:
            continue
        overlap_start = max(placeholder.text_start, run_start)
        overlap_end = min(placeholder.text_end, run_end)
        if overlap_start > cursor:
            pieces.append(paragraph.text[cursor:overlap_start])
        if overlap_start == placeholder.text_start:
            pieces.append(f"<PLACEHOLDER:{placeholder.name}>")
        cursor = overlap_end
    if cursor < run_end:
        pieces.append(paragraph.text[cursor:run_end])
    return "".join(pieces)


def _masked_paragraph_text(
    paragraph: Paragraph,
    placeholders: tuple[PlaceholderLocation, ...],
) -> str:
    text = paragraph.text
    pieces: list[str] = []
    cursor = 0
    for placeholder in placeholders:
        pieces.append(text[cursor : placeholder.text_start])
        pieces.append(f"<PLACEHOLDER:{placeholder.name}>")
        cursor = placeholder.text_end
    pieces.append(text[cursor:])
    return "".join(pieces)


def _paragraph_snapshot(
    paragraph: Paragraph, scope: str, index: int
) -> tuple[ParagraphSnapshot, tuple[PlaceholderLocation, ...]]:
    placeholders = _paragraph_placeholders(paragraph, scope, index)
    formatting = _paragraph_format_snapshot(paragraph)
    snapshot = ParagraphSnapshot(
        scope=scope,
        index=index,
        text=_masked_paragraph_text(paragraph, placeholders),
        style=formatting["style"],
        alignment=formatting["alignment"],
        keep_with_next=formatting["keep_with_next"],
        keep_together=formatting["keep_together"],
        space_before=formatting["space_before"],
        space_after=formatting["space_after"],
        line_spacing=formatting["line_spacing"],
        left_indent=formatting["left_indent"],
        right_indent=formatting["right_indent"],
        first_line_indent=formatting["first_line_indent"],
        tab_stops=formatting["tab_stops"],
        runs=tuple(
            _run_snapshot(run, _masked_run_text(paragraph, run_index, placeholders))
            for run_index, run in enumerate(paragraph.runs)
        ),
    )
    return snapshot, placeholders


def _iter_body_paragraphs(
    document: DocumentObject,
) -> Iterable[tuple[str, int, Paragraph]]:
    for index, paragraph in enumerate(document.paragraphs):
        yield "body", index, paragraph
    for table_index, table in enumerate(document.tables):
        for cell_index, cell in enumerate(table._cells):
            for paragraph_index, paragraph in enumerate(cell.paragraphs):
                yield (
                    f"table:{table_index}:cell:{cell_index}",
                    paragraph_index,
                    paragraph,
                )


def _iter_header_footer_paragraphs(
    document: DocumentObject,
) -> Iterable[tuple[str, int, Paragraph]]:
    for section_index, section in enumerate(document.sections):
        for kind, container in (
            ("header", section.header),
            ("footer", section.footer),
        ):
            for index, paragraph in enumerate(container.paragraphs):
                yield f"{kind}:{section_index}", index, paragraph


def _formatting_contract(
    document: DocumentObject, document_type: MasterDocumentType
) -> MasterFormattingContract:
    section = document.sections[0]
    return MasterFormattingContract(
        page_width_emu=int(section.page_width),
        page_height_emu=int(section.page_height),
        top_margin_emu=int(section.top_margin),
        bottom_margin_emu=int(section.bottom_margin),
        left_margin_emu=int(section.left_margin),
        right_margin_emu=int(section.right_margin),
        required_page_count=2 if document_type == MasterDocumentType.RESUME else 1,
    )


def _canonical_locked_payload(snapshot_parts: list[ParagraphSnapshot]) -> bytes:
    canonical_parts = []
    for part in snapshot_parts:
        merged_runs = []
        for run in part.runs:
            if merged_runs and merged_runs[-1].model_copy(
                update={"text": ""}
            ) == run.model_copy(update={"text": ""}):
                merged_runs[-1] = merged_runs[-1].model_copy(
                    update={"text": merged_runs[-1].text + run.text}
                )
            else:
                merged_runs.append(run)
        canonical_parts.append(part.model_copy(update={"runs": tuple(merged_runs)}))
    return json.dumps(
        [part.model_dump(mode="json") for part in canonical_parts],
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _validate_placeholders(
    placeholders: tuple[PlaceholderLocation, ...], document_type: MasterDocumentType
) -> None:
    allowed = _ALLOWED_PLACEHOLDERS[document_type]
    unknown = sorted({item.name for item in placeholders if item.name not in allowed})
    if unknown:
        raise MasterLoadError(
            MasterErrorCode.UNKNOWN_PLACEHOLDER,
            f"Unknown placeholder(s): {', '.join(unknown)}",
        )
    present = {item.name for item in placeholders}
    missing = sorted(allowed - present)
    if missing:
        raise MasterLoadError(
            MasterErrorCode.MASTER_PLACEHOLDER_CONTRACT_INVALID,
            f"Missing approved placeholder(s): {', '.join(missing)}",
        )


def _document_type_path(
    master: ApprovedMaster, document_type: MasterDocumentType
) -> Path:
    return (
        master.resume_path
        if document_type == MasterDocumentType.RESUME
        else master.cover_letter_path
    )


def load_approved_master(
    domain: ApprovedMasterDomain,
    document_type: MasterDocumentType,
    *,
    repo_root: Path | None = None,
    expected_source_hash: str | None = None,
) -> MasterSnapshot:
    """Read and snapshot one registry-approved master without modifying it."""
    registry = approved_master_registry(repo_root)
    master = registry.get(domain)
    if master is None:
        raise MasterLoadError(
            MasterErrorCode.MASTER_NOT_FOUND, f"Domain is not registered: {domain}"
        )
    path = _document_type_path(master, document_type)
    if not path.is_file():
        raise MasterLoadError(
            MasterErrorCode.MASTER_NOT_FOUND, "Master file does not exist", path=path
        )
    actual_hash = _source_hash(path)
    if expected_source_hash is not None and actual_hash != expected_source_hash:
        raise MasterLoadError(
            MasterErrorCode.MASTER_SOURCE_CHANGED,
            "Source hash does not match approved identity",
            path=path,
        )
    try:
        document = Document(path)
    except Exception as error:
        raise MasterLoadError(
            MasterErrorCode.MASTER_INVALID, "DOCX could not be read", path=path
        ) from error

    return snapshot_document(
        document=document,
        domain=domain,
        document_type=document_type,
        source_path=path,
        master_version=master.version,
        source_hash=actual_hash,
    )


def snapshot_document(
    *,
    document: DocumentObject,
    domain: ApprovedMasterDomain,
    document_type: MasterDocumentType,
    source_path: Path,
    master_version: str,
    source_hash: str | None = None,
    replacement_values: Mapping[str, str] | None = None,
) -> MasterSnapshot:
    """Snapshot an already-open DOCX without consulting or mutating the registry."""
    if replacement_values:
        ordered_values = sorted(
            replacement_values.items(), key=lambda item: len(item[1]), reverse=True
        )
        for paragraph in document.paragraphs:
            for name, value in ordered_values:
                token = f"[{name}]"
                for run in paragraph.runs:
                    if value in run.text:
                        run.text = run.text.replace(value, token)
    parts: list[ParagraphSnapshot] = []
    placeholders: list[PlaceholderLocation] = []
    paragraphs = [
        *_iter_body_paragraphs(document),
        *_iter_header_footer_paragraphs(document),
    ]
    for scope, index, paragraph in paragraphs:
        part, found = _paragraph_snapshot(paragraph, scope, index)
        parts.append(part)
        placeholders.extend(found)
    _validate_placeholders(tuple(placeholders), document_type)
    locked_hash = hashlib.sha256(_canonical_locked_payload(parts)).hexdigest()
    return MasterSnapshot(
        domain=domain,
        document_type=document_type,
        source_path=source_path,
        master_version=master_version,
        source_hash=source_hash or _source_hash(source_path),
        locked_content_hash=locked_hash,
        placeholders=tuple(placeholders),
        paragraphs=tuple(parts),
        formatting=_formatting_contract(document, document_type),
    )


def compare_locked_content(
    before: MasterSnapshot, after: MasterSnapshot
) -> LockedContentComparison:
    """Compare snapshots while excluding approved placeholder values."""
    if before.locked_content_hash != after.locked_content_hash:
        return LockedContentComparison(
            status=LockedContentComparisonStatus.LOCKED_CONTENT_CHANGED,
            before_locked_hash=before.locked_content_hash,
            after_locked_hash=after.locked_content_hash,
        )
    before_values = {item.name for item in before.placeholders}
    after_values = {item.name for item in after.placeholders}
    changed = tuple(sorted(before_values | after_values))
    return LockedContentComparison(
        status=(
            LockedContentComparisonStatus.APPROVED_PLACEHOLDER_CHANGE
            if before.source_hash != after.source_hash
            else LockedContentComparisonStatus.UNCHANGED
        ),
        before_locked_hash=before.locked_content_hash,
        after_locked_hash=after.locked_content_hash,
        changed_placeholders=changed,
    )


__all__ = [
    "LockedContentComparison",
    "LockedContentComparisonStatus",
    "MasterDocumentType",
    "MasterErrorCode",
    "MasterFormattingContract",
    "MasterLoadError",
    "MasterSnapshot",
    "ParagraphSnapshot",
    "PlaceholderLocation",
    "RunSnapshot",
    "TabStopSnapshot",
    "compare_locked_content",
    "load_approved_master",
    "snapshot_document",
]
