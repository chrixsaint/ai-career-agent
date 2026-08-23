from __future__ import annotations

import asyncio
from pathlib import Path
from typing import NoReturn
from uuid import uuid4

import httpx
import pytest

from app.cli.assistance import _build_parser, _resolve_snapshot, main
from app.models.company import Company
from app.models.job import Job
from app.models.job_source import JobSource, SourceType
from app.services.assistance.job_input_resolver import (
    JobInputError,
    JobInputResolver,
    _VisibleTextParser,
)

_DESCRIPTION = (
    "Role: Backend Engineer\n"
    "Company: Example Health\n"
    "Build Python APIs with PostgreSQL and communicate with the team."
)


def test_description_file_resolves_snapshot_and_extracts_requirements(
    tmp_path: Path,
) -> None:
    path = tmp_path / "job.txt"
    path.write_text(_DESCRIPTION, encoding="utf-8")

    snapshot = JobInputResolver().from_description_file(path)
    assert snapshot.company == "Example Health"
    assert snapshot.job_title == "Backend Engineer"
    assert snapshot.requirements.technologies
    assert snapshot.requirements.responsibilities


def test_description_file_preserves_overrides(tmp_path: Path) -> None:
    path = tmp_path / "job.txt"
    path.write_text(_DESCRIPTION, encoding="utf-8")

    snapshot = JobInputResolver().from_description_file(
        path,
        company="Override Company",
        job_title="Override Role",
    )

    assert snapshot.company == "Override Company"
    assert snapshot.job_title == "Override Role"


def test_description_file_preserves_structured_vacancy_text(tmp_path: Path) -> None:
    path = tmp_path / "pastry-maker.md"
    path.write_text(
        "JOB TITLE: PASTRY MAKER\n\nDESCRIPTION\n"
        "Prepares raw and auxiliary materials necessary for the manufacturing "
        "process. Weighs and doses ingredients according to recipes and "
        "technological sheets. Prepares doughs and fillings for pastry products. "
        "Checks the degree of baking of the products.",
        encoding="utf-8",
    )

    snapshot = JobInputResolver().from_description_file(
        path,
        company="Example Bakery",
        job_title="PASTRY MAKER",
    )

    assert (
        snapshot._structured_vacancy_markdown == snapshot.original_description
    )
    assert snapshot.requirements.responsibilities
    assert not snapshot.requirements.education_requirements


def test_empty_description_file_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "empty.md"
    path.write_text("   ", encoding="utf-8")

    with pytest.raises(JobInputError, match="description is empty"):
        JobInputResolver().from_description_file(path)


def test_database_job_resolves_snapshot_and_extracts_requirements(
    tmp_path: Path,
) -> None:
    job_id = uuid4()
    company = Company(name="Database Company")
    source = JobSource(name="test-source", type=SourceType.public_api)
    job = Job(
        id=job_id,
        fingerprint="database-fingerprint",
        title="Database Engineer",
        description="Build Python services and PostgreSQL data workflows.",
        job_url="https://example.com/database-job",
        company=company,
        source=source,
    )

    class FakeSession:
        async def scalar(self, statement: object) -> Job:
            assert statement is not None
            return job

    snapshot = asyncio.run(
        JobInputResolver().from_database_job(
            job_id,
            session=FakeSession(),  # type: ignore[arg-type]
        )
    )
    assert snapshot.id == str(job_id)
    assert snapshot.company == "Database Company"
    assert snapshot.source == "test-source"
    assert snapshot.requirements.technologies


def test_url_resolves_snapshot_and_extracts_requirements(
    tmp_path: Path,
) -> None:
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text=(
            "<html><head><title>Ignored Site Shell</title></head>"
            "<body><h1>URL Backend Engineer</h1>"
            "<script>do not use this text</script>"
            "<p>Build Python APIs with PostgreSQL.</p></body></html>"
        ),
        request=httpx.Request("GET", "https://example.com/job"),
    )

    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return response

    snapshot = asyncio.run(
        JobInputResolver().from_url(
            "https://example.com/job",
            client=FakeClient(),  # type: ignore[arg-type]
            company="URL Company",
        )
    )
    assert snapshot.company == "URL Company"
    assert snapshot.job_title == "URL Backend Engineer"
    assert "do not use this text" not in snapshot.original_description
    assert snapshot.requirements.responsibilities


