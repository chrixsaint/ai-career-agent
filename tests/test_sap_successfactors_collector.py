from __future__ import annotations

import httpx
import pytest

from app.services.collection.exceptions import (
    CollectionRequestError,
    CollectionResponseError,
)
from app.services.collection.models import EmploymentType, RawJobCapture, SourceType
from app.services.collection.providers.sap_successfactors import (
    SAPSuccessFactorsCollector,
)

pytestmark = pytest.mark.anyio

SAP_SEARCH_HTML = """
<table id="searchresults">
  <tr class="data-row">
        <td class="colTitle">
            <span class="jobTitle hidden-phone">
                <a href="/job/Walldorf-Role/12345/" class="jobTitle-link">
                    Master - SAP AI Engineering Architect (f/m/d)
                </a>
            </span>
        </td>
        <td class="colLocation hidden-phone">
            <span class="jobLocation">Walldorf, DE, 69190</span>
        </td>
  </tr>
  <tr class="data-row">
        <td class="colTitle">
            <span class="jobTitle hidden-phone">
                <a href="/job/Bucharest-Engineer/22222/" class="jobTitle-link">
                    Platform Engineer
                </a>
            </span>
        </td>
        <td class="colLocation hidden-phone">
            <span class="jobLocation">Bucharest, RO, 010101</span>
        </td>
  </tr>
</table>
"""

SAP_DETAIL_HTML = """
<div class="jobDisplayShell" itemscope itemtype="http://schema.org/JobPosting">
  <span itemprop="jobLocation" itemscope itemtype="http://schema.org/Place">
    <span itemprop="address" itemscope itemtype="http://schema.org/PostalAddress">
      <meta itemprop="streetAddress" content="Walldorf, DE, 69190">
    </span>
  </span>
  <div class="jobTitle"><h1>Master - SAP AI Engineering Architect (f/m/d)</h1></div>
  <span itemprop="description" data-careersite-propertyid="description">
    <span class="jobdescription"><p>Build applied AI solutions for SAP.</p></span>
  </span>
    <p>
        Requisition ID: 449524 | Work Area: Consulting and Professional Services |
        Career Status: Professional | Employment Type: Regular Full Time |
        Additional Locations: #LI-Hybrid
    </p>
  <span class="joblayouttoken-label">Posted Date:</span></div></div></div></div>
    <div class="joblayouttoken">
        <span data-careersite-propertyid="date">Aug 16, 2026</span>
    </div>
  <span class="joblayouttoken-label">Employment Type:</span></div></div></div></div>
    <div class="joblayouttoken">
        <span data-careersite-propertyid="custom">Regular Full Time</span>
    </div>
  <span class="joblayouttoken-label">Work Area:</span></div></div></div></div>
    <div class="joblayouttoken">
        <span data-careersite-propertyid="custom">
            Consulting and Professional Services
        </span>
    </div>
  <span class="joblayouttoken-label">Career Status:</span></div></div></div></div>
    <div class="joblayouttoken">
        <span data-careersite-propertyid="custom">Professional</span>
    </div>
</div>
"""

SAP_SUBSTANTIVE_DETAIL_HTML = SAP_DETAIL_HTML.replace(
    "<p>Build applied AI solutions for SAP.</p>",
    (
        "<p><strong>What you'll build</strong><br>"
        "Support customers and investigate technical issues.</p>"
        "<p>Requirements: troubleshooting, communication, and SQL.</p>"
    ),
)

LACTALIS_SEARCH_HTML = """
<table id="searchresults">
  <tr class="data-row">
        <td class="colTitle">
            <span class="jobTitle hidden-phone">
                <a href="/job/Laval-LeadDev/67890/" class="jobTitle-link">
                    Chef de Projet Technique - LeadDev (H/F)
                </a>
            </span>
        </td>
        <td class="colLocation hidden-phone">
            <span class="jobLocation">Laval, France</span>
        </td>
        <td class="colShifttype hidden-phone">
            <span class="jobShifttype">Contrat à durée indéterminée</span>
        </td>
  </tr>
</table>
"""

LACTALIS_DETAIL_HTML = """
<div class="jobDisplayShell" itemscope itemtype="http://schema.org/JobPosting">
  <span itemprop="jobLocation" itemscope itemtype="http://schema.org/Place">
    <span itemprop="address" itemscope itemtype="http://schema.org/PostalAddress">
      <meta itemprop="streetAddress" content="Laval, France">
    </span>
  </span>
  <div class="jobTitle"><h1>Chef de Projet Technique - LeadDev (H/F)</h1></div>
  <span itemprop="description" data-careersite-propertyid="description">
        <span class="jobdescription">
            <p>Référence : 56337</p>
            <p>Concevoir et maintenir des plateformes techniques.</p>
        </span>
  </span>
    <p class="job-location">
        <span class="jobsegments">
            <br /><strong>Segment de l’offre d’emploi: </strong>
            <span itemprop="industry">HR, Java, Developer</span>
        </span>
    </p>
</div>
"""


