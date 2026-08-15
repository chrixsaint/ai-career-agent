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
    """Match keywords flexibly so profile interest signals remain discovery-oriented.

    The goal is to support related roles like "Medical Engineer" when a user is
    exploring an "engineering" profile, without treating the profile keywords as a
    closed whitelist of only exact titles. The matcher therefore tolerates broad
    token overlap, root-form equivalence, and common suffix variants.
    """
    normalized_haystack = _normalize_text(haystack)
    normalized_keyword = _normalize_text(keyword)
    if not normalized_keyword:
        return False

    haystack_tokens = _tokenize(normalized_haystack)
    keyword_tokens = _tokenize(normalized_keyword)

    if not haystack_tokens or not keyword_tokens:
        return False

    if normalized_keyword in normalized_haystack:
        return True

    for keyword_token in keyword_tokens:
        for haystack_token in haystack_tokens:
            if _token_equivalent(haystack_token, keyword_token):
                return True

    return False


def _normalize_text(value: str) -> str:
    lowered = value.lower().strip()
    return re.sub(r"[^a-z0-9]+", " ", lowered)


def _tokenize(value: str) -> tuple[str, ...]:
    return tuple(token for token in _normalize_text(value).split() if token)


def _token_equivalent(left: str, right: str) -> bool:
    if left == right:
        return True
    if left in right or right in left:
        return True

    for candidate in (left, right):
        if candidate.endswith("ing") and len(candidate) > 5:
            stem = candidate[:-3]
            if stem == left or stem == right:
                return True
        if candidate.endswith("s") and len(candidate) > 3:
            stem = candidate[:-1]
            if stem == left or stem == right:
                return True

    return False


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
