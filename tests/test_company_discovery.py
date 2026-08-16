from __future__ import annotations

import httpx
import pytest

from app.core.config import Settings
from app.services.discovery.careers import (
    CompanyDiscoveryService,
    SearchResult,
    detect_ats_from_html,
    detect_ats_from_url,
    pick_best_search_result,
)

pytestmark = pytest.mark.anyio


def _settings() -> Settings:
    return Settings(database_url="postgresql+asyncpg://user@/db")


def test_detect_ats_from_url_supports_known_platforms() -> None:
    assert detect_ats_from_url("https://jobs.ashbyhq.com/acme") is not None
    assert detect_ats_from_url("https://boards.greenhouse.io/example") is not None
    assert detect_ats_from_url("https://jobs.lever.co/acme") is not None
    assert (
        detect_ats_from_url("https://company.myworkdayjobs.com/en-US/careers")
        is not None
    )
    assert (
        detect_ats_from_url("https://jobs.smartrecruiters.com/Example/123") is not None
    )


def test_detect_ats_from_html_embedded_reference_returns_medium_confidence() -> None:
    detection = detect_ats_from_html(
        (
            "<html><body>"
            "<iframe src='https://jobs.lever.co/acme'></iframe>"
            "</body></html>"
        ),
        "https://acme.example/careers",
    )

    assert detection is not None
    assert detection.ats == "Lever"
    assert detection.confidence == "MEDIUM"


def test_detector_does_not_classify_without_sufficient_evidence() -> None:
    assert detect_ats_from_url("https://acme.example/careers") is None
    assert (
        detect_ats_from_html(
            "<html><body><h1>Careers</h1><a href='/jobs'>Jobs</a></body></html>",
            "https://acme.example/careers",
        )
        is None
    )


def test_pick_best_search_result_prefers_official_careers_over_third_party() -> None:
    result = pick_best_search_result(
        "Acme Romania",
        [
            SearchResult(
                title="Acme Romania Jobs on LinkedIn",
                url="https://www.linkedin.com/company/acme/jobs/",
            ),
            SearchResult(
                title="Acme Romania Careers",
                url="https://acme.example/careers",
            ),
        ],
    )

    assert result is not None
    assert result.url == "https://acme.example/careers"


async def test_discover_company_follows_redirect_to_detect_ats() -> None:
    search_html = (
        "<html><body>"
        "<a href='https://www.linkedin.com/jobs/acme'>LinkedIn</a>"
        "<a href='https://acme.example/careers'>Acme Careers</a>"
        "</body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host in {"html.duckduckgo.com", "www.bing.com"}:
            return httpx.Response(200, text=search_html)
        if request.url.host == "acme.example":
            return httpx.Response(
                302,
                headers={"Location": "https://jobs.ashbyhq.com/acme"},
            )
        if request.url.host == "jobs.ashbyhq.com":
            return httpx.Response(
                200,
                text="<html><body>Acme Jobs</body></html>",
                headers={"content-type": "text/html"},
            )
        raise AssertionError(f"Unexpected URL: {request.url}")

    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=True,
    )
    service = CompanyDiscoveryService(
        settings=_settings(),
        client=client,
        request_delay_seconds=0.0,
    )

    result = await service.discover_company("Acme Romania", client=client)

    assert result.search_result_url == "https://acme.example/careers"
    assert result.final_url == "https://jobs.ashbyhq.com/acme"
    assert result.detected_ats == "Ashby"
    assert result.confidence == "HIGH"

    await client.aclose()


async def test_discover_company_uses_html_embedded_ats_signal() -> None:
    search_html = (
        "<html><body>"
        "<a href='https://acme.example/careers'>Acme Careers</a>"
        "</body></html>"
    )
    careers_html = (
        "<html><body>"
        "<script src='https://boards.greenhouse.io/embed/job_board/js?for=acme'></script>"
        "</body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host in {"html.duckduckgo.com", "www.bing.com"}:
            return httpx.Response(200, text=search_html)
        if request.url.host == "acme.example":
            return httpx.Response(
                200,
                text=careers_html,
                headers={"content-type": "text/html"},
            )
        raise AssertionError(f"Unexpected URL: {request.url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = CompanyDiscoveryService(
        settings=_settings(),
        client=client,
        request_delay_seconds=0.0,
    )

    result = await service.discover_company("Acme Romania", client=client)

    assert result.detected_ats == "Greenhouse"
    assert result.confidence == "MEDIUM"
    assert result.final_url == "https://acme.example/careers"

    await client.aclose()


async def test_discover_company_returns_unknown_for_generic_official_page() -> None:
    search_html = (
        "<html><body>"
        "<a href='https://acme.example/careers'>Acme Careers</a>"
        "</body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host in {"html.duckduckgo.com", "www.bing.com"}:
            return httpx.Response(200, text=search_html)
        if request.url.host == "acme.example":
            return httpx.Response(
                200,
                text="<html><body><h1>Acme Careers</h1></body></html>",
                headers={"content-type": "text/html"},
            )
        raise AssertionError(f"Unexpected URL: {request.url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = CompanyDiscoveryService(
        settings=_settings(),
        client=client,
        request_delay_seconds=0.0,
    )

    result = await service.discover_company("Acme Romania", client=client)

    assert result.detected_ats == "UNKNOWN"
    assert result.confidence == "LOW"

    await client.aclose()


async def test_discover_company_reports_failed_http_request() -> None:
    search_html = (
        "<html><body>"
        "<a href='https://acme.example/careers'>Acme Careers</a>"
        "</body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host in {"html.duckduckgo.com", "www.bing.com"}:
            return httpx.Response(200, text=search_html)
        if request.url.host == "acme.example":
            raise httpx.ConnectError("boom", request=request)
        raise AssertionError(f"Unexpected URL: {request.url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = CompanyDiscoveryService(
        settings=_settings(),
        client=client,
        request_delay_seconds=0.0,
    )

    result = await service.discover_company("Acme Romania", client=client)

    assert result.detected_ats == "UNKNOWN"
    assert result.confidence == "UNKNOWN"
    assert result.notes.startswith("Fetch failed")

    await client.aclose()
