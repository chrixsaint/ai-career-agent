"""Jooble public API collector implementation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TypeAlias

import httpx
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.services.collection.collectors.api import APICollector
from app.services.collection.constants import (
    DEFAULT_HTTP_TIMEOUT_SECONDS,
    DEFAULT_JOOBLE_SEARCH_KEYWORDS,
    DEFAULT_JOOBLE_SEARCH_LOCATION,
)
from app.services.collection.exceptions import (
    CollectionConfigurationError,
    CollectionResponseError,
)
from app.services.collection.models import RawJobCapture, RawJobSource, SourceType

RawRecord: TypeAlias = dict[str, object]


class JoobleCollector(APICollector[list[RawRecord]]):
    """Collect jobs from Jooble public API and normalize into RawJobCapture."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        keywords: str = DEFAULT_JOOBLE_SEARCH_KEYWORDS,
        location: str = DEFAULT_JOOBLE_SEARCH_LOCATION,
    ) -> None:
        self._settings = settings or get_settings()
        timeout_seconds = (
            self._settings.collection_http_timeout_seconds
            or DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)
        self.keywords = keywords
        self.location = location

    @property
    def source_name(self) -> str:
        return "jooble"

    @property
    def source_type(self) -> str:
        return SourceType.PUBLIC_API.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        secret = self._settings.jooble_api_key
        if secret is None or not secret.get_secret_value().strip():
            raise CollectionConfigurationError("JOOBLE_API_KEY is required")
        api_key = secret.get_secret_value()

        payload = {
            "keywords": self.keywords,
            "location": self.location,
        }

        self.logger.info(
            "Requesting jobs from source=%s keywords=%s",
            self.source_name,
            self.keywords,
        )

        endpoint = self._build_endpoint(api_key)
        data = await self.request_json(
            "POST",
            endpoint,
            json=payload,
            redact_values=(api_key,),
        )

        if not isinstance(data, dict):
            raise CollectionResponseError("Jooble response must be a JSON object")

        jobs = data.get("jobs", [])
        if not isinstance(jobs, list):
            raise CollectionResponseError("Jooble response field 'jobs' must be a list")

        self.logger.info(
            "Received %d raw jobs from source=%s", len(jobs), self.source_name
        )
        return jobs

    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        source = RawJobSource(
            name=self.source_name,
            type=SourceType.PUBLIC_API,
            base_url=self._settings.jooble_api_url,
            collected_at=datetime.now(timezone.utc),
        )

        normalized: list[RawJobCapture] = []
        for item in raw_data:
            title = str(item.get("title") or "").strip()
            company_name = str(
                item.get("company") or item.get("company_name") or ""
            ).strip()
            job_url = str(item.get("link") or item.get("job_url") or "").strip()

            if not title or not company_name or not job_url:
                self.logger.warning(
                    "Skipping incomplete Jooble record from source=%s", self.source_name
                )
                continue

            try:
                normalized.append(
                    RawJobCapture(
                        source=source,
                        title=title,
                        company_name=company_name,
                        job_url=job_url,
                        location=item.get("location"),
                        description=item.get("snippet"),
                        salary_text=item.get("salary"),
                        date_posted=self._parse_updated_at(item.get("updated")),
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid Jooble record from source=%s", self.source_name
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"

    def _build_endpoint(self, api_key: str) -> str:
        base = self._settings.jooble_api_url
        if not base.endswith("/"):
            base = f"{base}/"
        return f"{base}{api_key}"

    @staticmethod
    def _parse_updated_at(value: object) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None

        cleaned = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(cleaned)
        except ValueError:
            return None

        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
