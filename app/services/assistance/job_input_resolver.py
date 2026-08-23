"""Normalize database, URL, and local job inputs into JobSnapshot models."""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import ClassVar
from uuid import UUID

import httpx
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Job
from app.services.assistance.job_analysis import (
    JobSnapshot,
    extract_job_requirements,
)


class JobInputError(ValueError):
    """Raised when an external job input cannot be normalized safely."""


_GENERIC_LANDING_PAGE_TITLES = frozenset(
    {
        "careers",
        "jobs",
        "open positions",
        "current openings",
        "job openings",
        "join us",
        "join our team",
        "we're hiring",
        "were hiring",
        "vacancies",
        "work with us",
    }
)
_JOB_TITLE_HEADING_RE = re.compile(
    r"\b(?:developer|engineer|manager|designer|analyst|specialist|coordinator|"
    r"lead|architect|consultant|intern|director|officer|administrator|"
    r"representative|scientist|assistant|technician|associate)\b",
    re.IGNORECASE,
)
_COMPANY_TEMPLATE_PATTERNS: tuple[str, ...] = (
    r"\bjoin our team at ([A-Z][\w&.,'\u2019-]*(?:\s+[A-Z][\w&.,'\u2019-]*){0,3}) as\b",
    r"\u00a9\s*\d{4}\s+([A-Z][\w&.,'\u2019-]*(?:\s+[A-Z][\w&.,'\u2019-]*){0,3}?)\.?"
    r"\s*All rights reserved",
)


def _looks_like_generic_landing_page_title(text: str) -> bool:
    normalized = " ".join(text.strip().lower().split()).rstrip("!.:")
    return normalized in _GENERIC_LANDING_PAGE_TITLES


def _sections_from_flat_parts(
    parts: list[str],
    heading_boundaries: list[tuple[int, str]],
) -> list[tuple[str, list[str]]]:
    """Split the flat visible-text stream into (heading, body) sections.

    Unlike the Markdown structure blocks, this includes visible text carried
    by non-paragraph markup (for example `<div>`/`<span>` tag content), which
    many component-based career pages use for tech-stack tags and bullets.
    """
    sections: list[tuple[str, list[str]]] = []
    for position, (start_index, heading_text) in enumerate(heading_boundaries):
        end_index = (
            heading_boundaries[position + 1][0]
            if position + 1 < len(heading_boundaries)
            else len(parts)
        )
        sections.append((heading_text, parts[start_index:end_index]))
    return sections


def _detect_embedded_job_listing(
    parts: list[str],
    heading_boundaries: list[tuple[int, str]],
    page_title: str,
) -> tuple[str, str] | None:
    """Find a job listing embedded in a generic careers/jobs landing page."""
    if not _looks_like_generic_landing_page_title(page_title):
        return None
    sections = _sections_from_flat_parts(parts, heading_boundaries)
    for index, (heading, body) in enumerate(sections):
        if heading == page_title or not _JOB_TITLE_HEADING_RE.search(heading):
            continue
        collected: list[str] = list(body)
        for next_heading, next_body in sections[index + 1 :]:
            if _JOB_TITLE_HEADING_RE.search(next_heading):
                break
            collected.append(next_heading)
            collected.extend(next_body)
        body_text = " ".join(collected).strip()
        if len(body_text.split()) < 15:
            continue
        return heading, "\n".join([heading, *collected]).strip()
    return None


def _infer_company_from_generic_patterns(text: str) -> str | None:
    """Infer an employer name from common, company-agnostic template phrasing."""
    for pattern in _COMPANY_TEMPLATE_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            candidate = match.group(1).strip(" .,'\u2019")
            if candidate:
                return candidate
    return None


