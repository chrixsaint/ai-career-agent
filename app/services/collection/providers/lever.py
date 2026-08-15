"""Lever public postings collector implementation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TypeAlias
from urllib.parse import urlparse

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.services.collection.collectors.api import APICollector
from app.services.collection.constants import DEFAULT_HTTP_TIMEOUT_SECONDS
from app.services.collection.exceptions import CollectionResponseError
from app.services.collection.models import (
    EmploymentType,
    RawJobCapture,
    RawJobSource,
    SourceType,
)

RawRecord: TypeAlias = dict[str, object]

LEVER_POSTINGS_API_BASE = "https://api.lever.co/v0/postings"


class LeverCollector(APICollector[list[RawRecord]]):
    """Collect jobs from Lever public postings endpoints and normalize output."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        site_name: str,
        api_base_url: str = LEVER_POSTINGS_API_BASE,
    ) -> None:
        timeout_seconds = (
            settings.collection_http_timeout_seconds
            if settings is not None
            else DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)
        self.site_name = site_name.strip()
        self.api_base_url = api_base_url.rstrip("/")

    @property
    def source_name(self) -> str:
        return "lever"

    @property
    def source_type(self) -> str:
        return SourceType.PUBLIC_API.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        endpoint = self._build_endpoint()
        self.logger.info(
            "Requesting jobs from source=%s site_name=%s",
            self.source_name,
            self.site_name,
        )

        data = await self.request_json("GET", endpoint, params={"mode": "json"})
        if not isinstance(data, list):
            raise CollectionResponseError("Lever response must be a JSON list")

        jobs = [item for item in data if isinstance(item, dict)]
        self.logger.info(
            "Received %d raw jobs from source=%s site_name=%s",
            len(jobs),
            self.source_name,
            self.site_name,
        )
        return jobs

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        source = RawJobSource(
            name=self.source_name,
            type=SourceType.PUBLIC_API,
            base_url=self._build_endpoint(),
            collected_at=datetime.now(timezone.utc),
        )

        normalized: list[RawJobCapture] = []
        for item in raw_data:
            title = str(item.get("text") or "").strip()
            job_url = str(item.get("hostedUrl") or "").strip()
            company_name = self._company_name(item, job_url)

            if not title or not company_name or not job_url:
                self.logger.warning(
                    "Skipping incomplete Lever record from source=%s site_name=%s",
                    self.source_name,
                    self.site_name,
                )
                continue

            try:
                normalized.append(
                    RawJobCapture(
                        source=RawJobSource(
                            name=source.name,
                            type=source.type,
                            provider_job_id=self._provider_job_id(item),
                            base_url=source.base_url,
                            collected_at=source.collected_at,
                        ),
                        title=title,
                        company_name=company_name,
                        job_url=job_url,
                        location=self._location(item),
                        description=self._description(item),
                        employment_type=self._employment_type(item),
                        experience_level=None,
                        remote_status=self._remote_status(item),
                        salary_text=self._salary_text(item),
                        date_posted=self._date_posted(item),
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid Lever record from source=%s site_name=%s",
                    self.source_name,
                    self.site_name,
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    def _build_endpoint(self) -> str:
        return f"{self.api_base_url}/{self.site_name}"

    @staticmethod
    def _provider_job_id(item: RawRecord) -> str | None:
        value = item.get("id")
        if not isinstance(value, str):
            return None
        cleaned = value.strip()
        return cleaned or None

    def _company_name(self, item: RawRecord, job_url: str) -> str | None:
        # Lever public postings payload does not include an explicit company field.
        # Use hosted URL slug when available, else fall back to configured site_name.
        parsed = urlparse(job_url)
        slug = parsed.path.strip("/").split("/")
        if len(slug) >= 1 and slug[0]:
            return slug[0]

        fallback = self.site_name.strip()
        return fallback or None

    @staticmethod
    def _description(item: RawRecord) -> str | None:
        primary = item.get("descriptionPlain")
        if isinstance(primary, str) and primary.strip():
            base = primary.strip()
        else:
            fallback = item.get("description")
            if isinstance(fallback, str) and fallback.strip():
                base = fallback.strip()
            else:
                base = ""

        list_sections: list[str] = []
        lists = item.get("lists")
        if isinstance(lists, list):
            for block in lists:
                if not isinstance(block, dict):
                    continue
                heading = str(block.get("text") or "").strip()
                content = str(block.get("content") or "").strip()
                if heading and content:
                    list_sections.append(f"{heading}: {content}")
                elif content:
                    list_sections.append(content)

        combined = "\n\n".join(part for part in [base, *list_sections] if part)
        return combined or None

    @staticmethod
    def _location(item: RawRecord) -> str | None:
        categories = item.get("categories")
        if isinstance(categories, dict):
            location = categories.get("location")
            if isinstance(location, str) and location.strip():
                return location.strip()

        workplace = item.get("workplaceType")
        if isinstance(workplace, str) and workplace.strip().lower() == "remote":
            return "Remote"

        return None

    @staticmethod
    def _employment_type(item: RawRecord) -> EmploymentType | None:
        categories = item.get("categories")
        if not isinstance(categories, dict):
            return None

        commitment = categories.get("commitment")
        if not isinstance(commitment, str):
            return None

        normalized = commitment.strip().casefold()
        if "full" in normalized:
            return EmploymentType.FULL_TIME
        if "part" in normalized:
            return EmploymentType.PART_TIME
        if "contract" in normalized:
            return EmploymentType.CONTRACT
        if "intern" in normalized:
            return EmploymentType.INTERNSHIP
        if normalized:
            return EmploymentType.OTHER
        return None

    @staticmethod
    def _remote_status(item: RawRecord) -> bool | None:
        workplace = item.get("workplaceType")
        if not isinstance(workplace, str):
            return None

        normalized = workplace.strip().casefold()
        if normalized == "remote":
            return True
        if normalized in {"on-site", "hybrid"}:
            return False
        if normalized == "unspecified":
            return None
        return None

    @staticmethod
    def _salary_text(item: RawRecord) -> str | None:
        salary_range = item.get("salaryRange")
        if not isinstance(salary_range, dict):
            return None

        min_value = salary_range.get("min")
        max_value = salary_range.get("max")
        currency = salary_range.get("currency")

        parts: list[str] = []
        if min_value is not None:
            parts.append(f"min={min_value}")
        if max_value is not None:
            parts.append(f"max={max_value}")
        if currency is not None:
            parts.append(f"currency={currency}")

        return ", ".join(parts) if parts else str(salary_range)

    @staticmethod
    def _date_posted(item: RawRecord) -> datetime | None:
        value = item.get("createdAt")
        milliseconds: int | None = None

        if isinstance(value, int):
            milliseconds = value
        elif isinstance(value, float):
            milliseconds = int(value)
        elif isinstance(value, str):
            cleaned = value.strip()
            if cleaned and cleaned.isdigit():
                milliseconds = int(cleaned)

        if milliseconds is None:
            return None

        try:
            return datetime.fromtimestamp(milliseconds / 1000, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
