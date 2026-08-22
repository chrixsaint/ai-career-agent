"""Read-only DOCX formatting/structure inspector.

This module is an isolated observation tool. It must never import or invoke
any part of the document-generation, master-mutation, classification, or
validation pipeline, and it must never write to the source DOCX.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from docx.text.run import Run

SCHEMA_VERSION = "1.0"
EMU_PER_POINT = 12700
EMU_PER_INCH = 914400

_HEADING_PATTERN = re.compile(r"^[A-Z][A-Z /&\-]{3,}$")


class DocumentInspectionError(RuntimeError):
    """Raised when the supplied file cannot be safely inspected."""


def _pt(value: object) -> float | None:
    if value is None:
        return None
    try:
        return round(int(value) / EMU_PER_POINT, 2)
    except (TypeError, ValueError):
        return None


def _inches(value: object) -> float | None:
    if value is None:
        return None
    try:
        return round(int(value) / EMU_PER_INCH, 3)
    except (TypeError, ValueError):
        return None


def _enum_name(value: object) -> str | None:
    if value is None:
        return None
    return getattr(value, "name", str(value))


def _require_readable_docx(path: Path) -> Document:
    if not path.exists():
        raise DocumentInspectionError(f"File does not exist: {path}")
    if not path.is_file() or path.suffix.lower() != ".docx":
        raise DocumentInspectionError(f"File is not a .docx document: {path}")
    try:
        return Document(path)
    except Exception as error:
        raise DocumentInspectionError(
            f"DOCX could not be opened (corrupt or unreadable): {path}"
        ) from error


@dataclass
class _Limitation:
    area: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {"area": self.area, "reason": self.reason}


def _inspect_sections(
    document: Document, limitations: list[_Limitation]
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for index, section in enumerate(document.sections):
        different_first = None
        try:
            different_first = bool(section.different_first_page_header_footer)
        except Exception:
            limitations.append(
                _Limitation(
                    f"sections[{index}].different_first_page_header_footer",
                    "Value not exposed by python-docx for this section.",
                )
            )
        sections.append(
            {
                "section_index": index,
                "start_type": _enum_name(section.start_type),
                "orientation": _enum_name(section.orientation),
                "page_width_pt": _pt(section.page_width),
                "page_height_pt": _pt(section.page_height),
                "page_width_in": _inches(section.page_width),
                "page_height_in": _inches(section.page_height),
                "top_margin_pt": _pt(section.top_margin),
                "bottom_margin_pt": _pt(section.bottom_margin),
                "left_margin_pt": _pt(section.left_margin),
                "right_margin_pt": _pt(section.right_margin),
                "header_distance_pt": _pt(section.header_distance),
                "footer_distance_pt": _pt(section.footer_distance),
                "different_first_page_header_footer": different_first,
            }
        )
    return sections


def _run_dict(run: Run, paragraph_index: int, run_index: int) -> dict[str, Any]:
    font = run.font
    color = None
    try:
        if font.color is not None and font.color.rgb is not None:
            color = str(font.color.rgb)
    except Exception:
        color = None
    underline = run.underline
    underline_value = (
        underline if isinstance(underline, bool) else _enum_name(underline)
    )
    return {
        "paragraph_index": paragraph_index,
        "run_index": run_index,
        "text": run.text,
        "font_family": font.name,
        "font_size_pt": _pt(font.size),
        "bold": run.bold,
        "italic": run.italic,
        "underline": underline_value,
        "strike": run.font.strike,
        "all_caps": font.all_caps,
        "small_caps": font.small_caps,
        "highlight": _enum_name(font.highlight_color),
        "font_color": color,
        "character_style": run.style.name if run.style else None,
    }


def _tab_stops(paragraph: Paragraph) -> list[dict[str, Any]]:
    stops = []
    for stop in paragraph.paragraph_format.tab_stops:
        stops.append(
            {
                "position_pt": _pt(stop.position),
                "alignment": _enum_name(stop.alignment),
                "leader": _enum_name(stop.leader),
            }
        )
    return stops


def _numbering_info(paragraph: Paragraph) -> dict[str, Any] | None:
    numbering_properties = paragraph._p.find(qn("w:pPr"))
    if numbering_properties is None:
        return None
    numbering_reference = numbering_properties.find(qn("w:numPr"))
    if numbering_reference is None:
        return None
    numbering_id = numbering_reference.find(qn("w:numId"))
    indent_level = numbering_reference.find(qn("w:ilvl"))
    numbering_id_value = (
        numbering_id.get(qn("w:val")) if numbering_id is not None else None
    )
    indent_level_value = (
        indent_level.get(qn("w:val")) if indent_level is not None else None
    )
    return {
        "numbering_id": numbering_id_value,
        "indent_level": indent_level_value,
    }


def _paragraph_dict(
    paragraph: Paragraph, index: int, section_index: int
) -> dict[str, Any]:
    formatting = paragraph.paragraph_format
    numbering = _numbering_info(paragraph)
    paragraph_properties = formatting.element.pPr
    outline_lvl = (
        paragraph_properties.outlineLvl if paragraph_properties is not None else None
    )
    outline_level = _enum_name(outline_lvl.val) if outline_lvl is not None else None
    return {
        "paragraph_index": index,
        "section_index": section_index,
        "text": paragraph.text,
        "style_name": paragraph.style.name if paragraph.style else None,
        "alignment": _enum_name(formatting.alignment),
        "left_indent_pt": _pt(formatting.left_indent),
        "right_indent_pt": _pt(formatting.right_indent),
        "first_line_indent_pt": _pt(formatting.first_line_indent),
        "space_before_pt": _pt(formatting.space_before),
        "space_after_pt": _pt(formatting.space_after),
        "line_spacing": formatting.line_spacing,
        "line_spacing_rule": _enum_name(formatting.line_spacing_rule),
        "keep_with_next": formatting.keep_with_next,
        "keep_together": formatting.keep_together,
        "page_break_before": formatting.page_break_before,
        "outline_level": outline_level,
        "has_numbering": numbering is not None,
        "numbering_id": numbering["numbering_id"] if numbering else None,
        "numbering_level": numbering["indent_level"] if numbering else None,
    }


def _hyperlinks_in_paragraph(paragraph: Paragraph, index: int) -> list[dict[str, Any]]:
    hyperlinks: list[dict[str, Any]] = []
    part = paragraph.part
    for element in paragraph._p.findall(qn("w:hyperlink")):
        relationship_id = element.get(qn("r:id"))
        target = None
        if relationship_id:
            try:
                target = part.rels[relationship_id].target_ref
            except Exception:
                target = None
        text = "".join(node.text or "" for node in element.iter(qn("w:t")))
        hyperlinks.append(
            {
                "paragraph_index": index,
                "visible_text": text,
                "target": target,
                "relationship_id": relationship_id,
            }
        )
    return hyperlinks


def _style_dict(style: object) -> dict[str, Any]:
    # Numbering/table/list styles do not expose base_style, font, or paragraph_format.
    base_style = getattr(style, "base_style", None)
    font = getattr(style, "font", None)
    paragraph_format = getattr(style, "paragraph_format", None)
    return {
        "name": style.name,
        "type": _enum_name(style.type),
        "base_style": base_style.name if base_style else None,
        "font_family": getattr(font, "name", None),
        "font_size_pt": _pt(getattr(font, "size", None)),
        "bold": getattr(font, "bold", None),
        "italic": getattr(font, "italic", None),
        "underline": getattr(font, "underline", None),
        "alignment": _enum_name(getattr(paragraph_format, "alignment", None)),
        "space_before_pt": _pt(getattr(paragraph_format, "space_before", None)),
        "space_after_pt": _pt(getattr(paragraph_format, "space_after", None)),
        "line_spacing": getattr(paragraph_format, "line_spacing", None),
        "left_indent_pt": _pt(getattr(paragraph_format, "left_indent", None)),
        "keep_with_next": getattr(paragraph_format, "keep_with_next", None),
        "keep_together": getattr(paragraph_format, "keep_together", None),
    }


def _table_dict(table: Table, index: int) -> dict[str, Any]:
    rows = []
    for row_index, row in enumerate(table.rows):
        cells = []
        for cell_index, cell in enumerate(row.cells):
            cells.append(
                {
                    "cell_index": cell_index,
                    "text": cell.text,
                    "width_pt": _pt(cell.width),
                    "vertical_alignment": _enum_name(cell.vertical_alignment),
                }
            )
        rows.append({"row_index": row_index, "cells": cells})
    return {
        "table_index": index,
        "row_count": len(table.rows),
        "column_count": len(table.columns),
        "alignment": _enum_name(table.alignment),
        "rows": rows,
    }


def _header_footer_dict(
    container: object, kind: str, section_index: int
) -> dict[str, Any]:
    paragraphs = [
        _paragraph_dict(paragraph, index, section_index)
        for index, paragraph in enumerate(container.paragraphs)
        if paragraph.text.strip()
    ]
    return {"kind": kind, "section_index": section_index, "paragraphs": paragraphs}


def _detect_headings(paragraphs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    headings = [
        entry
        for entry in paragraphs
        if entry["text"].strip() and _HEADING_PATTERN.match(entry["text"].strip())
    ]
    observations = []
    for position, heading in enumerate(headings):
        start = heading["paragraph_index"]
        end = (
            headings[position + 1]["paragraph_index"] - 1
            if position + 1 < len(headings)
            else paragraphs[-1]["paragraph_index"]
        )
        observations.append(
            {
                "heading_text": heading["text"].strip(),
                "heading_paragraph_index": start,
                "heading_style": heading["style_name"],
                "start_paragraph": start,
                "end_paragraph": end,
                "paragraph_count": max(end - start, 0),
            }
        )
    return observations


def _detect_repeating_patterns(
    paragraphs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    tabbed_pairs: list[dict[str, Any]] = []
    for index in range(len(paragraphs) - 1):
        current = paragraphs[index]
        following = paragraphs[index + 1]
        if "\t" in current["text"] and "\t" in following["text"]:
            tabbed_pairs.append(
                {
                    "first_paragraph_index": current["paragraph_index"],
                    "second_paragraph_index": following["paragraph_index"],
                }
            )
    patterns = []
    if tabbed_pairs:
        patterns.append(
            {
                "pattern": "repeated_two_line_tabbed_entry",
                "observed_instances": tabbed_pairs,
                "confidence": "observed",
            }
        )
    return patterns


def inspect_document(source_path: Path) -> dict[str, Any]:
    """Read-only DOCX inspection producing a structured specification."""
    document = _require_readable_docx(source_path)
    limitations: list[_Limitation] = []

    sections = _inspect_sections(document, limitations)
    styles = [_style_dict(style) for style in document.styles]

    paragraphs: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    tabs: list[dict[str, Any]] = []
    hyperlinks: list[dict[str, Any]] = []
    for index, paragraph in enumerate(document.paragraphs):
        section_index = 0
        paragraphs.append(_paragraph_dict(paragraph, index, section_index))
        for run_index, run in enumerate(paragraph.runs):
            if run.text:
                runs.append(_run_dict(run, index, run_index))
        stops = _tab_stops(paragraph)
        if stops:
            tabs.append({"paragraph_index": index, "tab_stops": stops})
        hyperlinks.extend(_hyperlinks_in_paragraph(paragraph, index))

    tables = [_table_dict(table, index) for index, table in enumerate(document.tables)]

    headers = []
    footers = []
    for section_index, section in enumerate(document.sections):
        headers.append(_header_footer_dict(section.header, "header", section_index))
        footers.append(_header_footer_dict(section.footer, "footer", section_index))

    structural_observations = _detect_headings(paragraphs)
    repeating_patterns = _detect_repeating_patterns(paragraphs)

    normal_style = None
    if "Normal" in [s.name for s in document.styles]:
        normal_style = document.styles["Normal"]
    limitations.append(
        _Limitation(
            "document.rendered_page_count",
            "Exact rendered page count requires PDF rendering and cannot be "
            "determined from python-docx alone.",
        )
    )

    return {
        "schema_version": SCHEMA_VERSION,
        "source_file": str(source_path),
        "document": {
            "default_font_family": (normal_style.font.name if normal_style else None),
            "default_font_size_pt": (
                _pt(normal_style.font.size) if normal_style else None
            ),
            "default_paragraph_style": (normal_style.name if normal_style else None),
            "docx_declared_page_information": "requires_rendered_pdf_validation",
        },
        "sections": sections,
        "styles": styles,
        "paragraphs": paragraphs,
        "runs": runs,
        "numbering": [
            {
                "paragraph_index": entry["paragraph_index"],
                "numbering_id": entry["numbering_id"],
                "numbering_level": entry["numbering_level"],
            }
            for entry in paragraphs
            if entry["has_numbering"]
        ],
        "tabs": tabs,
        "tables": tables,
        "headers": headers,
        "footers": footers,
        "hyperlinks": hyperlinks,
        "structural_observations": structural_observations,
        "repeating_patterns": repeating_patterns,
        "limitations": [item.as_dict() for item in limitations],
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    separator = " | ".join(["---"] * len(headers))
    lines = ["| " + " | ".join(headers) + " |", "| " + separator + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


def render_markdown_specification(spec: dict[str, Any]) -> str:
    """Render the machine-readable spec into a human-readable Markdown report."""
    lines: list[str] = [
        "# Document Format Inspection",
        "",
        "## Source",
        "",
        f"`{spec['source_file']}`",
        "",
    ]

    lines += ["## Page and Section Settings", ""]
    if spec["sections"]:
        lines.append(
            _markdown_table(
                [
                    "Section",
                    "Width(pt)",
                    "Height(pt)",
                    "Orientation",
                    "Top",
                    "Bottom",
                    "Left",
                    "Right",
                ],
                [
                    [
                        s["section_index"],
                        s["page_width_pt"],
                        s["page_height_pt"],
                        s["orientation"],
                        s["top_margin_pt"],
                        s["bottom_margin_pt"],
                        s["left_margin_pt"],
                        s["right_margin_pt"],
                    ]
                    for s in spec["sections"]
                ],
            )
        )
    lines.append("")

    document_info = spec["document"]
    lines += [
        "## Document Defaults",
        "",
        f"- Default font: {document_info['default_font_family']}",
        f"- Default size: {document_info['default_font_size_pt']} pt",
        f"- Default style: {document_info['default_paragraph_style']}",
        "",
    ]

    lines += ["## Styles", ""]
    used_style_names = {p["style_name"] for p in spec["paragraphs"]}
    used_styles = [s for s in spec["styles"] if s["name"] in used_style_names]
    if used_styles:
        lines.append(
            _markdown_table(
                ["Style", "Type", "Font", "Size", "Bold", "Italic"],
                [
                    [
                        s["name"],
                        s["type"],
                        s["font_family"],
                        s["font_size_pt"],
                        s["bold"],
                        s["italic"],
                    ]
                    for s in used_styles
                ],
            )
        )
    lines.append("")

    lines += ["## Header", ""]
    for header in spec["headers"]:
        for paragraph in header["paragraphs"]:
            lines.append(f"- Section {header['section_index']}: {paragraph['text']}")
    lines.append("")

    lines += ["## Footer", ""]
    for footer in spec["footers"]:
        for paragraph in footer["paragraphs"]:
            lines.append(f"- Section {footer['section_index']}: {paragraph['text']}")
    lines.append("")

    lines += ["## Paragraph Formatting", ""]
    non_empty = [p for p in spec["paragraphs"] if p["text"].strip()]
    lines.append(
        _markdown_table(
            ["Index", "Style", "Alignment", "Text"],
            [
                [p["paragraph_index"], p["style_name"], p["alignment"], p["text"][:80]]
                for p in non_empty
            ],
        )
    )
    lines.append("")

    lines += ["## Run Formatting", ""]
    lines.append(
        _markdown_table(
            ["Paragraph", "Run", "Bold", "Italic", "Font", "Size", "Text"],
            [
                [
                    r["paragraph_index"],
                    r["run_index"],
                    r["bold"],
                    r["italic"],
                    r["font_family"],
                    r["font_size_pt"],
                    r["text"][:60],
                ]
                for r in spec["runs"]
            ],
        )
    )
    lines.append("")

    lines += ["## Bullets and Numbering", ""]
    if spec["numbering"]:
        lines.append(
            _markdown_table(
                ["Paragraph", "NumId", "Level"],
                [
                    [n["paragraph_index"], n["numbering_id"], n["numbering_level"]]
                    for n in spec["numbering"]
                ],
            )
        )
    else:
        lines.append("No numbering definitions observed.")
    lines.append("")

    lines += ["## Tabs", ""]
    if spec["tabs"]:
        for tab in spec["tabs"]:
            lines.append(f"- Paragraph {tab['paragraph_index']}: {tab['tab_stops']}")
    else:
        lines.append("No tab stops observed.")
    lines.append("")

    lines += ["## Tables", ""]
    if spec["tables"]:
        lines.append(f"{len(spec['tables'])} table(s) observed.")
    else:
        lines.append("No tables observed.")
    lines.append("")

    lines += ["## Hyperlinks", ""]
    if spec["hyperlinks"]:
        lines.append(
            _markdown_table(
                ["Paragraph", "Text", "Target"],
                [
                    [h["paragraph_index"], h["visible_text"], h["target"]]
                    for h in spec["hyperlinks"]
                ],
            )
        )
    else:
        lines.append("No hyperlinks observed.")
    lines.append("")

    lines += ["## Structural Observations", ""]
    for observation in spec["structural_observations"]:
        heading_text = observation["heading_text"]
        start = observation["start_paragraph"]
        end = observation["end_paragraph"]
        style = observation["heading_style"]
        lines.append(f"- **{heading_text}** (paragraph {start}-{end}, style {style})")
    lines.append("")

    lines += ["## Repeating Patterns", ""]
    for pattern in spec["repeating_patterns"]:
        instance_count = len(pattern["observed_instances"])
        lines.append(
            f"- {pattern['pattern']} ({instance_count} instance(s), "
            f"confidence: {pattern['confidence']})"
        )
    lines.append("")

    lines += ["## Limitations", ""]
    for limitation in spec["limitations"]:
        lines.append(f"- **{limitation['area']}**: {limitation['reason']}")
    lines.append("")

    return "\n".join(lines)


def write_inspection_report(source_path: Path, output_root: Path) -> dict[str, Path]:
    """Inspect a DOCX and write the JSON/Markdown report; source is untouched."""
    spec = inspect_document(source_path)
    report_dir = output_root / source_path.stem
    report_dir.mkdir(parents=True, exist_ok=True)
    json_path = report_dir / "specification.json"
    markdown_path = report_dir / "specification.md"
    json_path.write_text(json.dumps(spec, indent=2, default=str), encoding="utf-8")
    markdown_path.write_text(render_markdown_specification(spec), encoding="utf-8")
    return {"json": json_path, "markdown": markdown_path}


def compare_documents(reference_path: Path, candidate_path: Path) -> dict[str, Any]:
    """Deterministic structural comparison; no fuzzy or visual similarity matching."""
    reference = inspect_document(reference_path)
    candidate = inspect_document(candidate_path)
    differences: list[dict[str, Any]] = []

    def compare_list(name: str, ref_items: list[Any], cand_items: list[Any]) -> None:
        if len(ref_items) != len(cand_items):
            differences.append(
                {
                    "area": name,
                    "detail": (
                        f"count differs: reference={len(ref_items)} "
                        f"candidate={len(cand_items)}"
                    ),
                }
            )
            return
        pairs = zip(ref_items, cand_items, strict=True)
        for index, (ref_item, cand_item) in enumerate(pairs):
            if ref_item != cand_item:
                differences.append(
                    {
                        "area": name,
                        "index": index,
                        "reference": ref_item,
                        "candidate": cand_item,
                    }
                )

    compare_list("sections", reference["sections"], candidate["sections"])
    compare_list("paragraphs", reference["paragraphs"], candidate["paragraphs"])
    compare_list("runs", reference["runs"], candidate["runs"])
    compare_list("numbering", reference["numbering"], candidate["numbering"])
    compare_list("tabs", reference["tabs"], candidate["tabs"])
    compare_list("tables", reference["tables"], candidate["tables"])
    compare_list("headers", reference["headers"], candidate["headers"])
    compare_list("footers", reference["footers"], candidate["footers"])
    compare_list(
        "structural_observations",
        reference["structural_observations"],
        candidate["structural_observations"],
    )

    return {
        "reference_file": str(reference_path),
        "candidate_file": str(candidate_path),
        "result": "PASS" if not differences else "DIFFERENCES",
        "differences": differences,
    }


__all__ = [
    "DocumentInspectionError",
    "compare_documents",
    "inspect_document",
    "render_markdown_specification",
    "write_inspection_report",
]
