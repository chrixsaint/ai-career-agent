"""ANOFM public jobs API collector."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TypeAlias

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.services.collection.collectors.api import APICollector
from app.services.collection.constants import DEFAULT_HTTP_TIMEOUT_SECONDS
from app.services.collection.exceptions import CollectionResponseError
from app.services.collection.models import (
    EmploymentType,
    ExperienceLevel,
    RawJobCapture,
    RawJobSource,
    SourceType,
)

RawRecord: TypeAlias = dict[str, object]

ANOFM_API_URL = "https://mediere.anofm.ro/api/entity/vw_public_job_posting"
DEFAULT_ANOFM_ROW_COUNT = 100
DEFAULT_ANOFM_FRESHNESS_DAYS = 14


class ANOFMCollector(APICollector[list[RawRecord]]):
    """Collect recent Romanian vacancies from the ANOFM public API."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        county_ids: list[int] | None = None,
        freshness_days: int = DEFAULT_ANOFM_FRESHNESS_DAYS,
        row_count: int = DEFAULT_ANOFM_ROW_COUNT,
    ) -> None:
        timeout_seconds = (
            settings.collection_http_timeout_seconds or DEFAULT_HTTP_TIMEOUT_SECONDS
            if settings is not None
            else DEFAULT_HTTP_TIMEOUT_SECONDS
        )
        super().__init__(client=client, timeout_seconds=timeout_seconds)

        if freshness_days <= 0:
            raise ValueError("freshness_days must be greater than zero")
        if row_count <= 0:
            raise ValueError("row_count must be greater than zero")

        self.county_ids = county_ids
        self.freshness_days = freshness_days
        self.row_count = row_count

    @property
    def source_name(self) -> str:
        return "anofm"

    @property
    def source_type(self) -> str:
        return SourceType.PUBLIC_API.value

    async def fetch_raw_data(self) -> list[RawRecord]:
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.freshness_days)

        county_filters: list[int | None]
        if self.county_ids:
            county_filters = self.county_ids
        else:
            county_filters = [None]

        all_recent: list[RawRecord] = []
        seen_provider_ids: set[str] = set()

        for county_id in county_filters:
            current_page = 1
            while True:
                payload: dict[str, object] = {
                    "current": current_page,
                    "rowCount": self.row_count,
                    "sort": {"created_at": "desc"},
                }
                if county_id is not None:
                    payload["county_id"] = county_id

                data = await self.request_json(
                    "POST",
                    ANOFM_API_URL,
                    json=payload,
                )

                if not isinstance(data, dict):
                    raise CollectionResponseError(
                        "ANOFM response must be a JSON object"
                    )

                status_code = data.get("statusCode")
                rows = data.get("rows")
                total = data.get("total")

                if status_code != 200:
                    raise CollectionResponseError(
                        "ANOFM response field 'statusCode' must be 200"
                    )
                if not isinstance(rows, list):
                    raise CollectionResponseError(
                        "ANOFM response field 'rows' must be a list"
                    )
                if not isinstance(total, int):
                    raise CollectionResponseError(
                        "ANOFM response field 'total' must be an integer"
                    )

                if not rows:
                    break

                page_recent = 0
                reached_cutoff = False

                for row in rows:
                    if not isinstance(row, dict):
                        continue

                    created_at = self._parse_created_at(row.get("created_at"))
                    if created_at is None:
                        continue
                    if created_at < cutoff:
                        reached_cutoff = True
                        continue

                    provider_job_id = self._provider_job_id(row)
                    if provider_job_id in seen_provider_ids:
                        continue

                    seen_provider_ids.add(provider_job_id)
                    all_recent.append(row)
                    page_recent += 1

                self.logger.info(
                    "ANOFM page=%d county_id=%s received=%d recent=%d total=%d",
                    current_page,
                    county_id,
                    len(rows),
                    page_recent,
                    total,
                )

                # ANOFM is requested sorted newest-first by created_at.
                if reached_cutoff:
                    break
                if current_page * self.row_count >= total:
                    break

                current_page += 1

        self.logger.info(
            "Received %d recent jobs from source=%s",
            len(all_recent),
            self.source_name,
        )
        return all_recent

    def normalize_to_schema(
        self,
        raw_data: list[RawRecord],
    ) -> list[RawJobCapture]:
        collected_at = datetime.now(timezone.utc)

        normalized: list[RawJobCapture] = []

        for item in raw_data:
            provider_job_id = self._provider_job_id(item)
            title = str(item.get("occupation") or "").strip()
            company_name = str(item.get("employer_name") or "").strip()
            job_url = self._build_job_url(item)

            if not provider_job_id or not title or not company_name or not job_url:
                self.logger.warning(
                    "Skipping incomplete ANOFM record id=%s",
                    item.get("id"),
                )
                continue

            date_posted = self._parse_created_at(item.get("created_at"))
            deadline = self._parse_date(item.get("job_expiry_date"))

            try:
                normalized.append(
                    RawJobCapture(
                        source=RawJobSource(
                            name=self.source_name,
                            type=SourceType.PUBLIC_API,
                            provider_job_id=provider_job_id,
                            base_url=ANOFM_API_URL,
                            collected_at=collected_at,
                        ),
                        title=title,
                        company_name=company_name,
                        job_url=job_url,
                        location=self._optional_text(item.get("address_locality_name")),
                        description=self._optional_text(item.get("description")),
                        employment_type=self._employment_type(item),
                        experience_level=self._experience_level(item),
                        remote_status=self._map_remote_status(
                            item.get("work_regime_name")
                        ),
                        salary_text=self._build_salary_text(item),
                        date_posted=date_posted,
                        deadline=deadline,
                        tags=self._build_tags(item),
                        raw_payload=item,
                    )
                )
            except ValidationError:
                self.logger.warning(
                    "Skipping invalid ANOFM record id=%s",
                    item.get("id"),
                )

        return normalized

    def fingerprint(self, job: RawJobCapture) -> str:
        provider_id = job.source.provider_job_id
        return f"{self.source_name}:{provider_id}"

    @staticmethod
    def _provider_job_id(item: RawRecord) -> str:
        value = item.get("id")
        if isinstance(value, int):
            return str(value)
        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned:
                return cleaned
        return ""

    @staticmethod
    def _parse_created_at(value: object) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None

        cleaned = value.strip()

        # Some payloads may include ISO-8601 with timezone.
        try:
            parsed_iso = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
            if parsed_iso.tzinfo is None:
                return parsed_iso.replace(tzinfo=timezone.utc)
            return parsed_iso.astimezone(timezone.utc)
        except ValueError:
            pass

        for fmt in (
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
        ):
            try:
                parsed = datetime.strptime(cleaned, fmt)
                return parsed.replace(tzinfo=timezone.utc)
            except ValueError:
                continue

        return None

    @staticmethod
    def _parse_date(value: object) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None

        try:
            parsed = datetime.strptime(value.strip(), "%Y-%m-%d")
            return parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    @staticmethod
    def _optional_text(value: object) -> str | None:
        if not isinstance(value, str):
            return None
        cleaned = value.strip()
        return cleaned or None

    @staticmethod
    def _employment_type(item: RawRecord) -> EmploymentType | None:
        raw_values = [
            item.get("contract_type_name"),
            item.get("work_type_name"),
        ]
        combined = " ".join(
            str(value).strip().casefold()
            for value in raw_values
            if isinstance(value, str) and value.strip()
        )
        if not combined:
            return None

        if "intern" in combined or "stag" in combined:
            return EmploymentType.INTERNSHIP
        if "part" in combined or "partial" in combined:
            return EmploymentType.PART_TIME
        if "full" in combined or "norma intreaga" in combined:
            return EmploymentType.FULL_TIME
        if "contract" in combined or "determinat" in combined:
            return EmploymentType.CONTRACT
        return EmploymentType.OTHER

    @staticmethod
    def _experience_level(item: RawRecord) -> ExperienceLevel | None:
        value = item.get("professional_experience_name")
        if not isinstance(value, str) or not value.strip():
            return None

        normalized = value.strip().casefold()
        if any(token in normalized for token in ("entry", "debut", "incep")):
            return ExperienceLevel.ENTRY
        if any(token in normalized for token in ("mid", "intermed", "mediu")):
            return ExperienceLevel.MID
        if "senior" in normalized or "avansat" in normalized:
            return ExperienceLevel.SENIOR
        if "lead" in normalized or "principal" in normalized:
            return ExperienceLevel.LEAD
        if any(token in normalized for token in ("director", "executive", "manager")):
            return ExperienceLevel.EXECUTIVE
        return None

    @staticmethod
    def _build_job_url(item: RawRecord) -> str:
        job_id = item.get("id")

        if job_id is None:
            return ""

        return f"https://mediere.anofm.ro/app/module/mediere/job/{job_id}"

    @staticmethod
    def _map_remote_status(value: object) -> bool | None:
        if not isinstance(value, str):
            return None

        normalized = value.strip().casefold()

        if any(token in normalized for token in ("remote", "distan", "telemunca")):
            return True

        if normalized:
            return False

        return None

    @staticmethod
    def _build_salary_text(item: RawRecord) -> str | None:
        minimum = item.get("minimum_salary")
        maximum = item.get("maximum_salary")

        if minimum is None and maximum is None:
            return None

        if minimum is not None and maximum is not None:
            return f"min={minimum}, max={maximum}"

        if minimum is not None:
            return f"min={minimum}"

        return f"max={maximum}"

    @staticmethod
    def _build_tags(item: RawRecord) -> list[str]:
        tags: list[str] = []

        for field in (
            "job_domain_name",
            "contract_type_name",
            "work_type_name",
            "work_regime_name",
            "education_level_name",
            "job_posting_target_name",
            "professional_experience_name",
            "county_name",
        ):
            value = item.get(field)

            if isinstance(value, str) and value.strip():
                cleaned = value.strip()
                if cleaned not in tags:
                    tags.append(cleaned)

        return tags