def test_url_extracts_embedded_job_listing_from_generic_careers_page() -> None:
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text=(
            "<html><body>"
            "<h1>Jobs</h1>"
            "<p>We are currently hiring for the following positions:</p>"
            "<h2>Backend Engineer</h2>"
            "<p>Join our team at Acme Corp as a Backend Engineer.</p>"
            "<p>Your responsibilities will include developing new features, "
            "conducting code reviews for other developers, maintaining the "
            "platform and cloud infrastructure, debugging and fixing "
            "issues.</p>"
            "<p>Our tech stack includes Django, TypeScript, React, and "
            "AWS.</p>"
            "<p>&#169; 2026 Acme Corp Oy. All rights reserved.</p>"
            "</body></html>"
        ),
        request=httpx.Request("GET", "https://example.com/careers"),
    )

    class FakeSession:
        async def scalar(self, statement: object) -> None:
            return None

    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return response

    snapshot = asyncio.run(
        JobInputResolver().from_url(
            "https://example.com/careers",
            session=FakeSession(),  # type: ignore[arg-type]
            client=FakeClient(),  # type: ignore[arg-type]
        )
    )

    assert snapshot.job_title == "Backend Engineer"
    assert snapshot.company == "Acme Corp"
    assert any(
        "developing new features" in item.name.lower()
        for item in snapshot.requirements.responsibilities
    )
    assert any(item.name == "Django" for item in snapshot.requirements.technologies)
    assert any(item.name == "TypeScript" for item in snapshot.requirements.technologies)
    assert any(item.name == "React" for item in snapshot.requirements.technologies)


def test_url_extracts_company_from_self_identifying_employer_link() -> None:
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text=(
            "<h1>Software Developer</h1>"
            "<p><a href='/employers/example' title='Example Systems'>"
            "Example Systems</a></p><p>Develop software systems.</p>"
        ),
        request=httpx.Request("GET", "https://example.com/employer-job"),
    )

    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return response

    snapshot = asyncio.run(
        JobInputResolver().from_url(
            "https://example.com/employer-job",
            client=FakeClient(),  # type: ignore[arg-type]
        )
    )

    assert snapshot.company == "Example Systems"


def test_url_without_reliable_employer_keeps_external_company_fallback() -> None:
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text="<h1>Software Developer</h1><p>Develop software systems.</p>",
        request=httpx.Request("GET", "https://example.com/no-employer"),
    )

    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return response

    snapshot = asyncio.run(
        JobInputResolver().from_url(
            "https://example.com/no-employer",
            client=FakeClient(),  # type: ignore[arg-type]
        )
    )

    assert snapshot.company == "External Company"


def test_url_uses_matching_database_job_and_attaches_structure() -> None:
    url = "https://example.com/stored-job"
    job = Job(
        id=uuid4(),
        fingerprint="stored-url-fingerprint",
        title="Stored Database Title",
        description="Stored database description with Python requirements.",
        location="Stored Location",
        job_url=url,
        company=Company(name="Stored Company"),
        source=JobSource(name="stored-source", type=SourceType.public_api),
    )

    class FakeSession:
        async def scalar(self, statement: object) -> Job:
            return job

    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text=(
            "<h2>Responsibilities</h2><ul><li>Build systems</li>"
            "<li>Validate data</li></ul><p>Fetched text is auxiliary.</p>"
        ),
        request=httpx.Request("GET", url),
    )

    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return response

    snapshot = asyncio.run(
        JobInputResolver().from_url(
            url,
            session=FakeSession(),  # type: ignore[arg-type]
            client=FakeClient(),  # type: ignore[arg-type]
        )
    )
    assert snapshot.id == str(job.id)
    assert snapshot.job_title == "Stored Database Title"
    assert snapshot.company == "Stored Company"
    assert snapshot.location == "Stored Location"
    assert snapshot.job_url == url
    assert snapshot.original_description == job.description
    assert snapshot.requirements.technologies
    structured = getattr(snapshot, "_structured_vacancy_markdown", None)
    assert structured is not None
    assert "## Responsibilities" in structured
    assert "- Build systems" in structured
    assert "- Validate data" in structured
    assert "Fetched text is auxiliary." in structured


