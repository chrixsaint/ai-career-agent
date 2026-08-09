from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from app.services.collection.base import BaseCollector
from app.services.collection.models import RawJobCapture, RawJobSource, SourceType


class MockCollector(BaseCollector[list[dict[str, Any]]]):
    @property
    def source_name(self) -> str:
        return "mock-source"

    @property
    def source_type(self) -> str:
        return SourceType.PUBLIC_API.value

    async def fetch_raw_data(self) -> list[dict[str, Any]]:
        return [
            {
                "title": "Backend Engineer",
                "company_name": "Example Labs",
                "job_url": "https://jobs.example.com/backend-engineer",
                "location": "Bucharest, Romania",
            },
            {
                "title": "Data Scientist",
                "company_name": "Example Labs",
                "job_url": "https://jobs.example.com/data-scientist",
                "location": "Remote",
            },
        ]

    def normalize_to_schema(
        self,
        raw_data: list[dict[str, Any]],
    ) -> list[RawJobCapture]:
        source = RawJobSource(
            name=self.source_name,
            type=SourceType(self.source_type),
            collected_at=datetime.now(timezone.utc),
        )
        return [RawJobCapture(source=source, **item) for item in raw_data]

    def fingerprint(self, job: RawJobCapture) -> str:
        return f"{job.title}:{job.company_name}:{job.job_url}"


@pytest.mark.anyio
async def test_base_collector_fetch_returns_standardized_raw_job_capture_data() -> None:
    collector = MockCollector()

    result = await collector.fetch()

    assert len(result) == 2
    assert all(isinstance(item, RawJobCapture) for item in result)
    assert result[0].source.name == "mock-source"
    assert result[0].source.type == SourceType.PUBLIC_API
    assert result[0].title == "Backend Engineer"
