"""Greenhouse ATS collector implementation for company career pages."""

from __future__ import annotations

from datetime import datetime
from typing import TypeAlias

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.services.collection.collectors.ats import ATSCollector
from app.services.collection.models import RawJobCapture, RawJobSource, SourceType

RawRecord: TypeAlias = dict[str, object]

GREENHOUSE_BOARD_API_BASE = "https://boards-api.greenhouse.io/v1/boards"
GREENHOUSE_CAREER_PAGE_BASE = "https://boards.greenhouse.io"
DEFAULT_GREENHOUSE_BOARD_TOKEN = "stripe"


class GreenhouseCollector(ATSCollector):
    """Collect jobs from a Greenhouse board and normalize to RawJobCapture."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        board_token: str = DEFAULT_GREENHOUSE_BOARD_TOKEN,
        include_content: bool = True,
    ) -> None:
        super().__init__(settings=settings, client=client)
        self.board_token = board_token.strip()
        self.include_content = include_content

    @property
    def source_name(self) -> str:
        return "greenhouse"

    async def fetch_raw_data(self) -> list[RawRecord]:
        endpoint = self._build_endpoint()

        self.logger.info(
            "Requesting jobs from source=%s board_token=%s",
            self.source_name,
            self.board_token,
        )

        jobs = await self.fetch_board_jobs(
            endpoint,
            include_content=self.include_content,
        )

        self.logger.info(
            "Received %d raw jobs from source=%s", len(jobs), self.source_name
        )
        return jobs

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        source = RawJobSource(
            name=self.source_name,
            type=SourceType.CAREER_PAGE,
            base_url=f"{GREENHOUSE_CAREER_PAGE_BASE}/{self.board_token}",
            collected_at=self._utc_now(),
        )

        normalized: list[RawJobCapture] = []
        for item in raw_data:
            title = str(item.get("title") or "").strip()
            company_name = str(item.get("company_name") or "").strip()
            job_url = str(item.get("absolute_url") or "").strip()

            location = self._location_name(item)
            description = self._description(item)
            tags = self._derive_tags(item)
            date_posted = self._parse_datetime(item.get("first_published"))

            if not title or not company_name or not job_url:
                self.logger.warning(
                    "Skipping incomplete Greenhouse record from source=%s",
                    self.source_name,
                )
                continue

            try:
                normalized.append(
                    RawJobCapture(
                        source=source,
                        title=title,
                        company_name=company_name,
                        job_url=job_url,
                        location=location,
                        description=description,
                        tags=tags,
                        date_posted=date_posted,
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid Greenhouse record from source=%s",
                    self.source_name,
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    def _build_endpoint(self) -> str:
        return f"{GREENHOUSE_BOARD_API_BASE}/{self.board_token}/jobs"

    @staticmethod
    def _location_name(item: RawRecord) -> str | None:
        value = item.get("location")
        if not isinstance(value, dict):
            return None
        name = str(value.get("name") or "").strip()
        return name or None

    @staticmethod
    def _description(item: RawRecord) -> str | None:
        value = item.get("content")
        if not isinstance(value, str):
            return None
        text = value.strip()
        return text or None

    @staticmethod
    def _parse_datetime(value: object) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None

        try:
            parsed = datetime.fromisoformat(value.strip())
        except ValueError:
            return None

        return parsed if parsed.tzinfo is not None else None

    @staticmethod
    def _derive_tags(item: RawRecord) -> list[str]:
        tags: list[str] = []

        for key in ("departments", "offices"):
            value = item.get(key)
            if not isinstance(value, list):
                continue
            for entry in value:
                if not isinstance(entry, dict):
                    continue
                name = str(entry.get("name") or "").strip()
                if name and name not in tags:
                    tags.append(name)

        return tags
