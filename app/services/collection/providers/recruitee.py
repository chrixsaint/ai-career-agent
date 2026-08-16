"""Recruitee public Careers Site API collector implementation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TypeAlias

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


class RecruiteeCollector(APICollector[list[RawRecord]]):
    """Collect jobs from Recruitee public offers endpoints and normalize output."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        company_name: str,
        subdomain: str,
        careers_url: str,
    ) -> None:
        timeout_seconds = (
            settings.collection_http_timeout_seconds
            if settings is not None
            else DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)
        self.company_name = company_name.strip()
        self.subdomain = subdomain.strip().casefold()
        self.careers_url = careers_url.strip().rstrip("/")

    @property
    def source_name(self) -> str:
        return "recruitee"

    @property
    def source_type(self) -> str:
        return SourceType.CAREER_PAGE.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        endpoint = self._build_endpoint()
        self.logger.info(
            "Requesting jobs from source=%s subdomain=%s company=%s",
            self.source_name,
            self.subdomain,
            self.company_name,
        )

        data = await self.request_json("GET", endpoint)
        if not isinstance(data, dict):
            raise CollectionResponseError("Recruitee response must be a JSON object")

        offers = data.get("offers")
        if not isinstance(offers, list):
            raise CollectionResponseError(
                "Recruitee response field 'offers' must be a list"
            )

        jobs = [item for item in offers if isinstance(item, dict)]
        self.logger.info(
            "Received %d raw jobs from source=%s subdomain=%s company=%s",
            len(jobs),
            self.source_name,
            self.subdomain,
            self.company_name,
        )
        return jobs

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        source_base = RawJobSource(
            name=self.source_name,
            type=SourceType.CAREER_PAGE,
            base_url=self.careers_url,
            collected_at=datetime.now(timezone.utc),
        )

        normalized: list[RawJobCapture] = []
        for item in raw_data:
            title = str(item.get("title") or "").strip()
            job_url = self._job_url(item)

            if not title or not job_url:
                self.logger.warning(
                    "Skipping incomplete Recruitee record from source=%s subdomain=%s",
                    self.source_name,
                    self.subdomain,
                )
                continue

            try:
                normalized.append(
                    RawJobCapture(
                        source=RawJobSource(
                            name=source_base.name,
                            type=source_base.type,
                            provider_job_id=self._provider_job_id(item),
                            base_url=source_base.base_url,
                            collected_at=source_base.collected_at,
                        ),
                        title=title,
                        company_name=self.company_name,
                        job_url=job_url,
                        location=self._location(item),
                        description=self._description(item),
                        employment_type=self._employment_type(item),
                        experience_level=None,
                        remote_status=self._remote_status(item),
                        salary_text=None,
                        date_posted=self._date_posted(item),
                        tags=self._tags(item),
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid Recruitee record from source=%s subdomain=%s",
                    self.source_name,
                    self.subdomain,
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    def _build_endpoint(self) -> str:
        return f"https://{self.subdomain}.recruitee.com/api/offers/"

    def _job_url(self, item: RawRecord) -> str:
        careers_url = item.get("careers_url")
        if isinstance(careers_url, str) and careers_url.strip():
            return careers_url.strip()

        slug = item.get("slug")
        if isinstance(slug, str) and slug.strip():
            return f"https://{self.subdomain}.recruitee.com/o/{slug.strip()}"

        return ""

    @staticmethod
    def _provider_job_id(item: RawRecord) -> str | None:
        for key in ("id", "guid"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, int):
                return str(value)
        return None

    @staticmethod
    def _location(item: RawRecord) -> str | None:
        locations = item.get("locations")
        if isinstance(locations, list):
            location_texts: list[str] = []
            for location in locations:
                if not isinstance(location, dict):
                    continue
                parts = [
                    str(location.get("city") or "").strip(),
                    str(location.get("state") or "").strip(),
                    str(location.get("country") or "").strip(),
                ]
                rendered = ", ".join(part for part in parts if part)
                if rendered and rendered not in location_texts:
                    location_texts.append(rendered)
            if location_texts:
                return " | ".join(location_texts)

        for key in ("location", "city", "country"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        return None

    @staticmethod
    def _description(item: RawRecord) -> str | None:
        description = item.get("description")
        requirements = item.get("requirements")

        description_text = (
            description.strip()
            if isinstance(description, str) and description.strip()
            else ""
        )
        requirements_text = (
            requirements.strip()
            if isinstance(requirements, str) and requirements.strip()
            else ""
        )

        if description_text and requirements_text:
            return f"{description_text}\n\nRequirements:\n{requirements_text}"
        if description_text:
            return description_text
        if requirements_text:
            return f"Requirements:\n{requirements_text}"
        return None

    @staticmethod
    def _employment_type(item: RawRecord) -> EmploymentType | None:
        value = item.get("employment_type_code")
        if not isinstance(value, str) or not value.strip():
            return None

        normalized = value.strip().casefold()
        if "intern" in normalized:
            return EmploymentType.INTERNSHIP
        if "part" in normalized:
            return EmploymentType.PART_TIME
        if "contract" in normalized:
            return EmploymentType.CONTRACT
        if "fulltime" in normalized or "full_time" in normalized:
            return EmploymentType.FULL_TIME
        return EmploymentType.OTHER

    @staticmethod
    def _remote_status(item: RawRecord) -> bool | None:
        remote = item.get("remote")
        if isinstance(remote, bool):
            return remote

        on_site = item.get("on_site")
        if isinstance(on_site, bool):
            return not on_site

        hybrid = item.get("hybrid")
        if isinstance(hybrid, bool):
            return False if hybrid else None

        return None

    @staticmethod
    def _date_posted(item: RawRecord) -> datetime | None:
        for key in ("published_at", "created_at", "updated_at"):
            value = item.get(key)
            if not isinstance(value, str) or not value.strip():
                continue

            cleaned = value.strip()
            try:
                if cleaned.endswith(" UTC"):
                    parsed = datetime.strptime(cleaned, "%Y-%m-%d %H:%M:%S UTC")
                    return parsed.replace(tzinfo=timezone.utc)

                parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
                return (
                    parsed
                    if parsed.tzinfo is not None
                    else parsed.replace(tzinfo=timezone.utc)
                )
            except ValueError:
                continue

        return None

    @staticmethod
    def _tags(item: RawRecord) -> list[str]:
        tags: list[str] = []

        department = item.get("department")
        if isinstance(department, str) and department.strip():
            tags.append(department.strip())

        raw_tags = item.get("tags")
        if isinstance(raw_tags, list):
            for tag in raw_tags:
                if isinstance(tag, str):
                    cleaned = tag.strip()
                    if cleaned and cleaned not in tags:
                        tags.append(cleaned)

        return tags
