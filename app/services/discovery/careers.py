from __future__ import annotations

import asyncio
import base64
import csv
import html
import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Final
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import httpx

from app.core.config import Settings

DEFAULT_USER_AGENT: Final[str] = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36"
)
DEFAULT_SEARCH_URL: Final[str] = "https://www.bing.com/search"
CAREER_KEYWORDS: Final[tuple[str, ...]] = (
    "/careers",
    "/career",
    "/jobs",
    "/job-search",
    "/work-with-us",
    "/opportunities",
)
BLOCKED_HOST_TOKENS: Final[tuple[str, ...]] = (
    "linkedin.",
    "indeed.",
    "glassdoor.",
    "ziprecruiter.",
    "jooble.",
    "monster.",
    "ejobs.",
    "bestjobs.",
    "hipo.",
    "undelucram.",
    "facebook.",
    "instagram.",
    "youtube.",
    "wikipedia.",
)
REQUEST_DELAY_SECONDS: Final[float] = 0.35
MAX_SEARCH_RESULTS: Final[int] = 8
MAX_DISCOVERY_STEPS: Final[int] = 3


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str


@dataclass(frozen=True)
class ATSDetection:
    ats: str
    detection_method: str
    evidence: str
    confidence: str


@dataclass(frozen=True)
class PageFetchResult:
    requested_url: str
    final_url: str
    status_code: int | None
    text: str
    notes: str


@dataclass(frozen=True)
class CompanyDiscoveryResult:
    company: str
    search_result_url: str
    careers_url: str
    final_url: str
    detected_ats: str
    detection_method: str
    evidence: str
    confidence: str
    http_status: str
    notes: str


class SearchResultsParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[SearchResult] = []
        self._current_href: str | None = None
        self._text_parts: list[str] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        if tag != "a":
            return
        attr_map = dict(attrs)
        href = attr_map.get("href")
        if href:
            self._current_href = href
            self._text_parts = []

    def handle_data(self, data: str) -> None:
        if self._current_href is not None:
            self._text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or self._current_href is None:
            return

        title = " ".join(part.strip() for part in self._text_parts).strip()
        href = _normalize_duckduckgo_result_url(self._current_href)
        self._current_href = None
        self._text_parts = []

        if not href or not href.startswith(("http://", "https://")):
            return
        if not title:
            title = href
        self.results.append(SearchResult(title=title, url=href))


