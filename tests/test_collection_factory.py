from __future__ import annotations

import pytest

from app.models import JobSource
from app.models.job_source import SourceType
from app.services.collection.exceptions import CollectionConfigurationError
from app.services.collection.factory import CollectorFactory
from app.services.collection.providers.anofm import ANOFMCollector
from app.services.collection.providers.ashby import AshbyCollector
from app.services.collection.providers.greenhouse import GreenhouseCollector
from app.services.collection.providers.jooble import JoobleCollector
from app.services.collection.providers.lever import LeverCollector


def test_factory_builds_greenhouse_collectors_from_board_tokens() -> None:
    source = JobSource(
        name="greenhouse",
        type=SourceType.career_page,
        collection_config={
            "board_tokens": ["stripe", "clever"],
            "include_content": False,
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 2
    assert all(isinstance(collector, GreenhouseCollector) for collector in collectors)
    assert [collector.board_token for collector in collectors] == ["stripe", "clever"]
    assert all(collector.include_content is False for collector in collectors)


def test_factory_builds_jooble_collector_with_configured_query() -> None:
    source = JobSource(
        name="jooble",
        type=SourceType.public_api,
        collection_config={
            "keywords": "python",
            "location": "Romania",
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 1
    assert isinstance(collectors[0], JoobleCollector)
    assert collectors[0].keywords == "python"
    assert collectors[0].location == "Romania"


def test_factory_builds_lever_collectors_from_site_names() -> None:
    source = JobSource(
        name="lever",
        type=SourceType.public_api,
        collection_config={
            "site_names": ["acme", "example-corp"],
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 2
    assert all(isinstance(collector, LeverCollector) for collector in collectors)
    assert [collector.site_name for collector in collectors] == ["acme", "example-corp"]


def test_factory_builds_anofm_collector_with_valid_configuration() -> None:
    source = JobSource(
        name="anofm",
        type=SourceType.public_api,
        collection_config={
            "county_ids": [2],
            "freshness_days": 14,
            "row_count": 100,
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 1
    assert isinstance(collectors[0], ANOFMCollector)
    assert collectors[0].county_ids == [2]
    assert collectors[0].freshness_days == 14
    assert collectors[0].row_count == 100


def test_factory_builds_anofm_collector_romania_wide_when_county_ids_missing() -> None:
    source = JobSource(
        name="anofm",
        type=SourceType.public_api,
        collection_config={
            "freshness_days": 14,
            "row_count": 100,
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 1
    assert isinstance(collectors[0], ANOFMCollector)
    assert collectors[0].county_ids is None


def test_factory_builds_ashby_collectors_from_board_names() -> None:
    source = JobSource(
        name="ashby",
        type=SourceType.public_api,
        collection_config={
            "board_names": ["ashby", "acme"],
            "include_compensation": True,
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 2
    assert all(isinstance(collector, AshbyCollector) for collector in collectors)
    assert [collector.board_name for collector in collectors] == ["ashby", "acme"]
    assert all(collector.include_compensation is True for collector in collectors)


def test_factory_rejects_invalid_anofm_county_ids() -> None:
    source = JobSource(
        name="anofm",
        type=SourceType.public_api,
        collection_config={
            "county_ids": [2, "bad"],
            "freshness_days": 14,
            "row_count": 100,
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_invalid_anofm_freshness_days() -> None:
    source = JobSource(
        name="anofm",
        type=SourceType.public_api,
        collection_config={
            "county_ids": [2],
            "freshness_days": 0,
            "row_count": 100,
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_invalid_anofm_row_count() -> None:
    source = JobSource(
        name="anofm",
        type=SourceType.public_api,
        collection_config={
            "county_ids": [2],
            "freshness_days": 14,
            "row_count": -1,
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_invalid_lever_site_names() -> None:
    source = JobSource(
        name="lever",
        type=SourceType.public_api,
        collection_config={
            "site_names": [],
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_unsupported_source_configuration() -> None:
    source = JobSource(
        name="unknown-provider",
        type=SourceType.public_api,
        collection_config={},
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_invalid_greenhouse_board_tokens() -> None:
    source = JobSource(
        name="greenhouse",
        type=SourceType.career_page,
        collection_config={
            "board_tokens": [],
            "include_content": True,
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)
