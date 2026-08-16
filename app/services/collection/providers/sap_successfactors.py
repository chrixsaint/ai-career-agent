"""SAP SuccessFactors classic public careers page collector implementation."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from html import unescape
from typing import TypeAlias
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.services.collection.base import BaseCollector
from app.services.collection.constants import DEFAULT_HTTP_TIMEOUT_SECONDS
from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import (
    EmploymentType,
    RawJobCapture,
    RawJobSource,
    SourceType,
)

RawRecord: TypeAlias = dict[str, object]

_JOB_LINK_PATTERN = re.compile(
    r"<a(?P<attrs>[^>]*)>(?P<title>.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_HREF_PATTERN = re.compile(r'href="(?P<value>[^"]+)"', re.IGNORECASE)
_ROW_PATTERN = re.compile(
    r'<tr class="data-row">(?P<row>.*?)</tr>',
    re.IGNORECASE | re.DOTALL,
)
_LOCATION_PATTERN = re.compile(
    r'<span class="jobLocation">\s*(?P<value>.*?)\s*</span>',
    re.IGNORECASE | re.DOTALL,
)
_SHIFT_TYPE_PATTERN = re.compile(
    r'<span class="jobShifttype">\s*(?P<value>.*?)\s*</span>',
    re.IGNORECASE | re.DOTALL,
)
_SCHEMA_ADDRESS_PATTERN = re.compile(
    r'itemprop="streetAddress" content="(?P<value>[^"]+)"',
    re.IGNORECASE,
)
_SCHEMA_DATE_PATTERN = re.compile(
    r'itemprop="datePosted" content="(?P<value>[^"]+)"',
    re.IGNORECASE,
)
_DESCRIPTION_PATTERN = re.compile(
    r'itemprop="description"[^>]*>\s*<span class="jobdescription">'
    r"(?P<value>.*?)</span>",
    re.IGNORECASE | re.DOTALL,
)
_JOB_LOCATION_BLOCK_PATTERN = re.compile(
    r'<p[^>]*class="job-location[^>]*">(?P<value>.*?)</p>',
    re.IGNORECASE | re.DOTALL,
)
_TAGGED_LINE_PATTERN = re.compile(
    r"<strong>\s*(?P<label>[^<:]+):\s*</strong>\s*(?P<value>.*?)\s*(?:<br\s*/?>|</p>)",
    re.IGNORECASE | re.DOTALL,
)
_TOKEN_VALUE_PATTERN = re.compile(
    r'<span class="joblayouttoken-label">\s*(?P<label>[^<]+?)\s*</span>\s*'
    r"</div>\s*</div>\s*</div>\s*</div>\s*"
    r'<div class="joblayouttoken[^>]*>.*?data-careersite-propertyid="[^"]+"[^>]*>'
    r"(?P<value>.*?)</span>",
    re.IGNORECASE | re.DOTALL,
)
_REFERENCE_PATTERN = re.compile(
    r"R[ée]f[ée]rence\s*[:\u00a0 ]+([A-Za-z0-9-]+)",
    re.IGNORECASE,
)
_REQUISITION_PATTERN = re.compile(
    r"Requisition ID:\s*([A-Za-z0-9-]+)",
    re.IGNORECASE,
)
_SEGMENT_PATTERN = re.compile(
    r"(?:Job Segment|Segment de l[’\']offre d’emploi):\s*</strong>\s*"
    r"(?P<value>.*?)\s*</span>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_STRIP_PATTERN = re.compile(r"<[^>]+>")
_WHITESPACE_PATTERN = re.compile(r"\s+")


class SAPSuccessFactorsCollector(BaseCollector[list[RawRecord]]):
    """Collect jobs from classic SuccessFactors public search and detail pages."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        company_name: str,
        careers_url: str,
        search_url: str,
        page_size: int,
        max_pages: int = 2,
    ) -> None:
        super().__init__()
        timeout_seconds = (
            settings.collection_http_timeout_seconds
            if settings is not None
            else DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        self._client = client
        self._timeout_seconds = timeout_seconds
        self.company_name = company_name.strip()
        self.careers_url = careers_url.strip().rstrip("/")
        self.search_url = search_url.strip()
        self.page_size = page_size
        self.max_pages = max_pages

    @property
    def source_name(self) -> str:
        return "sap_successfactors"

    @property
    def source_type(self) -> str:
        return SourceType.CAREER_PAGE.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        jobs: list[RawRecord] = []
        seen_urls: set[str] = set()

        for page_index in range(self.max_pages):
            start_row = page_index * self.page_size
            page_url = self._page_url(start_row)
            self.logger.info(
                "Requesting jobs from source=%s company=%s page=%s",
                self.source_name,
                self.company_name,
                page_url,
            )
            html = await self._request_text(page_url)
            page_jobs = self._parse_search_page(html)

            if not page_jobs and "searchresults" not in html:
                raise CollectionResponseError(
                    "SuccessFactors search page did not contain expected results markup"
                )

            new_jobs = 0
            for page_job in page_jobs:
                job_url = str(page_job["job_url"])
                if job_url in seen_urls:
                    continue
                seen_urls.add(job_url)
                detail_html = await self._request_text(job_url)
                jobs.append(
                    {
                        **page_job,
                        "detail_html": detail_html,
                    }
                )
                new_jobs += 1

            if new_jobs < self.page_size:
                break

        self.logger.info(
            "Received %d raw jobs from source=%s company=%s",
            len(jobs),
            self.source_name,
            self.company_name,
        )
        return jobs

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        normalized: list[RawJobCapture] = []
        source = RawJobSource(
            name=self.source_name,
            type=SourceType.CAREER_PAGE,
            base_url=self.careers_url,
            collected_at=datetime.now(timezone.utc),
        )

        for item in raw_data:
            title = self._clean_text(str(item.get("title") or ""))
            job_url = str(item.get("job_url") or "").strip()
            detail_html = str(item.get("detail_html") or "")

            if not title or not job_url or not detail_html:
                self.logger.warning(
                    (
                        "Skipping incomplete SuccessFactors record from "
                        "source=%s company=%s"
                    ),
                    self.source_name,
                    self.company_name,
                )
                continue

            provider_job_id = self._provider_job_id(detail_html, job_url)
            description = self._description(detail_html)
            location = self._location(detail_html) or self._clean_text(
                str(item.get("search_location") or "")
            )
            employment_text = self._employment_text(detail_html) or self._clean_text(
                str(item.get("search_employment_text") or "")
            )
            tags = self._tags(detail_html)

            try:
                normalized.append(
                    RawJobCapture(
                        source=RawJobSource(
                            name=source.name,
                            type=source.type,
                            provider_job_id=provider_job_id,
                            base_url=source.base_url,
                            collected_at=source.collected_at,
                        ),
                        title=title,
                        company_name=self.company_name,
                        job_url=job_url,
                        location=location or None,
                        description=description,
                        employment_type=self._employment_type(employment_text),
                        experience_level=None,
                        remote_status=self._remote_status(detail_html, location),
                        salary_text=None,
                        date_posted=self._date_posted(detail_html),
                        tags=tags,
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid SuccessFactors record from source=%s company=%s",
                    self.source_name,
                    self.company_name,
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    async def _request_text(self, url: str) -> str:
        async def _send(client: httpx.AsyncClient) -> str:
            try:
                response = await client.get(url, headers={"User-Agent": self.identity})
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise CollectionRequestError(
                    f"HTTP request failed for source '{self.source_name}'"
                ) from exc
            return response.text

        if self._client is not None:
            return await _send(self._client)

        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            return await _send(client)

    def _page_url(self, start_row: int) -> str:
        parts = urlsplit(self.search_url)
        query_pairs = [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key != "startrow"
        ]
        if start_row > 0:
            query_pairs.append(("startrow", str(start_row)))
        query = urlencode(query_pairs)
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, query, parts.fragment)
        )

    def _parse_search_page(self, html: str) -> list[RawRecord]:
        rows = _ROW_PATTERN.findall(html)
        if not rows:
            return []

        jobs: list[RawRecord] = []
        seen_urls: set[str] = set()

        for row_html in rows:
            link_match = _JOB_LINK_PATTERN.search(row_html)
            if link_match is None:
                continue

            attrs = link_match.group("attrs")
            if "jobTitle-link" not in attrs:
                continue

            href_match = _HREF_PATTERN.search(attrs)
            if href_match is None:
                continue

            href = unescape(href_match.group("value").strip())
            job_url = urljoin(self.careers_url + "/", href)
            if job_url in seen_urls:
                continue

            seen_urls.add(job_url)
            jobs.append(
                {
                    "title": self._clean_text(link_match.group("title")),
                    "job_url": job_url,
                    "search_location": self._match_text(_LOCATION_PATTERN, row_html),
                    "search_employment_text": self._match_text(
                        _SHIFT_TYPE_PATTERN,
                        row_html,
                    ),
                }
            )

        return jobs

    def _provider_job_id(self, detail_html: str, job_url: str) -> str | None:
        for pattern in (_REQUISITION_PATTERN, _REFERENCE_PATTERN):
            match = pattern.search(detail_html)
            if match is not None:
                return self._clean_text(match.group(1)) or None

        tail = job_url.rstrip("/").rsplit("/", 1)[-1]
        cleaned = self._clean_text(tail)
        return cleaned or None

    def _description(self, detail_html: str) -> str | None:
        match = _DESCRIPTION_PATTERN.search(detail_html)
        if match is None:
            return None
        value = self._clean_text(self._strip_tags(match.group("value")))
        return value or None

    def _location(self, detail_html: str) -> str | None:
        match = _SCHEMA_ADDRESS_PATTERN.search(detail_html)
        if match is not None:
            value = self._clean_text(match.group("value"))
            if value:
                return value

        match = _JOB_LOCATION_BLOCK_PATTERN.search(detail_html)
        if match is not None:
            value = self._clean_text(self._strip_tags(match.group("value")))
            if value:
                return value

        return None

    def _employment_text(self, detail_html: str) -> str | None:
        token_value = self._token_value(detail_html, "Employment Type:")
        if token_value:
            return token_value
        token_value = self._token_value(detail_html, "Type:")
        if token_value:
            return token_value
        return None

    def _employment_type(self, value: str | None) -> EmploymentType | None:
        if value is None:
            return None

        normalized = value.casefold()
        if "intern" in normalized or "stage" in normalized:
            return EmploymentType.INTERNSHIP
        if "part" in normalized:
            return EmploymentType.PART_TIME
        if any(token in normalized for token in ("contract", "fixed", "cdd")):
            return EmploymentType.CONTRACT
        if any(
            token in normalized
            for token in (
                "full time",
                "full-time",
                "indéterminée",
                "indeterminee",
                "cdi",
                "regular",
            )
        ):
            return EmploymentType.FULL_TIME
        return EmploymentType.OTHER if normalized else None

    def _remote_status(self, detail_html: str, location: str | None) -> bool | None:
        haystack = f"{detail_html}\n{location or ''}".casefold()
        if "remote" in haystack and "hybrid" not in haystack:
            return True
        if "hybrid" in haystack or location:
            return False
        return None

    def _date_posted(self, detail_html: str) -> datetime | None:
        token_value = self._token_value(detail_html, "Posted Date:")
        if token_value:
            for fmt in ("%b %d, %Y", "%d %b %Y", "%d %B %Y"):
                try:
                    parsed = datetime.strptime(token_value, fmt)
                    return parsed.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue

        match = _SCHEMA_DATE_PATTERN.search(detail_html)
        if match is None:
            return None

        value = self._clean_text(match.group("value"))
        for fmt in ("%a %b %d %H:%M:%S UTC %Y", "%Y-%m-%dT%H:%M:%S%z"):
            try:
                parsed = datetime.strptime(value, fmt)
                if parsed.tzinfo is None:
                    return parsed.replace(tzinfo=timezone.utc)
                return parsed.astimezone(timezone.utc)
            except ValueError:
                continue
        return None

    def _tags(self, detail_html: str) -> list[str]:
        tags: list[str] = []
        for label in ("Work Area:", "Career Status:"):
            value = self._token_value(detail_html, label)
            if value and value not in tags:
                tags.append(value)

        segment_match = _SEGMENT_PATTERN.search(detail_html)
        if segment_match is not None:
            value = self._clean_text(self._strip_tags(segment_match.group("value")))
            if value and value not in tags:
                tags.append(value)

        return tags

    def _token_value(self, detail_html: str, label: str) -> str | None:
        simplified_label = self._normalize_spaces(label)
        for match in _TOKEN_VALUE_PATTERN.finditer(detail_html):
            candidate_label = self._normalize_spaces(
                self._strip_tags(match.group("label"))
            )
            if candidate_label != simplified_label:
                continue
            value = self._clean_text(self._strip_tags(match.group("value")))
            if value:
                return value
        return None

    @staticmethod
    def _strip_tags(value: str) -> str:
        text = _TAG_STRIP_PATTERN.sub(" ", value)
        return unescape(text)

    @staticmethod
    def _normalize_spaces(value: str) -> str:
        cleaned = unescape(value.replace("\xa0", " "))
        return _WHITESPACE_PATTERN.sub(" ", cleaned).strip()

    @classmethod
    def _clean_text(cls, value: str) -> str:
        return cls._normalize_spaces(value)

    @classmethod
    def _match_text(cls, pattern: re.Pattern[str], value: str) -> str:
        match = pattern.search(value)
        if match is None:
            return ""
        return cls._clean_text(cls._strip_tags(match.group("value")))
