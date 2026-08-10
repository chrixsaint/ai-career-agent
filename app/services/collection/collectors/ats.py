"""Shared asynchronous collector base for ATS-backed career page providers."""

from __future__ import annotations

from abc import abstractmethod
from datetime import datetime, timezone
from typing import TypeAlias

import httpx

from app.core.config import Settings, get_settings
from app.services.collection.collectors.api import APICollector
from app.services.collection.constants import DEFAULT_HTTP_TIMEOUT_SECONDS
from app.services.collection.exceptions import CollectionResponseError
from app.services.collection.models import RawJobCapture, SourceType

RawRecord: TypeAlias = dict[str, object]


class ATSCollector(APICollector[list[RawRecord]]):
    """Shared transport and response validation for ATS-based collectors."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        timeout_seconds = (
            self._settings.collection_http_timeout_seconds
            or DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)

    @property
    def source_type(self) -> str:
        return SourceType.CAREER_PAGE.value

    async def fetch_board_jobs(
        self,
        endpoint: str,
        *,
        include_content: bool,
    ) -> list[RawRecord]:
        """Fetch jobs payload from an ATS board endpoint and validate shape."""
        params = {"content": "true"} if include_content else None
        data = await self.request_json("GET", endpoint, params=params)

        if not isinstance(data, dict):
            raise CollectionResponseError("ATS response must be a JSON object")

        jobs = data.get("jobs", [])
        if not isinstance(jobs, list):
            raise CollectionResponseError("ATS response field 'jobs' must be a list")

        return [item for item in jobs if isinstance(item, dict)]

    @abstractmethod
    async def fetch_raw_data(self) -> list[RawRecord]:
        """Retrieve ATS provider raw records ready for normalization."""

    @abstractmethod
    def normalize_to_schema(self, raw_data: list[RawRecord]) -> list[RawJobCapture]:
        """Normalize ATS raw records into RawJobCapture models."""

    @staticmethod
    def _utc_now() -> datetime:
        """Provide a timezone-aware timestamp for source metadata."""
        return datetime.now(timezone.utc)
