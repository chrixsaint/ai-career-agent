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
from app.services.collection.providers.recruitee import RecruiteeCollector
from app.services.collection.providers.sap_successfactors import (
    SAPSuccessFactorsCollector,
)
from app.services.collection.providers.workday import WorkdayCollector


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


def test_factory_builds_workday_collectors_for_nxp_lseg_and_ptc() -> None:
    source = JobSource(
        name="workday",
        type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "NXP Semiconductors Romania",
                    "tenant": "nxp",
                    "site": "careers",
                    "base_url": "https://nxp.wd3.myworkdayjobs.com/careers",
                    "applied_facets": {
                        "Location_Country": ["f2e609fe92974a55a05fc1cdc2852122"]
                    },
                    "max_pages": 2,
                },
                {
                    "company": "LSEG Romania",
                    "tenant": "lseg",
                    "site": "Careers",
                    "base_url": "https://lseg.wd3.myworkdayjobs.com/Careers",
                },
                {
                    "company": "PTC Romania",
                    "tenant": "ptc",
                    "site": "PTC",
                    "base_url": "https://ptc.wd1.myworkdayjobs.com/PTC",
                    "search_text": "Romania",
                },
            ]
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 3
    assert all(isinstance(collector, WorkdayCollector) for collector in collectors)
    assert [collector.company_name for collector in collectors] == [
        "NXP Semiconductors Romania",
        "LSEG Romania",
        "PTC Romania",
    ]
    assert [collector.tenant for collector in collectors] == ["nxp", "lseg", "ptc"]
    assert [collector.site for collector in collectors] == ["careers", "Careers", "PTC"]
    assert collectors[0].applied_facets == {
        "Location_Country": ["f2e609fe92974a55a05fc1cdc2852122"]
    }
    assert collectors[0].max_pages == 2
    assert collectors[2].search_text == "Romania"


def test_factory_builds_recruitee_collectors_for_tbi_and_veo() -> None:
    source = JobSource(
        name="recruitee",
        type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "tbi bank",
                    "subdomain": "tbibankro",
                    "careers_url": "https://tbibankro.recruitee.com",
                },
                {
                    "company": "Veo",
                    "subdomain": "veocareers",
                    "careers_url": "https://veocareers.recruitee.com",
                },
            ]
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 2
    assert all(isinstance(collector, RecruiteeCollector) for collector in collectors)
    assert [collector.company_name for collector in collectors] == ["tbi bank", "Veo"]
    assert [collector.subdomain for collector in collectors] == [
        "tbibankro",
        "veocareers",
    ]


def test_factory_builds_successfactors_collectors_for_sap_and_lactalis() -> None:
    source = JobSource(
        name="sap_successfactors",
        type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "SAP Romania",
                    "careers_url": "https://jobs.sap.com",
                    "search_url": (
                        "https://jobs.sap.com/search/?q=&sortColumn=referencedate"
                        "&sortDirection=desc"
                    ),
                    "page_size": 25,
                    "max_pages": 2,
                },
                {
                    "company": "Lactalis Romania",
                    "careers_url": "https://jobs.lactalisexperience.fr",
                    "search_url": (
                        "https://jobs.lactalisexperience.fr/search/?q=&"
                        "sortColumn=referencedate&sortDirection=desc"
                    ),
                    "page_size": 20,
                },
            ]
        },
    )

    collectors = CollectorFactory().build_collectors(source)

    assert len(collectors) == 2
    assert all(
        isinstance(collector, SAPSuccessFactorsCollector) for collector in collectors
    )
    assert [collector.company_name for collector in collectors] == [
        "SAP Romania",
        "Lactalis Romania",
    ]
    assert collectors[0].page_size == 25
    assert collectors[0].max_pages == 2
    assert collectors[1].page_size == 20


def test_factory_rejects_invalid_successfactors_companies_configuration() -> None:
    source = JobSource(
        name="sap_successfactors",
        type=SourceType.career_page,
        collection_config={"companies": []},
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_successfactors_company_with_missing_required_fields() -> None:
    source = JobSource(
        name="sap_successfactors",
        type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "SAP Romania",
                    "careers_url": "https://jobs.sap.com",
                }
            ]
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_invalid_recruitee_companies_configuration() -> None:
    source = JobSource(
        name="recruitee",
        type=SourceType.career_page,
        collection_config={"companies": []},
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_recruitee_company_with_missing_required_fields() -> None:
    source = JobSource(
        name="recruitee",
        type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "tbi bank",
                    "subdomain": "tbibankro",
                }
            ]
        },
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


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


def test_factory_rejects_invalid_workday_companies_configuration() -> None:
    source = JobSource(
        name="workday",
        type=SourceType.career_page,
        collection_config={"companies": []},
    )

    with pytest.raises(CollectionConfigurationError):
        CollectorFactory().build_collectors(source)


def test_factory_rejects_workday_company_with_missing_required_fields() -> None:
    source = JobSource(
        name="workday",
        type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "NXP Semiconductors Romania",
                    "tenant": "nxp",
                    "site": "careers",
                }
            ]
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
