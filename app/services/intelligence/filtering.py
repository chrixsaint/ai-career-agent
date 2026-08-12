"""Keyword-driven career profile filtering service."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import Job
from app.services.collection.models import RawJobCapture


@dataclass(frozen=True)
class CareerProfileConfig:
    """Runtime career profile configuration sourced from matching keywords."""

    name: str
    matching_keywords: tuple[str, ...]
    profile_id: UUID | None = None


@dataclass(frozen=True)
class CareerProfileMatch:
    """Matching result for one career profile against one job payload."""

    profile_name: str
    matched_keywords: tuple[str, ...]
    profile_id: UUID | None = None


class CareerProfileFilteringEngine:
    """Case-insensitive regex-based profile matcher using configured keywords."""

    def __init__(self, profiles: Sequence[CareerProfileConfig]) -> None:
        self._profiles = tuple(profiles)

    @classmethod
    def from_profile_records(
        cls,
        profiles: Iterable[Any],
    ) -> CareerProfileFilteringEngine:
        """Build engine from profile records carrying name and matching keywords."""
        configs: list[CareerProfileConfig] = []
        for profile in profiles:
            keywords = getattr(profile, "matching_keywords", None) or []
            normalized = tuple(
                str(keyword).strip() for keyword in keywords if str(keyword).strip()
            )
            configs.append(
                CareerProfileConfig(
                    name=str(profile.name),
                    matching_keywords=normalized,
                    profile_id=getattr(profile, "id", None),
                )
            )
        return cls(configs)

    def match(self, job: RawJobCapture | Job) -> list[CareerProfileMatch]:
        """Return all profile matches for a job payload."""
        haystack = _build_haystack(job)
        matches: list[CareerProfileMatch] = []

        for profile in self._profiles:
            matched_keywords = tuple(
                keyword
                for keyword in profile.matching_keywords
                if _contains_keyword(haystack, keyword)
            )
            if matched_keywords:
                matches.append(
                    CareerProfileMatch(
                        profile_name=profile.name,
                        matched_keywords=matched_keywords,
                        profile_id=profile.profile_id,
                    )
                )

        return matches

    async def persist_profile_links(
        self,
        session: AsyncSession,
        *,
        job_id: UUID,
        profile_ids: Sequence[UUID],
    ) -> None:
        """Persist matches into the career_profile_job_link table when provided."""
        if not profile_ids:
            return

        for profile_id in profile_ids:
            await session.execute(
                text(
                    """
                    INSERT INTO career_profile_job_link (job_id, career_profile_id)
                    VALUES (:job_id, :career_profile_id)
                    ON CONFLICT DO NOTHING
                    """
                ),
                {
                    "job_id": str(job_id),
                    "career_profile_id": str(profile_id),
                },
            )


def _contains_keyword(haystack: str, keyword: str) -> bool:
    pattern = re.compile(rf"\b{re.escape(keyword)}\b", flags=re.IGNORECASE)
    return bool(pattern.search(haystack))


def _build_haystack(job: RawJobCapture | Job) -> str:
    if isinstance(job, RawJobCapture):
        fragments: list[str] = [
            job.title or "",
            job.description or "",
            job.location or "",
            job.company_name or "",
            " ".join(job.tags),
            _flatten_metadata(job.raw_payload),
        ]
    else:
        fragments = [
            job.title or "",
            job.description or "",
            job.location or "",
            job.salary or "",
        ]

    return " ".join(fragment for fragment in fragments if fragment)


def _flatten_metadata(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_flatten_metadata(item) for item in value.values())
    if isinstance(value, list | tuple | set):
        return " ".join(_flatten_metadata(item) for item in value)
    return str(value)
