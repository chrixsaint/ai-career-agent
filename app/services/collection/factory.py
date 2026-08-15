"""CollectorFactory for building concrete collectors from JobSource records."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import Settings
from app.models.job_source import JobSource, SourceType
from app.services.collection.constants import (
    DEFAULT_JOOBLE_SEARCH_KEYWORDS,
    DEFAULT_JOOBLE_SEARCH_LOCATION,
)
from app.services.collection.exceptions import CollectionConfigurationError
from app.services.collection.providers.anofm import (
    DEFAULT_ANOFM_FRESHNESS_DAYS,
    DEFAULT_ANOFM_ROW_COUNT,
    ANOFMCollector,
)
from app.services.collection.providers.ashby import AshbyCollector
from app.services.collection.providers.greenhouse import GreenhouseCollector
from app.services.collection.providers.jooble import JoobleCollector
from app.services.collection.providers.lever import (
    LEVER_POSTINGS_API_BASE,
    LeverCollector,
)


class CollectorFactory:
    """Build provider collectors from persisted JobSource configuration."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._client = client

    def build_collectors(self, source: JobSource) -> list[object]:
        """Create one or more configured collectors for a JobSource row."""
        source_name = source.name.strip().casefold()

        if source_name == "greenhouse" and source.type == SourceType.career_page:
            return self._build_greenhouse_collectors(source.collection_config)

        if source_name == "jooble" and source.type == SourceType.public_api:
            return [self._build_jooble_collector(source.collection_config)]

        if source_name == "lever" and source.type == SourceType.public_api:
            return self._build_lever_collectors(source.collection_config)

        if source_name == "anofm" and source.type == SourceType.public_api:
            return [self._build_anofm_collector(source.collection_config)]

        if source_name == "ashby" and source.type == SourceType.public_api:
            return self._build_ashby_collectors(source.collection_config)

        raise CollectionConfigurationError(
            "Unsupported source configuration: "
            f"name={source.name} type={source.type.value}"
        )

    def _build_anofm_collector(self, config: dict[str, Any] | None) -> ANOFMCollector:
        payload = self._as_dict(config)

        county_ids_value = payload.get("county_ids")
        county_ids: list[int] | None
        if county_ids_value is None:
            county_ids = None
        else:
            if not isinstance(county_ids_value, list):
                raise CollectionConfigurationError(
                    "ANOFM collection_config.county_ids must be a list "
                    "of positive integers"
                )

            cleaned_county_ids = [
                county_id
                for county_id in county_ids_value
                if isinstance(county_id, int) and county_id > 0
            ]
            if len(cleaned_county_ids) != len(county_ids_value):
                raise CollectionConfigurationError(
                    "ANOFM collection_config.county_ids must contain only "
                    "positive integers"
                )
            county_ids = cleaned_county_ids

        freshness_days = payload.get("freshness_days", DEFAULT_ANOFM_FRESHNESS_DAYS)
        if not isinstance(freshness_days, int) or freshness_days <= 0:
            raise CollectionConfigurationError(
                "ANOFM collection_config.freshness_days must be a positive integer"
            )

        row_count = payload.get("row_count", DEFAULT_ANOFM_ROW_COUNT)
        if not isinstance(row_count, int) or row_count <= 0:
            raise CollectionConfigurationError(
                "ANOFM collection_config.row_count must be a positive integer"
            )

        return ANOFMCollector(
            settings=self._settings,
            client=self._client,
            county_ids=county_ids,
            freshness_days=freshness_days,
            row_count=row_count,
        )

    def _build_greenhouse_collectors(
        self, config: dict[str, Any] | None
    ) -> list[object]:
        payload = self._as_dict(config)
        board_tokens = payload.get("board_tokens")
        include_content = payload.get("include_content", True)

        if not isinstance(include_content, bool):
            raise CollectionConfigurationError(
                "Greenhouse collection_config.include_content must be a boolean"
            )

        if not isinstance(board_tokens, list) or not board_tokens:
            raise CollectionConfigurationError(
                "Greenhouse collection_config.board_tokens must be a non-empty list"
            )

        cleaned_tokens = [
            token.strip()
            for token in board_tokens
            if isinstance(token, str) and token.strip()
        ]
        if not cleaned_tokens:
            raise CollectionConfigurationError(
                "Greenhouse collection_config.board_tokens must contain "
                "non-empty strings"
            )

        return [
            GreenhouseCollector(
                settings=self._settings,
                client=self._client,
                board_token=token,
                include_content=include_content,
            )
            for token in cleaned_tokens
        ]

    def _build_jooble_collector(self, config: dict[str, Any] | None) -> JoobleCollector:
        payload = self._as_dict(config)
        keywords = payload.get("keywords", DEFAULT_JOOBLE_SEARCH_KEYWORDS)
        location = payload.get("location", DEFAULT_JOOBLE_SEARCH_LOCATION)

        if not isinstance(keywords, str) or not keywords.strip():
            raise CollectionConfigurationError(
                "Jooble collection_config.keywords must be a non-empty string"
            )

        if not isinstance(location, str):
            raise CollectionConfigurationError(
                "Jooble collection_config.location must be a string"
            )

        return JoobleCollector(
            settings=self._settings,
            client=self._client,
            keywords=keywords.strip(),
            location=location.strip(),
        )

    def _build_lever_collectors(self, config: dict[str, Any] | None) -> list[object]:
        payload = self._as_dict(config)
        site_names = payload.get("site_names")
        api_base_url = payload.get("api_base_url", LEVER_POSTINGS_API_BASE)

        if not isinstance(site_names, list) or not site_names:
            raise CollectionConfigurationError(
                "Lever collection_config.site_names must be a non-empty list"
            )

        cleaned_sites = [
            site.strip()
            for site in site_names
            if isinstance(site, str) and site.strip()
        ]
        if not cleaned_sites:
            raise CollectionConfigurationError(
                "Lever collection_config.site_names must contain non-empty strings"
            )

        if not isinstance(api_base_url, str) or not api_base_url.strip():
            raise CollectionConfigurationError(
                "Lever collection_config.api_base_url must be a non-empty string"
            )

        normalized_base = api_base_url.strip()
        return [
            LeverCollector(
                settings=self._settings,
                client=self._client,
                site_name=site,
                api_base_url=normalized_base,
            )
            for site in cleaned_sites
        ]

    def _build_ashby_collectors(self, config: dict[str, Any] | None) -> list[object]:
        payload = self._as_dict(config)
        board_names = payload.get("board_names")
        include_compensation = payload.get("include_compensation", False)

        if not isinstance(include_compensation, bool):
            raise CollectionConfigurationError(
                "Ashby collection_config.include_compensation must be a boolean"
            )

        if not isinstance(board_names, list) or not board_names:
            raise CollectionConfigurationError(
                "Ashby collection_config.board_names must be a non-empty list"
            )

        cleaned_board_names = [
            board_name.strip()
            for board_name in board_names
            if isinstance(board_name, str) and board_name.strip()
        ]
        if not cleaned_board_names:
            raise CollectionConfigurationError(
                "Ashby collection_config.board_names must contain non-empty strings"
            )

        return [
            AshbyCollector(
                settings=self._settings,
                client=self._client,
                board_name=board_name,
                include_compensation=include_compensation,
            )
            for board_name in cleaned_board_names
        ]

    @staticmethod
    def _as_dict(config: dict[str, Any] | None) -> dict[str, Any]:
        if config is None:
            return {}
        if not isinstance(config, dict):
            raise CollectionConfigurationError(
                "collection_config must be a JSON object"
            )
        return config