def _collector(*, client: httpx.AsyncClient) -> SAPSuccessFactorsCollector:
    return SAPSuccessFactorsCollector(
        client=client,
        company_name="SAP Romania",
        careers_url="https://jobs.sap.com",
        search_url="https://jobs.sap.com/search/?q=&sortColumn=referencedate&sortDirection=desc",
        page_size=25,
        max_pages=1,
    )


async def test_successfactors_collector_fetch_returns_standardized_jobs() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://jobs.sap.com/search/"):
            return httpx.Response(status_code=200, text=SAP_SEARCH_HTML)
        if url == "https://jobs.sap.com/job/Walldorf-Role/12345/":
            return httpx.Response(status_code=200, text=SAP_DETAIL_HTML)
        if url == "https://jobs.sap.com/job/Bucharest-Engineer/22222/":
            return httpx.Response(
                status_code=200,
                text=SAP_DETAIL_HTML.replace(
                    "Walldorf, DE, 69190",
                    "Bucharest, RO, 010101",
                )
                .replace(
                    "Master - SAP AI Engineering Architect (f/m/d)",
                    "Platform Engineer",
                )
                .replace("449524", "449600"),
            )
        raise AssertionError(f"Unexpected URL: {url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert len(result) == 2
    first = result[0]
    assert isinstance(first, RawJobCapture)
    assert first.source.name == "sap_successfactors"
    assert first.source.type == SourceType.CAREER_PAGE
    assert first.source.provider_job_id == "449524"
    assert first.title == "Master - SAP AI Engineering Architect (f/m/d)"
    assert first.company_name == "SAP Romania"
    assert str(first.job_url) == "https://jobs.sap.com/job/Walldorf-Role/12345/"
    assert first.location == "Walldorf, DE, 69190"
    assert first.employment_type == EmploymentType.FULL_TIME
    assert first.description is not None
    assert "Build applied AI solutions" in first.description
    assert first.date_posted is not None
    assert first.date_posted.isoformat() == "2026-08-16T00:00:00+00:00"
    assert "Consulting and Professional Services" in first.tags
    assert "Professional" in first.tags

    await client.aclose()


def test_successfactors_description_preserves_substantive_job_content() -> None:
    collector = _collector(
        client=httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    status_code=200,
                    text=SAP_SUBSTANTIVE_DETAIL_HTML,
                )
            )
        )
    )

    description = collector._description(SAP_SUBSTANTIVE_DETAIL_HTML)

    assert description is not None
    assert description != "We help the world run better"
    assert "Support customers" in description
    assert "troubleshooting" in description
    assert "communication" in description
    assert "SQL" in description


async def test_successfactors_collector_supports_company_specific_configuration() -> (
    None
):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://jobs.lactalisexperience.fr/search/"):
            return httpx.Response(status_code=200, text=LACTALIS_SEARCH_HTML)
        if url == "https://jobs.lactalisexperience.fr/job/Laval-LeadDev/67890/":
            return httpx.Response(status_code=200, text=LACTALIS_DETAIL_HTML)
        raise AssertionError(f"Unexpected URL: {url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = SAPSuccessFactorsCollector(
        client=client,
        company_name="Lactalis Romania",
        careers_url="https://jobs.lactalisexperience.fr",
        search_url=(
            "https://jobs.lactalisexperience.fr/search/?q=&sortColumn="
            "referencedate&sortDirection=desc"
        ),
        page_size=20,
        max_pages=1,
    )

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].source.provider_job_id == "56337"
    assert result[0].company_name == "Lactalis Romania"
    assert result[0].location == "Laval, France"
    assert result[0].employment_type == EmploymentType.FULL_TIME
    assert result[0].date_posted is None
    assert "HR, Java, Developer" in result[0].tags

    await client.aclose()


async def test_successfactors_collector_handles_missing_optional_fields() -> None:
    empty_detail = (
        '<div class="jobDisplayShell"><div class="jobTitle">'
        "<h1>Support Specialist</h1></div></div>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith("https://jobs.sap.com/search/"):
            return httpx.Response(
                status_code=200,
                text=(
                    '<table id="searchresults"><tr class="data-row"><td '
                    'class="colTitle"><span class="jobTitle hidden-phone">'
                    '<a href="/job/Support/333/" class="jobTitle-link">'
                    "Support Specialist</a></span></td></tr></table>"
                ),
            )
        if url == "https://jobs.sap.com/job/Support/333/":
            return httpx.Response(status_code=200, text=empty_detail)
        raise AssertionError(f"Unexpected URL: {url}")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert len(result) == 1
    assert result[0].description is None
    assert result[0].location is None
    assert result[0].date_posted is None
    assert result[0].employment_type is None
    assert result[0].tags == []

    await client.aclose()


async def test_successfactors_collector_returns_empty_list_for_empty_results() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            text='<table id="searchresults"></table>',
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    result = await collector.fetch()

    assert result == []

    await client.aclose()


async def test_successfactors_collector_raises_request_error_on_http_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=500, text="server error")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    with pytest.raises(CollectionRequestError):
        await collector.fetch_raw_data()

    await client.aclose()


async def test_successfactors_collector_raises_for_malformed_response_shape() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code=200, text="<html><body>broken</body></html>")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    collector = _collector(client=client)

    with pytest.raises(CollectionResponseError):
        await collector.fetch_raw_data()

    await client.aclose()