def test_url_without_database_match_uses_generic_extraction() -> None:
    requested_url = "https://example.com/new-job"
    stored_job = Job(
        id=uuid4(),
        fingerprint="different-url-fingerprint",
        title="Different Job",
        description="Different stored description.",
        job_url="https://example.com/other-job",
        company=Company(name="Stored Company"),
        source=JobSource(name="stored-source", type=SourceType.public_api),
    )
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text="<h1>Fetched Job</h1><p>Fetched description.</p>",
        request=httpx.Request("GET", requested_url),
    )

    class FakeSession:
        async def scalar(self, statement: object) -> None:
            return None

    class RecordingClient:
        calls = 0

        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            self.calls += 1
            return response

    client = RecordingClient()
    snapshot = asyncio.run(
        JobInputResolver().from_url(
            requested_url,
            session=FakeSession(),  # type: ignore[arg-type]
            client=client,  # type: ignore[arg-type]
        )
    )

    assert client.calls == 1
    assert snapshot.job_title == "Fetched Job"
    assert snapshot.original_description == "Fetched Job\nFetched description."
    assert snapshot.job_url == requested_url
    assert stored_job.job_url != requested_url


def test_url_parser_preserves_heading_and_list_structure() -> None:
    response = httpx.Response(
        200,
        headers={"content-type": "text/html"},
        text=(
            "<html><body>"
            "<h2>Key responsibilities</h2>"
            "<ul><li>Build AI systems</li><li>Validate datasets</li></ul>"
            "<p>Work with teams to ship production features.</p>"
            "</body></html>"
        ),
        request=httpx.Request("GET", "https://example.com/structured-job"),
    )

    class FakeSession:
        async def scalar(self, statement: object) -> None:
            return None

    class RecordingClient:
        async def get(self, *args: object, **kwargs: object) -> httpx.Response:
            return response

    snapshot = asyncio.run(
        JobInputResolver().from_url(
            "https://example.com/structured-job",
            session=FakeSession(),  # type: ignore[arg-type]
            client=RecordingClient(),  # type: ignore[arg-type]
            company="Structured Company",
        )
    )

    structured = getattr(snapshot, "_structured_vacancy_markdown", "")
    assert "## Key responsibilities" in structured
    assert "- Build AI systems" in structured
    assert "- Validate datasets" in structured
    assert "Work with teams to ship production features." in structured
    assert snapshot.original_description == (
        "Key responsibilities\nBuild AI systems\n"
        "Validate datasets\nWork with teams to ship production features."
    )


def test_structured_parser_preserves_generic_headings_and_paragraphs() -> None:
    parser = _VisibleTextParser()
    parser.feed(
        "<section><p><strong>What to build</strong></p>"
        "<p>Build useful systems for customers.</p>"
        "<p><b>Where you work</b></p></section>"
    )

    assert parser.to_markdown() == (
        "## What to build\n\nBuild useful systems for customers.\n\n## Where you work"
    )


def test_structured_parser_splits_emphasized_label_from_following_paragraph() -> None:
    parser = _VisibleTextParser()
    parser.feed(
        "<p><strong>First Section</strong><br>First paragraph.<br><br>"
        "<strong>Second Section</strong><br>Second paragraph.</p>"
    )

    assert parser.to_markdown() == (
        "## First Section\n\nFirst paragraph.\n\n## Second Section\n\nSecond paragraph."
    )


