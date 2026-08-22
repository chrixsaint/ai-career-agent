"""Workday ATS collector implementation for public career pages."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import TypeAlias
from urllib.parse import urlparse

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.services.collection.collectors.api import APICollector
from app.services.collection.constants import DEFAULT_HTTP_TIMEOUT_SECONDS
from app.services.collection.exceptions import CollectionResponseError
from app.services.collection.models import RawJobCapture, RawJobSource, SourceType

RawRecord: TypeAlias = dict[str, object]


class WorkdayCollector(APICollector[list[RawRecord]]):
    """Collect jobs from a Workday CXS endpoint and normalize output."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        company_name: str,
        tenant: str,
        site: str,
        base_url: str,
        applied_facets: dict[str, list[str]] | None = None,
        page_size: int = 20,
        max_pages: int = 5,
        search_text: str = "",
    ) -> None:
        timeout_seconds = (
            settings.collection_http_timeout_seconds
            if settings is not None
            else DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)

        self.company_name = company_name.strip()
        self.tenant = tenant.strip()
        self.site = site.strip().strip("/")
        self.base_url = base_url.strip().rstrip("/")
        self.applied_facets = applied_facets or {}
        self.page_size = page_size
        self.max_pages = max_pages
        self.search_text = search_text
        self._host = self._derive_host(self.base_url)

    @property
    def source_name(self) -> str:
        return "workday"

    @property
    def source_type(self) -> str:
        return SourceType.CAREER_PAGE.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        endpoint = self._build_endpoint()
        self.logger.info(
            "Requesting jobs from source=%s tenant=%s site=%s company=%s",
            self.source_name,
            self.tenant,
            self.site,
            self.company_name,
        )

        postings: list[RawRecord] = []
        offset = 0

        for _ in range(self.max_pages):
            payload: dict[str, object] = {
                "limit": self.page_size,
                "offset": offset,
                "searchText": self.search_text,
            }
            if self.applied_facets:
                payload["appliedFacets"] = self.applied_facets

            data = await self.request_json("POST", endpoint, json=payload)
            if not isinstance(data, dict):
                raise CollectionResponseError("Workday response must be a JSON object")

            job_postings = data.get("jobPostings")
            if not isinstance(job_postings, list):
                raise CollectionResponseError(
                    "Workday response field 'jobPostings' must be a list"
                )

            page_items = [item for item in job_postings if isinstance(item, dict)]
            postings.extend(page_items)

            if len(page_items) < self.page_size:
                break

            total = data.get("total")
            if isinstance(total, int) and offset + self.page_size >= total:
                break

            offset += self.page_size

        self.logger.info(
            "Received %d raw jobs from source=%s tenant=%s site=%s company=%s",
            len(postings),
            self.source_name,
            self.tenant,
            self.site,
            self.company_name,
        )
        return postings

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        normalized: list[RawJobCapture] = []
        collected_at = self._utc_now()

        for item in raw_data:
            title = str(item.get("title") or "").strip()
            external_path = str(item.get("externalPath") or "").strip()
            job_url = self._job_url(item, external_path)

            if not title or not job_url:
                self.logger.warning(
                    "Skipping incomplete Workday record from source=%s company=%s",
                    self.source_name,
                    self.company_name,
                )
                continue

            try:
                normalized.append(
                    RawJobCapture(
                        source=RawJobSource(
                            name=self.source_name,
                            type=SourceType.CAREER_PAGE,
                            provider_job_id=self._provider_job_id(item, external_path),
                            base_url=self.base_url,
                            collected_at=collected_at,
                        ),
                        title=title,
                        company_name=self.company_name,
                        job_url=job_url,
                        location=self._location(item),
                        description=self._description(item),
                        employment_type=None,
                        experience_level=None,
                        remote_status=None,
                        salary_text=None,
                        date_posted=self._date_posted(item, collected_at),
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid Workday record from source=%s company=%s",
                    self.source_name,
                    self.company_name,
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    def _build_endpoint(self) -> str:
        return f"https://{self._host}/wday/cxs/{self.tenant}/{self.site}/jobs"

    def _human_base(self) -> str:
        return f"https://{self._host}/{self.site}"

    def _job_url(self, item: RawRecord, external_path: str) -> str:
        if external_path:
            return f"{self._human_base()}{external_path}"

        for key in ("jobUrl", "externalUrl", "url"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        return ""

    @staticmethod
    def _derive_host(base_url: str) -> str:
        parsed = urlparse(base_url)
        if not parsed.scheme or not parsed.netloc:
            raise CollectionResponseError("Workday base_url must be an absolute URL")
        return parsed.netloc

    @staticmethod
    def _provider_job_id(item: RawRecord, external_path: str) -> str | None:
        requisition = item.get("bulletFields")
        if isinstance(requisition, list):
            for field in requisition:
                if not isinstance(field, str):
                    continue
                candidate = field.strip()
                if re.fullmatch(r"[A-Za-z]+[-_]?\d+[\dA-Za-z-]*", candidate):
                    return candidate

        if external_path:
            tail = external_path.rstrip("/").split("_")[-1]
            cleaned = tail.strip()
            if cleaned:
                return cleaned

        return None

    @staticmethod
    def _location(item: RawRecord) -> str | None:
        value = item.get("locationsText")
        if isinstance(value, str) and value.strip():
            return value.strip()

        fallback = item.get("location")
        if isinstance(fallback, str) and fallback.strip():
            return fallback.strip()

        return None

    @staticmethod
    def _description(item: RawRecord) -> str | None:
        for key in ("description", "jobDescription"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        bullet_fields = item.get("bulletFields")
        if isinstance(bullet_fields, list):
            lines = [
                str(value).strip()
                for value in bullet_fields
                if isinstance(value, str)
                and value.strip()
                and not re.fullmatch(r"[A-Za-z]+[-_]?\d+[\dA-Za-z-]*", value.strip())
            ]
            substantive_labels = (
                "responsibilities",
                "requirements",
                "qualifications",
                "skills",
                "duties",
                "experience",
            )
            substantive_lines = [
                line
                for line in lines
                if line.casefold().startswith(substantive_labels)
                or len(line.split()) >= 6
            ]
            if substantive_lines:
                return "\n".join(substantive_lines)

        short_description = item.get("shortDescription")
        if isinstance(short_description, str) and short_description.strip():
            return short_description.strip()

        return None

    @classmethod
    def _date_posted(cls, item: RawRecord, now_utc: datetime) -> datetime | None:
        for key in ("postedDate", "postedOnDate"):
            value = item.get(key)
            if not isinstance(value, str) or not value.strip():
                continue

            cleaned = value.strip().replace("Z", "+00:00")
            try:
                parsed = datetime.fromisoformat(cleaned)
            except ValueError:
                continue
            return (
                parsed
                if parsed.tzinfo is not None
                else parsed.replace(tzinfo=timezone.utc)
            )

        posted_on = item.get("postedOn")
        if not isinstance(posted_on, str):
            return None

        normalized = posted_on.strip().casefold()
        if not normalized:
            return None
        if normalized == "posted today":
            return now_utc
        if normalized == "posted yesterday":
            return now_utc - timedelta(days=1)

        days_match = re.search(r"posted\s+(\d+)\+?\s+days?\s+ago", normalized)
        if days_match is not None:
            return now_utc - timedelta(days=int(days_match.group(1)))

        weeks_match = re.search(r"posted\s+(\d+)\+?\s+weeks?\s+ago", normalized)
        if weeks_match is not None:
            return now_utc - timedelta(weeks=int(weeks_match.group(1)))

        return None

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)