class _VisibleTextParser(HTMLParser):
    """Collect visible text and preserve available heading/list structure."""

    _IGNORED_TAGS: ClassVar[set[str]] = {
        "script",
        "style",
        "noscript",
        "svg",
    }
    _HEADING_TAGS: ClassVar[set[str]] = {"h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.title_parts: list[str] = []
        self.heading_parts: list[str] = []
        self.company_parts: list[str] = []
        self.structure_blocks: list[str] = []
        self.heading_boundaries: list[tuple[int, str]] = []
        self._ignored_depth = 0
        self._title_depth = 0
        self._heading_depth = 0
        self._list_markers: list[str] = []
        self._current_heading: list[str] = []
        self._current_paragraph: list[str] = []
        self._current_list_items: list[list[str]] = []
        self._current_list_markers: list[str] = []
        self._paragraph_emphasis: list[str] = []
        self._paragraph_body: list[str] = []
        self._strong_depth = 0
        self._paragraph_has_plain_text = False
        self._paragraph_break_after_emphasis = False
        self._in_paragraph = False
        self._anchor_text: list[str] = []
        self._anchor_attrs: dict[str, str] = {}

    def _flush_current_buffer(self, *, block_type: str) -> None:
        if block_type == "heading":
            heading_text = self._join_visible_text(self._current_heading)
            if heading_text:
                self.structure_blocks.append(f"## {heading_text}")
                self.heading_boundaries.append((len(self.parts), heading_text))
            self._current_heading.clear()
        elif block_type == "paragraph":
            paragraph_text = self._join_visible_text(self._current_paragraph)
            if paragraph_text:
                if self._paragraph_break_after_emphasis:
                    self.structure_blocks.append(
                        f"## {self._join_visible_text(self._paragraph_emphasis)}"
                    )
                    body = self._join_visible_text(self._paragraph_body)
                    if body:
                        self.structure_blocks.append(body)
                elif self._paragraph_emphasis and not self._paragraph_has_plain_text:
                    self.structure_blocks.append(
                        f"## {self._join_visible_text(self._paragraph_emphasis)}"
                    )
                else:
                    self.structure_blocks.append(paragraph_text)
            self._current_paragraph.clear()
            self._paragraph_emphasis.clear()
            self._paragraph_body.clear()
            self._paragraph_has_plain_text = False
            self._paragraph_break_after_emphasis = False
        elif block_type == "list_item":
            list_item_text = self._join_visible_text(self._current_list_items.pop())
            if list_item_text:
                marker = self._current_list_markers.pop()
                self.structure_blocks.append(f"{marker} {list_item_text}")

    def _flush_completed_emphasized_section(self) -> None:
        heading = self._join_visible_text(self._paragraph_emphasis)
        body = self._join_visible_text(self._paragraph_body)
        if heading:
            self.structure_blocks.append(f"## {heading}")
        if body:
            self.structure_blocks.append(body)
        self._current_paragraph.clear()
        self._paragraph_emphasis.clear()
        self._paragraph_body.clear()
        self._paragraph_has_plain_text = False
        self._paragraph_break_after_emphasis = False

    @staticmethod
    def _join_visible_text(parts: list[str]) -> str:
        text = re.sub(r"\s+([,.;:!?])", r"\1", " ".join(parts)).strip()
        return re.sub(r"([([{])\s+", r"\1", text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized = tag.lower()
        if normalized in self._IGNORED_TAGS:
            self._ignored_depth += 1
        elif normalized == "title":
            self._title_depth += 1
        elif normalized == "a":
            self._anchor_text = []
            self._anchor_attrs = {
                key.lower(): value.strip()
                for key, value in attrs
                if value and key.lower() in {"alt", "title"}
            }
        elif normalized in self._HEADING_TAGS:
            self._heading_depth += 1
            self._current_heading = []
        elif normalized == "p":
            self._in_paragraph = True
            self._current_paragraph = []
        elif normalized == "strong" or normalized == "b":
            if (
                self._in_paragraph
                and not self._strong_depth
                and self._paragraph_break_after_emphasis
                and self._paragraph_body
            ):
                self._flush_completed_emphasized_section()
            self._strong_depth += 1
        elif (
            normalized == "br"
            and self._paragraph_emphasis
            and not self._paragraph_has_plain_text
        ):
            self._paragraph_break_after_emphasis = True
        elif normalized == "li":
            marker = (
                "1." if self._list_markers and self._list_markers[-1] == "ol" else "-"
            )
            self._current_list_items.append([])
            self._current_list_markers.append(marker)
        elif normalized in {"ul", "ol"}:
            self._list_markers.append(normalized)

    def handle_endtag(self, tag: str) -> None:
        normalized = tag.lower()
        if normalized in self._IGNORED_TAGS and self._ignored_depth:
            self._ignored_depth -= 1
        elif normalized == "title" and self._title_depth:
            self._title_depth -= 1
        elif normalized == "a" and self._anchor_text:
            anchor_text = self._join_visible_text(self._anchor_text)
            anchor_metadata = " ".join(self._anchor_attrs.values())
            if anchor_text and anchor_text.casefold() in anchor_metadata.casefold():
                self.company_parts.append(anchor_text)
        elif normalized in self._HEADING_TAGS and self._heading_depth:
            self._flush_current_buffer(block_type="heading")
            if self._heading_depth:
                self._heading_depth -= 1
        elif normalized == "p":
            self._flush_current_buffer(block_type="paragraph")
            self._in_paragraph = False
        elif normalized == "strong" or normalized == "b":
            if self._strong_depth:
                self._strong_depth -= 1
        elif normalized == "li" and self._current_list_items:
            self._flush_current_buffer(block_type="list_item")
        elif normalized in {"ul", "ol"} and self._list_markers:
            self._list_markers.pop()

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text or self._ignored_depth:
            return
        self.parts.append(text)
        if self._anchor_attrs:
            self._anchor_text.append(text)
        if self._title_depth:
            self.title_parts.append(text)
        if self._heading_depth:
            self.heading_parts.append(text)
            self._current_heading.append(text)
        if self._in_paragraph:
            self._current_paragraph.append(text)
            if self._strong_depth:
                self._paragraph_emphasis.append(text)
            else:
                self._paragraph_has_plain_text = True
                if self._paragraph_break_after_emphasis:
                    self._paragraph_body.append(text)
        if self._current_list_items:
            self._current_list_items[-1].append(text)

    def to_markdown(self) -> str:
        if not self.structure_blocks:
            return "\n".join(self.parts)
        return "\n\n".join(self.structure_blocks).strip()


class JobInputResolver:
    """Resolve supported user inputs without changing document generation."""

    def from_description_text(
        self,
        raw_text: str,
        *,
        source: str = "local_text",
        job_url: str | None = None,
        company: str | None = None,
        job_title: str | None = None,
    ) -> JobSnapshot:
        description = raw_text.strip()
        if not description:
            raise JobInputError("The job description is empty.")

        parsed_fields = self._parse_fields(description)
        first_non_label = next(
            (
                line.strip()
                for line in description.splitlines()
                if line.strip() and ":" not in line
            ),
            "Local Role",
        )
        title = (
            job_title
            or parsed_fields.get("role")
            or parsed_fields.get("title")
            or first_non_label
        )
        company_name = (
            company
            or parsed_fields.get("company")
            or parsed_fields.get("organization")
            or "Local Company"
        )
        resolved_url = (
            job_url
            or parsed_fields.get("job url")
            or f"file://{Path(source).as_posix()}"
        )
        stable_key = f"{source}\n{title}\n{company_name}".encode()
        identifier = f"input-{hashlib.sha256(stable_key).hexdigest()[:16]}"
        snapshot = JobSnapshot(
            id=identifier,
            company=company_name,
            job_title=title,
            source=source,
            job_url=resolved_url,
            original_url=job_url or parsed_fields.get("job url") or resolved_url,
            location=parsed_fields.get("location") or parsed_fields.get("city"),
            employment_type=(
                parsed_fields.get("employment type")
                or parsed_fields.get("employment_type")
                or "Full-time"
            ),
            original_description=description,
            requirements=extract_job_requirements(description),
        )
        object.__setattr__(snapshot, "_structured_vacancy_markdown", description)
        return snapshot

    def from_description_file(
        self,
        path: str | Path,
        *,
        company: str | None = None,
        job_title: str | None = None,
    ) -> JobSnapshot:
        file_path = Path(path)
        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise JobInputError(
                f"Could not read job description file: {file_path}"
            ) from exc
        return self.from_description_text(
            raw_text,
            source="local_file",
            company=company,
            job_title=job_title,
            job_url=None,
        )

    async def from_database_job(
        self,
        job_id: str | UUID,
        *,
        session: AsyncSession,
        company: str | None = None,
        job_title: str | None = None,
    ) -> JobSnapshot:
        try:
            parsed_id = UUID(str(job_id))
        except ValueError as exc:
            raise JobInputError(f"Invalid database job ID: {job_id}") from exc

        job = await session.scalar(sa.select(Job).where(Job.id == parsed_id))
        if job is None:
            raise JobInputError(f"No database job found for ID: {job_id}")
        if not job.description or not job.description.strip():
            raise JobInputError(
                "The database job has no usable description. "
                "Provide a local full-description file instead."
            )
        if not job.title or not job.title.strip():
            raise JobInputError(
                "The database job has no usable title. "
                "Provide --job-title or a local full-description file instead."
            )
        if job.company is None and not company:
            raise JobInputError("The database job has no company. Provide --company.")

        return self._snapshot_from_job(
            job,
            company=company,
            job_title=job_title,
        )

    async def _find_job_by_url(
        self,
        url: str,
        *,
        session: AsyncSession,
    ) -> Job | None:
        return await session.scalar(sa.select(Job).where(Job.job_url == url))

    def _snapshot_from_job(
        self,
        job: Job,
        *,
        company: str | None = None,
        job_title: str | None = None,
    ) -> JobSnapshot:
        if not job.description or not job.description.strip():
            raise JobInputError(
                "The matching database job has no usable description. "
                "Provide a local full-description file instead."
            )
        if not job.title or not job.title.strip():
            raise JobInputError(
                "The matching database job has no usable title. "
                "Provide --job-title or a local full-description file instead."
            )
        company_name = company or (job.company.name if job.company else None)
        if not company_name:
            raise JobInputError(
                "The matching database job has no company. Provide --company."
            )

        snapshot = self.from_description_text(
            job.description,
            source=job.source.name if job.source is not None else "database",
            job_url=job.job_url,
            company=company_name,
            job_title=job_title or job.title,
        )
        return snapshot.model_copy(
            update={
                "id": str(job.id),
                "location": job.location,
                "employment_type": (
                    getattr(job.employment_type, "value", job.employment_type)
                    if job.employment_type is not None
                    else None
                ),
            }
        )

    async def from_url(
        self,
        url: str,
        *,
        session: AsyncSession | None = None,
        company: str | None = None,
        job_title: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> JobSnapshot:
        normalized_url = url.strip()
        if not normalized_url.startswith(("http://", "https://")):
            raise JobInputError("URL input must use http:// or https://.")

        if session is not None:
            database_job = await self._find_job_by_url(
                normalized_url,
                session=session,
            )
            database_snapshot = (
                self._snapshot_from_job(
                    database_job,
                    company=company,
                    job_title=job_title,
                )
                if database_job is not None
                else None
            )
        else:
            database_job = None
            database_snapshot = None

        async def fetch(http_client: httpx.AsyncClient) -> str:
            try:
                response = await http_client.get(
                    normalized_url,
                    follow_redirects=True,
                    headers={"User-Agent": "AI-Career-Agent"},
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise JobInputError(
                    "Could not fetch the job URL. Provide a local full-description "
                    "file instead."
                ) from exc
            content_type = response.headers.get("content-type", "")
            if (
                content_type
                and "html" not in content_type
                and "text/" not in content_type
            ):
                raise JobInputError(
                    "The job URL did not return HTML text. Provide a local "
                    "full-description file instead."
                )
            return response.text

        if client is None:
            async with httpx.AsyncClient(timeout=20) as http_client:
                html_text = await fetch(http_client)
        else:
            html_text = await fetch(client)

        parser = _VisibleTextParser()
        parser.feed(html_text)
        description = "\n".join(parser.parts).strip()
        title = job_title or (parser.heading_parts[0] if parser.heading_parts else "")
        if not title and parser.title_parts:
            title = parser.title_parts[0]
        embedded_listing = (
            _detect_embedded_job_listing(parser.parts, parser.heading_boundaries, title)
            if job_title is None
            else None
        )
        if embedded_listing is not None:
            title = embedded_listing[0]
        if not description or not title:
            raise JobInputError(
                "Could not reliably extract a job title and description from the URL. "
                "Provide a local full-description file instead."
            )
        if database_snapshot is not None:
            snapshot = database_snapshot
        else:
            extracted_company = (
                parser.company_parts[0]
                if parser.company_parts
                else (
                    _infer_company_from_generic_patterns(description)
                    or "External Company"
                )
            )
            snapshot = self.from_description_text(
                description,
                source="url",
                job_url=normalized_url,
                company=company or extracted_company,
                job_title=title,
            )
            if embedded_listing is not None:
                snapshot = snapshot.model_copy(
                    update={
                        "requirements": extract_job_requirements(embedded_listing[1])
                    }
                )
        object.__setattr__(
            snapshot,
            "_structured_vacancy_markdown",
            parser.to_markdown(),
        )
        return snapshot

    @staticmethod
    def _parse_fields(raw_text: str) -> dict[str, str]:
        parsed: dict[str, str] = {}
        for raw_line in raw_text.splitlines():
            line = raw_line.strip()
            if not line or ":" not in line:
                continue
            key, value = line.split(":", 1)
            label = key.strip().lower()
            cleaned = value.strip()
            if label and cleaned:
                parsed[label] = cleaned
        return parsed