def test_structured_parser_preserves_unordered_list_items() -> None:
    parser = _VisibleTextParser()
    parser.feed("<ul><li>First responsibility</li><li>Second responsibility</li></ul>")

    assert parser.to_markdown() == "- First responsibility\n\n- Second responsibility"


def test_structured_parser_preserves_ordered_list_items() -> None:
    parser = _VisibleTextParser()
    parser.feed("<ol><li>First step</li><li>Second step</li></ol>")

    assert parser.to_markdown() == "1. First step\n\n1. Second step"


def test_structured_parser_preserves_inline_visible_text() -> None:
    parser = _VisibleTextParser()
    parser.feed(
        "<p>Use <strong>Python</strong>, <em>carefully</em>, "
        "and <a href='/docs'>documented APIs</a>.</p>"
    )

    assert parser.to_markdown() == "Use Python, carefully, and documented APIs."


def test_structured_parser_is_not_company_specific() -> None:
    parser = _VisibleTextParser()
    parser.feed(
        "<h3>Capabilities</h3><p>Support a regional team.</p>"
        "<ul><li>Coordinate delivery</li></ul>"
    )

    structured = parser.to_markdown()
    assert "## Capabilities" in structured
    assert "Support a regional team." in structured
    assert "- Coordinate delivery" in structured


def test_structured_parser_keeps_flat_description_compatible() -> None:
    parser = _VisibleTextParser()
    parser.feed(
        "<h2>Responsibilities</h2><ul><li>Build systems</li>"
        "<li>Review changes</li></ul><p>Work with teams.</p>"
    )

    assert "\n".join(parser.parts) == (
        "Responsibilities\nBuild systems\nReview changes\nWork with teams."
    )


def test_matching_database_job_with_empty_description_fails_clearly() -> None:
    job = Job(
        id=uuid4(),
        fingerprint="empty-description-fingerprint",
        title="Stored Job",
        description="   ",
        job_url="https://example.com/empty-job",
        company=Company(name="Stored Company"),
        source=JobSource(name="stored-source", type=SourceType.public_api),
    )

    class FakeSession:
        async def scalar(self, statement: object) -> Job:
            return job

    with pytest.raises(JobInputError, match="matching database job"):
        asyncio.run(
            JobInputResolver().from_url(
                job.job_url,
                session=FakeSession(),  # type: ignore[arg-type]
            )
        )


def test_cli_requires_exactly_one_primary_input() -> None:
    parser = _build_parser()
    args = parser.parse_args([])

    with pytest.raises(JobInputError):
        asyncio.run(_resolve_snapshot(args))

    with pytest.raises(SystemExit) as error:
        main([])
    assert error.value.code == 2


def test_cli_rejects_multiple_primary_inputs(tmp_path: Path) -> None:
    path = tmp_path / "job.txt"
    path.write_text(_DESCRIPTION, encoding="utf-8")
    parser = _build_parser()
    args = parser.parse_args(["--url", "https://example.com/job", str(path)])

    with pytest.raises(JobInputError):
        asyncio.run(_resolve_snapshot(args))


def test_cli_keeps_positional_local_file_compatibility(tmp_path: Path) -> None:
    path = tmp_path / "job.txt"
    path.write_text(_DESCRIPTION, encoding="utf-8")
    parser = _build_parser()
    args = parser.parse_args([str(path)])

    snapshot = asyncio.run(_resolve_snapshot(args))

    assert snapshot.source == "local_file"
    assert snapshot.job_title == "Backend Engineer"


def test_url_failure_explains_local_description_fallback() -> None:
    class FakeClient:
        async def get(self, *args: object, **kwargs: object) -> NoReturn:
            raise httpx.ConnectError("offline")

    with pytest.raises(JobInputError, match="local full-description file"):
        asyncio.run(
            JobInputResolver().from_url(
                "https://example.com/job",
                client=FakeClient(),  # type: ignore[arg-type]
            )
        )
