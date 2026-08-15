"""Ashby public job postings collector implementation."""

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

ASHBY_JOB_BOARD_API_BASE = "https://api.ashbyhq.com/posting-api/job-board"
ASHBY_JOB_BOARD_BASE = "https://jobs.ashbyhq.com"


class AshbyCollector(APICollector[list[RawRecord]]):
    """Collect jobs from an Ashby public job board and normalize output."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        board_name: str,
        include_compensation: bool = False,
    ) -> None:
        timeout_seconds = (
            settings.collection_http_timeout_seconds
            if settings is not None
            else DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)
        self.board_name = board_name.strip()
        self.include_compensation = include_compensation

    @property
    def source_name(self) -> str:
        return "ashby"

    @property
    def source_type(self) -> str:
        return SourceType.PUBLIC_API.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        endpoint = self._build_endpoint()
        self.logger.info(
            "Requesting jobs from source=%s board_name=%s",
            self.source_name,
            self.board_name,
        )

        params = {"includeCompensation": "true"} if self.include_compensation else None
        data = await self.request_json("GET", endpoint, params=params)
        if not isinstance(data, dict):
            raise CollectionResponseError("Ashby response must be a JSON object")

        jobs = data.get("jobs", [])
        if not isinstance(jobs, list):
            raise CollectionResponseError("Ashby response field 'jobs' must be a list")

        filtered_jobs = [item for item in jobs if isinstance(item, dict)]
        self.logger.info(
            "Received %d raw jobs from source=%s board_name=%s",
            len(filtered_jobs),
            self.source_name,
            self.board_name,
        )
        return filtered_jobs

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        source = RawJobSource(
            name=self.source_name,
            type=SourceType.PUBLIC_API,
            base_url=f"{ASHBY_JOB_BOARD_BASE}/{self.board_name}",
            collected_at=datetime.now(timezone.utc),
        )

        normalized: list[RawJobCapture] = []
        for item in raw_data:
            title = str(item.get("title") or "").strip()
            job_url = str(item.get("jobUrl") or "").strip()

            if not title or not job_url:
                self.logger.warning(
                    "Skipping incomplete Ashby record from source=%s board_name=%s",
                    self.source_name,
                    self.board_name,
                )
                continue

            try:
                normalized.append(
                    RawJobCapture(
                        source=source,
                        title=title,
                        company_name=self.board_name,
                        job_url=job_url,
                        location=self._location(item),
                        description=self._description(item),
                        employment_type=self._employment_type(
                            item.get("employmentType")
                        ),
                        remote_status=self._remote_status(item),
                        salary_text=self._salary_text(item),
                        date_posted=self._parse_datetime(item.get("publishedAt")),
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid Ashby record from source=%s board_name=%s",
                    self.source_name,
                    self.board_name,
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    def _build_endpoint(self) -> str:
        return f"{ASHBY_JOB_BOARD_API_BASE}/{self.board_name}"

    @staticmethod
    def _parse_datetime(value: object) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None

        cleaned = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(cleaned)
        except ValueError:
            return None

        return (
            parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
        )

    @staticmethod
    def _location(item: RawRecord) -> str | None:
        location = item.get("location")
        if isinstance(location, str):
            cleaned = location.strip()
            if cleaned:
                return cleaned

        address = item.get("address")
        if not isinstance(address, dict):
            return None

        postal_address = address.get("postalAddress")
        if not isinstance(postal_address, dict):
            return None

        pieces = [
            str(postal_address.get("addressLocality") or "").strip(),
            str(postal_address.get("addressRegion") or "").strip(),
            str(postal_address.get("addressCountry") or "").strip(),
        ]
        cleaned_pieces = [piece for piece in pieces if piece]
        return ", ".join(cleaned_pieces) or None

    @staticmethod
    def _description(item: RawRecord) -> str | None:
        description = item.get("descriptionPlain")
        if isinstance(description, str) and description.strip():
            return description.strip()

        fallback = item.get("descriptionHtml")
        if isinstance(fallback, str) and fallback.strip():
            return fallback.strip()

        return None

    @staticmethod
    def _remote_status(item: RawRecord) -> bool | None:
        is_remote = item.get("isRemote")
        if isinstance(is_remote, bool):
            return is_remote

        workplace_type = item.get("workplaceType")
        if not isinstance(workplace_type, str):
            return None

        normalized = workplace_type.strip().casefold()
        if normalized == "remote":
            return True
        if normalized in {"onsite", "on-site", "hybrid"}:
            return False
        return None

    @staticmethod
    def _employment_type(value: object) -> EmploymentType | None:
        if not isinstance(value, str) or not value.strip():
            return None

        normalized = value.strip().casefold()
        if normalized == "fulltime":
            return EmploymentType.FULL_TIME
        if normalized == "parttime":
            return EmploymentType.PART_TIME
        if normalized == "intern":
            return EmploymentType.INTERNSHIP
        if normalized == "contract":
            return EmploymentType.CONTRACT
        if normalized == "temporary":
            return EmploymentType.OTHER
        return EmploymentType.OTHER

    @staticmethod
    def _salary_text(item: RawRecord) -> str | None:
        compensation = item.get("compensation")
        if not isinstance(compensation, dict):
            return None

        summary = compensation.get("scrapeableCompensationSalarySummary")
        if isinstance(summary, str) and summary.strip():
            return summary.strip()

        fallback = compensation.get("compensationTierSummary")
        if isinstance(fallback, str) and fallback.strip():
            return fallback.strip()

        return None