def _parse_bing_results(content: str) -> list[SearchResult]:
    pattern = re.compile(
        r'<li class="b_algo".*?<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )
    results: list[SearchResult] = []
    for href, raw_title in pattern.findall(content):
        href = html.unescape(href)
        title = _normalize_whitespace(html.unescape(re.sub(r"<.*?>", " ", raw_title)))
        results.append(
            SearchResult(
                title=title,
                url=_normalize_duckduckgo_result_url(href),
            )
        )
    return results


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.iframes: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attr_map = dict(attrs)
        href = attr_map.get("href")
        src = attr_map.get("src")
        data_src = attr_map.get("data-src")
        if tag == "a" and href:
            self.links.append(href)
        elif tag == "iframe":
            if src:
                self.iframes.append(src)
            if data_src:
                self.iframes.append(data_src)
        elif tag == "script":
            if src:
                self.scripts.append(src)


ATS_PATTERNS: Final[dict[str, tuple[str, ...]]] = {
    "Ashby": ("jobs.ashbyhq.com",),
    "Greenhouse": ("boards.greenhouse.io", "job-boards.greenhouse.io"),
    "Lever": ("jobs.lever.co",),
    "Workday": ("myworkdayjobs.com",),
    "SmartRecruiters": ("jobs.smartrecruiters.com",),
    "Workable": ("apply.workable.com",),
    "iCIMS": ("careers.icims.com", "jobs.icims.com"),
    "SAP SuccessFactors": ("jobs.sap.com", "career5.successfactors.eu"),
    "BambooHR": ("bamboohr.com/careers", "bamboohr.com/jobs"),
    "Oracle Taleo": ("taleo.net", "oraclecloud.com/hcmui/CandidateExperience"),
    "Recruitee": ("recruitee.com",),
    "Personio": ("jobs.personio.com",),
    "JazzHR": ("applytojob.com", "jobs.jazz.co"),
    "Breezy HR": ("breezy.hr",),
    "Jobvite": ("jobs.jobvite.com",),
    "Teamtailor": ("teamtailor.com",),
    "Recruiterbox": ("recruiterbox.com",),
    "Pinpoint": ("app.beapplied.com", "pinpointhq.com"),
    "Comeet": ("comeet.co", "applytojob.com/apply/"),
}


def _normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _normalize_duckduckgo_result_url(url: str) -> str:
    parsed = urlparse(url)
    if "bing.com" in parsed.netloc:
        encoded = parse_qs(parsed.query).get("u")
        if encoded:
            candidate = encoded[0]
            if candidate.startswith("a1"):
                candidate = candidate[2:]
            padding = "=" * ((4 - len(candidate) % 4) % 4)
            try:
                return base64.urlsafe_b64decode(candidate + padding).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return url
    if "duckduckgo.com" not in parsed.netloc:
        return url
    uddg = parse_qs(parsed.query).get("uddg")
    if not uddg:
        return url
    return unquote(uddg[0])


def _normalize_host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _host_is_blocked(host: str) -> bool:
    return any(token in host for token in BLOCKED_HOST_TOKENS)


def _has_career_keyword(value: str) -> bool:
    lowered = value.lower()
    return any(keyword in lowered for keyword in CAREER_KEYWORDS)


def detect_ats_from_url(url: str) -> ATSDetection | None:
    lowered = url.lower()
    for ats_name, patterns in ATS_PATTERNS.items():
        for pattern in patterns:
            if pattern.lower() in lowered:
                return ATSDetection(
                    ats=ats_name,
                    detection_method="url_pattern",
                    evidence=f"Matched URL pattern '{pattern}'",
                    confidence="HIGH",
                )
    return None


def detect_ats_from_html(html: str, base_url: str) -> ATSDetection | None:
    parser = LinkParser()
    parser.feed(html)

    candidates = [
        urljoin(base_url, candidate)
        for candidate in [*parser.iframes, *parser.scripts, *parser.links]
    ]
    for candidate in candidates:
        detection = detect_ats_from_url(candidate)
        if detection is None:
            continue
        method = "html_iframe_or_script"
        if candidate in parser.links:
            method = "html_link"
        return ATSDetection(
            ats=detection.ats,
            detection_method=method,
            evidence=f"Embedded reference to {candidate}",
            confidence="MEDIUM",
        )

    lower_html = html.lower()
    keyword_signatures = {
        "Greenhouse": "greenhouse.io/embed/job_board",
        "Lever": "lever.co",
        "Ashby": "ashbyhq.com",
        "Workday": "myworkdayjobs.com",
        "SmartRecruiters": "smartrecruiters.com",
        "Workable": "workable.com/j/",
    }
    for ats_name, signature in keyword_signatures.items():
        if signature in lower_html:
            return ATSDetection(
                ats=ats_name,
                detection_method="html_signature",
                evidence=f"Matched HTML signature '{signature}'",
                confidence="MEDIUM",
            )
    return None


def pick_best_search_result(
    company: str,
    results: list[SearchResult],
) -> SearchResult | None:
    ranked = rank_search_results(company, results)
    return None if not ranked else ranked[0][1]


def rank_search_results(
    company: str,
    results: list[SearchResult],
) -> list[tuple[int, SearchResult]]:
    if not results:
        return []

    company_tokens = {
        token
        for token in re.split(r"[^a-z0-9]+", company.lower())
        if len(token) >= 3 and token not in {"romania", "group", "bank", "the"}
    }
    normalized_company = " ".join(sorted(company_tokens))

    ranked: list[tuple[int, SearchResult]] = []
    for index, result in enumerate(results):
        host = _normalize_host(result.url)
        if not host:
            continue

        haystack = f"{host} {result.title.lower()} {result.url.lower()}"
        overlap_count = sum(1 for token in company_tokens if token in haystack)
        score = 0
        if _host_is_blocked(host):
            score -= 100
        if detect_ats_from_url(result.url) is not None:
            score += 50
        if _has_career_keyword(result.url) or _has_career_keyword(result.title):
            score += 30
        score += overlap_count * 15
        if normalized_company and normalized_company in haystack:
            score += 25
        if any(token and token in host for token in company_tokens):
            score += 15
        if len(company_tokens) >= 2 and overlap_count < 2:
            score -= 20
        elif overlap_count == 0:
            score -= 40
        score -= index

        ranked.append((score, result))

    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked


def _extract_career_links(html: str, base_url: str) -> list[str]:
    parser = LinkParser()
    parser.feed(html)

    candidates: list[str] = []
    for link in parser.links:
        absolute = urljoin(base_url, link)
        if not absolute.startswith(("http://", "https://")):
            continue
        if _has_career_keyword(absolute) or detect_ats_from_url(absolute) is not None:
            candidates.append(absolute)
    return candidates


class CompanyDiscoveryService:
    def __init__(
        self,
        *,
        settings: Settings,
        client: httpx.AsyncClient | None = None,
        request_delay_seconds: float = REQUEST_DELAY_SECONDS,
        search_url: str = DEFAULT_SEARCH_URL,
    ) -> None:
        self._settings = settings
        self._client = client
        self._request_delay_seconds = request_delay_seconds
        self._search_url = search_url

    async def discover_from_csv(
        self,
        *,
        input_path: Path,
        output_dir: Path,
    ) -> tuple[list[CompanyDiscoveryResult], Path, Path]:
        companies = self._read_companies(input_path)
        async with self._get_client() as client:
            results: list[CompanyDiscoveryResult] = []
            for index, company in enumerate(companies):
                if index > 0:
                    await asyncio.sleep(self._request_delay_seconds)
                results.append(await self.discover_company(company, client=client))

        output_dir.mkdir(parents=True, exist_ok=True)
        results_path = output_dir / "results.csv"
        summary_path = output_dir / "ats_summary.csv"
        self._write_results_csv(results_path, results)
        self._write_summary_csv(summary_path, results)
        return results, results_path, summary_path

    async def discover_company(
        self,
        company: str,
        *,
        client: httpx.AsyncClient,
    ) -> CompanyDiscoveryResult:
        try:
            search_results = await self.search_company(company, client=client)
        except httpx.HTTPError as exc:
            return CompanyDiscoveryResult(
                company=company,
                search_result_url="",
                careers_url="",
                final_url="",
                detected_ats="UNKNOWN",
                detection_method="search_error",
                evidence="",
                confidence="UNKNOWN",
                http_status="",
                notes=f"Search failed: {type(exc).__name__}",
            )

        if not search_results:
            return CompanyDiscoveryResult(
                company=company,
                search_result_url="",
                careers_url="",
                final_url="",
                detected_ats="UNKNOWN",
                detection_method="not_found",
                evidence="",
                confidence="UNKNOWN",
                http_status="",
                notes="No search results",
            )

        best_result = pick_best_search_result(company, search_results)
        ranked_results = rank_search_results(company, search_results)
        if best_result is None or not ranked_results:
            return CompanyDiscoveryResult(
                company=company,
                search_result_url="",
                careers_url="",
                final_url="",
                detected_ats="UNKNOWN",
                detection_method="not_found",
                evidence="",
                confidence="UNKNOWN",
                http_status="",
                notes="No acceptable search result",
            )

        chosen_result: SearchResult | None = None
        chosen_fetch: PageFetchResult | None = None
        chosen_detection: ATSDetection | None = None
        chosen_score: int | None = None

        for search_score, candidate in ranked_results[:5]:
            if _host_is_blocked(_normalize_host(candidate.url)):
                continue
            inspected = await self._resolve_careers_page(candidate.url, client=client)
            detection = self._detect_from_fetch(inspected)
            candidate_score = self._score_resolution_candidate(
                base_score=search_score,
                fetched=inspected,
                detection=detection,
            )
            if chosen_score is None or candidate_score > chosen_score:
                chosen_result = candidate
                chosen_fetch = inspected
                chosen_detection = detection
                chosen_score = candidate_score

        if chosen_result is None or chosen_fetch is None:
            return CompanyDiscoveryResult(
                company=company,
                search_result_url="",
                careers_url="",
                final_url="",
                detected_ats="UNKNOWN",
                detection_method="not_found",
                evidence="",
                confidence="UNKNOWN",
                http_status="",
                notes="No acceptable search result",
            )

        notes = chosen_fetch.notes

        if chosen_detection is None:
            confidence = "LOW" if chosen_fetch.final_url else "UNKNOWN"
            detected_ats = "UNKNOWN"
            detection_method = "unclassified"
            evidence = "No ATS signature found"
        else:
            confidence = chosen_detection.confidence
            detected_ats = chosen_detection.ats
            detection_method = chosen_detection.detection_method
            evidence = chosen_detection.evidence

        careers_url = chosen_fetch.requested_url or chosen_result.url
        if not chosen_fetch.final_url and not notes:
            notes = "Could not resolve careers page"

        return CompanyDiscoveryResult(
            company=company,
            search_result_url=chosen_result.url,
            careers_url=careers_url,
            final_url=chosen_fetch.final_url,
            detected_ats=detected_ats,
            detection_method=detection_method,
            evidence=evidence,
            confidence=confidence,
            http_status=(
                str(chosen_fetch.status_code) if chosen_fetch.status_code else ""
            ),
            notes=notes,
        )

    async def search_company(
        self,
        company: str,
        *,
        client: httpx.AsyncClient,
    ) -> list[SearchResult]:
        response = await client.get(
            self._search_url,
            params={"q": f"{company} careers jobs official"},
            follow_redirects=True,
        )
        response.raise_for_status()
        parsed_url = urlparse(self._search_url)
        parsed_results = []
        if "bing.com" in parsed_url.netloc:
            parsed_results = _parse_bing_results(response.text)
        if not parsed_results:
            parser = SearchResultsParser()
            parser.feed(response.text)
            parsed_results = parser.results

        deduped: list[SearchResult] = []
        seen: set[str] = set()
        for result in parsed_results:
            normalized = result.url.strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            deduped.append(
                SearchResult(
                    title=_normalize_whitespace(result.title),
                    url=normalized,
                )
            )
            if len(deduped) >= MAX_SEARCH_RESULTS:
                break
        return deduped

    async def _resolve_careers_page(
        self,
        initial_url: str,
        *,
        client: httpx.AsyncClient,
    ) -> PageFetchResult:
        current_url = initial_url
        last_fetch = PageFetchResult(
            requested_url=initial_url,
            final_url="",
            status_code=None,
            text="",
            notes="",
        )

        for _ in range(MAX_DISCOVERY_STEPS):
            fetched = await self.fetch_page(current_url, client=client)
            last_fetch = fetched
            if (
                not fetched.final_url
                or fetched.status_code is None
                or fetched.status_code >= 400
            ):
                return fetched

            direct_detection = detect_ats_from_url(fetched.final_url)
            if direct_detection is not None:
                return fetched

            if _has_career_keyword(fetched.final_url) and not _host_is_blocked(
                _normalize_host(fetched.final_url)
            ):
                return fetched

            candidate_links = _extract_career_links(fetched.text, fetched.final_url)
            next_url = self._pick_follow_up_link(fetched.final_url, candidate_links)
            if not next_url or next_url == current_url:
                return fetched
            current_url = next_url

        return last_fetch

    def _pick_follow_up_link(self, base_url: str, links: list[str]) -> str | None:
        base_host = _normalize_host(base_url)
        best: tuple[int, str] | None = None
        for link in links:
            host = _normalize_host(link)
            if not host or _host_is_blocked(host):
                continue

            score = 0
            if detect_ats_from_url(link) is not None:
                score += 40
            if _has_career_keyword(link):
                score += 20
            if (
                host == base_host
                or host.endswith(f".{base_host}")
                or base_host.endswith(f".{host}")
            ):
                score += 15

            if best is None or score > best[0]:
                best = (score, link)
        return None if best is None else best[1]

    async def fetch_page(
        self,
        url: str,
        *,
        client: httpx.AsyncClient,
    ) -> PageFetchResult:
        try:
            response = await client.get(url, follow_redirects=True)
        except httpx.HTTPError as exc:
            return PageFetchResult(
                requested_url=url,
                final_url="",
                status_code=None,
                text="",
                notes=f"Fetch failed: {type(exc).__name__}",
            )

        content_type = response.headers.get("content-type", "")
        text = (
            response.text if "html" in content_type or "text/" in content_type else ""
        )
        notes = ""
        if response.status_code >= 400:
            notes = f"HTTP {response.status_code}"
        elif not text:
            notes = "Non-HTML or empty response"

        return PageFetchResult(
            requested_url=url,
            final_url=str(response.url),
            status_code=response.status_code,
            text=text,
            notes=notes,
        )

    def _score_resolution_candidate(
        self,
        *,
        base_score: int,
        fetched: PageFetchResult,
        detection: ATSDetection | None,
    ) -> int:
        score = base_score
        if fetched.notes.startswith("Fetch failed"):
            return score - 200
        if fetched.status_code is not None and 200 <= fetched.status_code < 400:
            score += 20
        if fetched.final_url and not _host_is_blocked(
            _normalize_host(fetched.final_url)
        ):
            score += 15
        if fetched.final_url and _has_career_keyword(fetched.final_url):
            score += 20
        if detection is not None:
            if detection.confidence == "HIGH":
                score += 100
            elif detection.confidence == "MEDIUM":
                score += 60
        return score

    def _detect_from_fetch(self, fetched: PageFetchResult) -> ATSDetection | None:
        direct_detection = detect_ats_from_url(fetched.final_url)
        if direct_detection is not None:
            return direct_detection
        if not fetched.text:
            return None
        return detect_ats_from_html(fetched.text, fetched.final_url)

    def _read_companies(self, input_path: Path) -> list[str]:
        with input_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            return [row["company"].strip() for row in reader if row.get("company")]

    def _write_results_csv(
        self,
        path: Path,
        results: list[CompanyDiscoveryResult],
    ) -> None:
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=[
                    "company",
                    "search_result_url",
                    "careers_url",
                    "final_url",
                    "detected_ats",
                    "detection_method",
                    "evidence",
                    "confidence",
                    "http_status",
                    "notes",
                ],
            )
            writer.writeheader()
            for result in results:
                writer.writerow(result.__dict__)

    def _write_summary_csv(
        self,
        path: Path,
        results: list[CompanyDiscoveryResult],
    ) -> None:
        grouped: dict[str, list[str]] = {}
        for result in results:
            grouped.setdefault(result.detected_ats, []).append(result.company)

        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["ats", "company_count", "companies"],
            )
            writer.writeheader()
            for ats_name in sorted(grouped):
                companies = sorted(grouped[ats_name])
                writer.writerow(
                    {
                        "ats": ats_name,
                        "company_count": len(companies),
                        "companies": " | ".join(companies),
                    }
                )

    def summarize_results(
        self,
        results: list[CompanyDiscoveryResult],
    ) -> dict[str, object]:
        confidence_counts = Counter(result.confidence for result in results)
        ats_counts = Counter(
            result.detected_ats
            for result in results
            if result.detected_ats and result.detected_ats != "UNKNOWN"
        )
        not_found = sum(1 for result in results if result.notes == "No search results")
        fetch_failed = sum(
            1 for result in results if result.notes.startswith("Fetch failed")
        )
        successfully_resolved = sum(1 for result in results if result.final_url)
        unresolved_companies = [
            result.company
            for result in results
            if not result.final_url or result.confidence == "UNKNOWN"
        ]
        return {
            "total_companies": len(results),
            "successfully_resolved": successfully_resolved,
            "high_confidence": confidence_counts.get("HIGH", 0),
            "medium_confidence": confidence_counts.get("MEDIUM", 0),
            "low_confidence": confidence_counts.get("LOW", 0),
            "unknown_confidence": confidence_counts.get("UNKNOWN", 0),
            "not_found": not_found,
            "fetch_failed": fetch_failed,
            "ats_counts": dict(sorted(ats_counts.items())),
            "unresolved_companies": unresolved_companies,
        }

    def _get_client(self) -> httpx.AsyncClient | _ManagedAsyncClient:
        if self._client is not None:
            return _ManagedAsyncClient(self._client)

        timeout = self._settings.collection_http_timeout_seconds
        headers = {"User-Agent": DEFAULT_USER_AGENT}
        return httpx.AsyncClient(timeout=timeout, headers=headers)


class _ManagedAsyncClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def __aenter__(self) -> httpx.AsyncClient:
        return self._client

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None
