from __future__ import annotations

from datetime import datetime, timezone

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Company, Job, JobSource, JobStatus
from app.models.job import EmploymentType, ExperienceLevel
from app.models.job_source import SourceType
from app.services.collection.exceptions import CollectionRequestError
from app.services.collection.job_retention import JobRetentionReport
from app.services.collection.models import RawJobCapture, RawJobSource
from app.services.collection.models import SourceType as RawSourceType
from app.services.collection.providers.ashby import AshbyCollector
from app.services.collection.providers.greenhouse import GreenhouseCollector
from app.services.collection.providers.jooble import JoobleCollector
from app.services.collection.providers.lever import LeverCollector
from app.services.collection.providers.recruitee import RecruiteeCollector
from app.services.collection.providers.sap_successfactors import (
    SAPSuccessFactorsCollector,
)
from app.services.collection.providers.workday import WorkdayCollector

pytestmark = pytest.mark.anyio


def test_sqlmodel_enums_use_existing_postgresql_enum_names() -> None:
    source_type = JobSource.__table__.c.type.type
    status_type = Job.__table__.c.status.type
    employment_type = Job.__table__.c.employment_type.type
    experience_type = Job.__table__.c.experience_level.type

    assert isinstance(source_type, postgresql.ENUM)
    assert source_type.name == "source_type"
    assert source_type.create_type is False
    assert source_type.enums == [item.value for item in SourceType]

    assert isinstance(status_type, postgresql.ENUM)
    assert status_type.name == "job_status"
    assert status_type.create_type is False
    assert status_type.enums == [item.value for item in JobStatus]

    assert isinstance(employment_type, postgresql.ENUM)
    assert employment_type.name == "employment_type"
    assert employment_type.create_type is False
    assert employment_type.enums == [item.value for item in EmploymentType]

    assert isinstance(experience_type, postgresql.ENUM)
    assert experience_type.name == "experience_level"
    assert experience_type.create_type is False
    assert experience_type.enums == [item.value for item in ExperienceLevel]


def _make_capture(index: int, *, same_company: str = "Example Labs") -> RawJobCapture:
    source = RawJobSource(
        name="greenhouse",
        type=RawSourceType.CAREER_PAGE,
        base_url="https://boards.greenhouse.io/clever",
        collected_at=datetime.now(timezone.utc),
    )
    return RawJobCapture(
        source=source,
        title=f"Platform Engineer {index}",
        company_name=same_company,
        job_url=f"https://jobs.example.com/{index}",
        location="Remote",
        description="Build system architecture.",
        remote_status=True,
        salary_text="$120k",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": str(index)},
    )


def _make_greenhouse_capture(token: str, index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="greenhouse",
            type=RawSourceType.CAREER_PAGE,
            base_url=f"https://boards.greenhouse.io/{token}",
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"Platform Engineer {token}-{index}",
        company_name="Example Labs",
        job_url=f"https://jobs.example.com/{token}/{index}",
        location="Remote",
        description="Build distributed systems.",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": f"{token}-{index}"},
    )


def _make_jooble_capture(index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="jooble",
            type=RawSourceType.PUBLIC_API,
            base_url="https://jooble.org/api/",
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"Jooble Engineer {index}",
        company_name="Jooble Labs",
        job_url=f"https://jobs.example.com/jooble/{index}",
        location="Bucharest",
        description="Curated by Jooble.",
        salary_text="$100k",
        raw_payload={"id": f"jooble-{index}"},
    )


def _make_lever_capture(index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="lever",
            type=RawSourceType.PUBLIC_API,
            base_url="https://api.lever.co/v0/postings/acme",
            provider_job_id=f"lever-{index}",
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"Lever Engineer {index}",
        company_name="acme",
        job_url=f"https://jobs.lever.co/acme/{index}",
        location="Remote",
        description="Lever sourced role.",
        remote_status=True,
        date_posted=None,
        raw_payload={"id": f"lever-{index}"},
    )


def _make_ashby_capture(index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="ashby",
            type=RawSourceType.PUBLIC_API,
            base_url="https://jobs.ashbyhq.com/ashby",
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"Ashby Engineer {index}",
        company_name="ashby",
        job_url=f"https://jobs.ashbyhq.com/ashby/{index}",
        location="Remote",
        description="Ashby sourced role.",
        remote_status=True,
        salary_text="$140k",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": f"ashby-{index}"},
    )


def _make_workday_capture(index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="workday",
            type=RawSourceType.CAREER_PAGE,
            base_url="https://lseg.wd3.myworkdayjobs.com/Careers",
            provider_job_id=f"R{index}",
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"Workday Engineer {index}",
        company_name="LSEG Romania",
        job_url=f"https://lseg.wd3.myworkdayjobs.com/Careers/job/Bucharest/Role_R{index}",
        location="Bucharest, Romania",
        description="Role collected from Workday.",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": f"R{index}"},
    )


def _make_recruitee_capture(index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="recruitee",
            type=RawSourceType.CAREER_PAGE,
            base_url="https://tbibankro.recruitee.com",
            provider_job_id=str(index),
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"Recruitee Role {index}",
        company_name="tbi bank",
        job_url=f"https://tbibankro.recruitee.com/o/role-{index}",
        location="Bucuresti, Romania",
        description="Role collected via Recruitee public API.",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": index},
    )


def _make_successfactors_capture(index: int) -> RawJobCapture:
    return RawJobCapture(
        source=RawJobSource(
            name="sap_successfactors",
            type=RawSourceType.CAREER_PAGE,
            base_url="https://jobs.sap.com",
            provider_job_id=str(index),
            collected_at=datetime.now(timezone.utc),
        ),
        title=f"SuccessFactors Role {index}",
        company_name="SAP Romania",
        job_url=f"https://jobs.sap.com/job/Walldorf-Role/{index}/",
        location="Walldorf, DE, 69190",
        description="Role collected via SuccessFactors public pages.",
        date_posted=datetime.now(timezone.utc),
        raw_payload={"id": index},
    )


async def _seed_source(
    session: AsyncSession,
    *,
    name: str,
    source_type: SourceType,
    collection_config: dict | None,
    base_url: str | None = None,
) -> JobSource:
    source = JobSource(
        name=name,
        type=source_type,
        base_url=base_url,
        collection_config=collection_config,
    )
    session.add(source)
    await session.flush()
    return source


@pytest.mark.anyio
async def test_stale_description_refresh_policy_preserves_identity(
    session: AsyncSession,
) -> None:
    from app.services.collection.orchestrator import (
        _persist_job,
        compute_fingerprint,
    )

    company = Company(name="Refresh Policy Company")
    source = await _seed_source(
        session,
        name="refresh-policy-source",
        source_type=SourceType.public_api,
        collection_config=None,
        base_url="https://example.com",
    )
    session.add(company)
    await session.flush()

    cases = [
        (
            None,
            "Responsibilities include supporting customers and resolving incidents.",
            True,
        ),
        (
            "We help the world run better",
            "Requirements include SQL and communication.",
            True,
        ),
        (
            "Responsibilities include supporting customers and resolving incidents.",
            "New substantive description.",
            False,
        ),
        (
            "Existing substantive description with requirements and responsibilities.",
            "Short",
            False,
        ),
        (None, None, False),
        ("Join our team", "Join our team", False),
    ]

    for index, (existing_description, incoming_description, should_update) in enumerate(
        cases
    ):
        title = f"Refresh Policy Job {index}"
        location = f"Location {index}"
        fingerprint = compute_fingerprint(title, company.name, location)
        existing = Job(
            fingerprint=fingerprint,
            title=title,
            description=existing_description,
            location=location,
            job_url=f"https://example.com/jobs/{index}",
            status=JobStatus.discovered,
            company_id=company.id,
            source_id=source.id,
        )
        session.add(existing)
        await session.flush()
        original_id = existing.id
        original_url = existing.job_url

        capture = _make_capture(index)
        capture = capture.model_copy(
            update={
                "title": title,
                "company_name": company.name,
                "location": location,
                "job_url": original_url,
                "description": incoming_description,
            }
        )
        changed = await _persist_job(
            job=capture,
            session=session,
            company=company,
            source=source,
        )
        refreshed = await session.get(Job, original_id)
        assert refreshed is not None
        assert changed is should_update
        assert refreshed.id == original_id
        assert refreshed.fingerprint == fingerprint
        assert refreshed.job_url == original_url
        assert refreshed.description == (
            incoming_description if should_update else existing_description
        )

        count = await session.scalar(
            sa.select(sa.func.count())
            .select_from(Job)
            .where(Job.fingerprint == fingerprint)
        )
        assert count == 1


async def test_ingestion_allows_none_optional_ats_fields(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
        base_url="https://boards.greenhouse.io",
    )
    await session.commit()

    source = RawJobSource(
        name="greenhouse",
        type=RawSourceType.CAREER_PAGE,
        base_url="https://boards.greenhouse.io/stripe",
        collected_at=datetime.now(timezone.utc),
    )

    async def fake_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        return [
            RawJobCapture(
                source=source,
                title="Senior Backend Engineer",
                company_name="Stripe",
                job_url="https://jobs.example.com/stripe-1",
                location="SF, NYC, SEA, CHI",
                description="Build the platform behind payments.",
                remote_status=None,
                salary_text=None,
                date_posted=None,
                raw_payload={"id": "stripe-1"},
            )
        ]

    GreenhouseCollector.fetch = fake_fetch

    result = await run_ingestion_pipeline(session)

    assert result == {
        "fetched": 1,
        "inserted": 1,
        "skipped": 0,
        "source_failures": 0,
        "expired_deleted": 0,
    }

    persisted = await session.scalar(
        sa.select(Job).where(Job.job_url == "https://jobs.example.com/stripe-1")
    )
    assert persisted is not None
    assert persisted.remote_status is None
    assert persisted.salary is None
    assert persisted.date_posted is None
    assert persisted.location == "SF, NYC, SEA, CHI"
    assert "payments" in (persisted.description or "")

    persisted.remote_status = False
    await session.flush()
    await session.refresh(persisted)
    assert persisted.remote_status is False


async def test_ingestion_persists_relational_models(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={
            "board_tokens": ["clever", "stripe"],
            "include_content": True,
        },
        base_url="https://boards.greenhouse.io",
    )
    await _seed_source(
        session,
        name="jooble",
        source_type=SourceType.public_api,
        collection_config={"keywords": "python", "location": "Romania"},
        base_url="https://jooble.org/api/",
    )
    await session.commit()

    async def fake_greenhouse_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        return [_make_greenhouse_capture(self.board_token, 1)]

    async def fake_jooble_fetch(self: JoobleCollector) -> list[RawJobCapture]:
        return [_make_jooble_capture(1)]

    GreenhouseCollector.fetch = fake_greenhouse_fetch
    JoobleCollector.fetch = fake_jooble_fetch

    result = await run_ingestion_pipeline(session)

    assert result == {
        "fetched": 3,
        "inserted": 3,
        "skipped": 0,
        "source_failures": 0,
        "expired_deleted": 0,
    }

    await session.close()

    factory = async_sessionmaker(
        bind=session.bind,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as fresh_session:
        company_count = await fresh_session.scalar(
            sa.select(sa.func.count()).select_from(Company)
        )
        source_count = await fresh_session.scalar(
            sa.select(sa.func.count()).select_from(JobSource)
        )
        job_count = await fresh_session.scalar(
            sa.select(sa.func.count()).select_from(Job)
        )

        assert company_count == 2
        assert source_count == 2
        assert job_count == 3

        job_rows = (await fresh_session.execute(sa.select(Job))).scalars().all()
        assert all(row.status == JobStatus.discovered for row in job_rows)


async def test_ingestion_idempotency_skips_duplicates(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["clever"], "include_content": True},
        base_url="https://boards.greenhouse.io",
    )
    await session.commit()

    async def fake_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        return [_make_capture(7), _make_capture(7)]

    GreenhouseCollector.fetch = fake_fetch

    first = await run_ingestion_pipeline(session)
    second = await run_ingestion_pipeline(session)

    assert first == {
        "fetched": 2,
        "inserted": 1,
        "skipped": 1,
        "source_failures": 0,
        "expired_deleted": 0,
    }
    assert second == {
        "fetched": 2,
        "inserted": 0,
        "skipped": 2,
        "source_failures": 0,
        "expired_deleted": 0,
    }

    job_count = await session.scalar(sa.select(sa.func.count()).select_from(Job))
    assert job_count == 1


async def test_ingestion_partial_failure_continues(session: AsyncSession) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
        base_url="https://boards.greenhouse.io",
    )
    await _seed_source(
        session,
        name="jooble",
        source_type=SourceType.public_api,
        collection_config={"keywords": "python", "location": "Romania"},
        base_url="https://jooble.org/api/",
    )
    await session.commit()

    async def fake_greenhouse_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        raise CollectionRequestError("simulated greenhouse failure")

    async def fake_jooble_fetch(self: JoobleCollector) -> list[RawJobCapture]:
        return [_make_jooble_capture(9)]

    GreenhouseCollector.fetch = fake_greenhouse_fetch
    JoobleCollector.fetch = fake_jooble_fetch

    result = await run_ingestion_pipeline(session)

    assert result == {
        "fetched": 1,
        "inserted": 1,
        "skipped": 0,
        "source_failures": 1,
        "expired_deleted": 0,
    }
    job_count = await session.scalar(sa.select(sa.func.count()).select_from(Job))
    assert job_count == 1


async def test_ingestion_persists_lever_with_unknown_date_posted(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection.orchestrator import run_ingestion_pipeline

    source = await _seed_source(
        session,
        name="lever",
        source_type=SourceType.public_api,
        collection_config={"site_names": ["acme"]},
        base_url="https://api.lever.co/v0/postings",
    )
    await session.commit()

    async def fake_lever_fetch(self: LeverCollector) -> list[RawJobCapture]:
        return [_make_lever_capture(1)]

    monkeypatch.setattr(LeverCollector, "fetch", fake_lever_fetch)

    result = await run_ingestion_pipeline(session, source_ids=[source.id])

    assert result == {
        "fetched": 1,
        "inserted": 1,
        "skipped": 0,
        "source_failures": 0,
        "expired_deleted": 0,
    }

    persisted = await session.scalar(
        sa.select(Job).where(Job.job_url == "https://jobs.lever.co/acme/1")
    )
    assert persisted is not None
    assert persisted.source_id == source.id
    assert persisted.date_posted is None


async def test_ingestion_persists_ashby_jobs_without_translation(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator
    from app.services.translation import service as translation_service

    await _seed_source(
        session,
        name="ashby",
        source_type=SourceType.public_api,
        collection_config={"board_names": ["ashby"]},
        base_url="https://jobs.ashbyhq.com/ashby",
    )
    await session.commit()

    async def fake_fetch(self: AshbyCollector) -> list[RawJobCapture]:
        return [_make_ashby_capture(1), _make_ashby_capture(1)]

    def raising_init(self: object, *args: object, **kwargs: object) -> None:
        _ = (self, args, kwargs)
        raise AssertionError("Translation service must not be constructed in refresh")

    monkeypatch.setattr(AshbyCollector, "fetch", fake_fetch)
    monkeypatch.setattr(
        translation_service.JobTitleTranslationService,
        "__init__",
        raising_init,
    )

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result == {
        "fetched": 2,
        "inserted": 1,
        "skipped": 1,
        "source_failures": 0,
        "expired_deleted": 0,
    }

    persisted = await session.scalar(
        sa.select(Job).where(Job.job_url == "https://jobs.ashbyhq.com/ashby/1")
    )
    assert persisted is not None
    assert persisted.title == "Ashby Engineer 1"
    assert persisted.title_translated is None

    job_count = await session.scalar(sa.select(sa.func.count()).select_from(Job))
    assert job_count == 1


async def test_ingestion_reports_expired_deleted_from_retention_cleanup(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
        base_url="https://boards.greenhouse.io",
    )
    await session.commit()

    async def fake_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        return [_make_greenhouse_capture("stripe", 1)]

    async def fake_retention(
        _: AsyncSession,
    ) -> JobRetentionReport:
        return JobRetentionReport(
            candidates=5,
            deleted=2,
            remaining_unknown_date=1,
            cutoff_utc=datetime(2026, 8, 1, 0, 0, 0),
        )

    monkeypatch.setattr(GreenhouseCollector, "fetch", fake_fetch)
    monkeypatch.setattr(
        orchestrator,
        "delete_jobs_older_than_retention_window",
        fake_retention,
    )

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result["fetched"] == 1
    assert result["inserted"] == 1
    assert result["skipped"] == 0
    assert result["source_failures"] == 0
    assert result["expired_deleted"] == 2


async def test_ingestion_does_not_invoke_translation_during_refresh(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator
    from app.services.translation import service as translation_service

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
        base_url="https://boards.greenhouse.io",
    )
    await session.commit()

    async def fake_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        capture = _make_greenhouse_capture("stripe", 11)
        return [capture.model_copy(update={"title": "Inginer software"})]

    def raising_init(self: object, *args: object, **kwargs: object) -> None:
        _ = (self, args, kwargs)
        raise AssertionError("Translation service must not be constructed in refresh")

    monkeypatch.setattr(GreenhouseCollector, "fetch", fake_fetch)
    monkeypatch.setattr(
        translation_service.JobTitleTranslationService,
        "__init__",
        raising_init,
    )

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result["inserted"] == 1
    persisted = await session.scalar(
        sa.select(Job).where(Job.job_url == "https://jobs.example.com/stripe/11")
    )
    assert persisted is not None
    assert persisted.title == "Inginer software"
    assert persisted.title_translated is None
    assert result["expired_deleted"] == 0


async def test_ingestion_persists_null_title_translated_for_new_jobs(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator

    await _seed_source(
        session,
        name="greenhouse",
        source_type=SourceType.career_page,
        collection_config={"board_tokens": ["stripe"], "include_content": True},
        base_url="https://boards.greenhouse.io",
    )
    await session.commit()

    async def fake_fetch(self: GreenhouseCollector) -> list[RawJobCapture]:
        capture = _make_greenhouse_capture("stripe", 12)
        return [capture.model_copy(update={"title": "Inginer software"})]

    monkeypatch.setattr(GreenhouseCollector, "fetch", fake_fetch)

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result["inserted"] == 1
    persisted = await session.scalar(
        sa.select(Job).where(Job.job_url == "https://jobs.example.com/stripe/12")
    )
    assert persisted is not None
    assert persisted.title == "Inginer software"
    assert persisted.title_translated is None


async def test_ingestion_workday_duplicate_records_are_skipped(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator

    await _seed_source(
        session,
        name="workday",
        source_type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "LSEG Romania",
                    "tenant": "lseg",
                    "site": "Careers",
                    "base_url": "https://lseg.wd3.myworkdayjobs.com/Careers",
                    "max_pages": 1,
                }
            ]
        },
        base_url="https://lseg.wd3.myworkdayjobs.com/Careers",
    )
    await session.commit()

    async def fake_workday_fetch(self: WorkdayCollector) -> list[RawJobCapture]:
        _ = self
        return [_make_workday_capture(123), _make_workday_capture(123)]

    monkeypatch.setattr(WorkdayCollector, "fetch", fake_workday_fetch)

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result == {
        "fetched": 2,
        "inserted": 1,
        "skipped": 1,
        "source_failures": 0,
        "expired_deleted": 0,
    }


async def test_ingestion_recruitee_duplicate_records_are_skipped(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator

    await _seed_source(
        session,
        name="recruitee",
        source_type=SourceType.career_page,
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
        base_url="https://tbibankro.recruitee.com",
    )
    await session.commit()

    async def fake_recruitee_fetch(self: RecruiteeCollector) -> list[RawJobCapture]:
        if self.company_name == "Veo":
            return []
        return [_make_recruitee_capture(10), _make_recruitee_capture(10)]

    monkeypatch.setattr(RecruiteeCollector, "fetch", fake_recruitee_fetch)

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result == {
        "fetched": 2,
        "inserted": 1,
        "skipped": 1,
        "source_failures": 0,
        "expired_deleted": 0,
    }


async def test_ingestion_successfactors_duplicate_records_are_skipped(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services.collection import orchestrator

    await _seed_source(
        session,
        name="sap_successfactors",
        source_type=SourceType.career_page,
        collection_config={
            "companies": [
                {
                    "company": "SAP Romania",
                    "careers_url": "https://jobs.sap.com",
                    "search_url": (
                        "https://jobs.sap.com/search/?q=&sortColumn="
                        "referencedate&sortDirection=desc"
                    ),
                    "page_size": 25,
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
        base_url="https://jobs.sap.com",
    )
    await session.commit()

    async def fake_successfactors_fetch(
        self: SAPSuccessFactorsCollector,
    ) -> list[RawJobCapture]:
        if self.company_name == "Lactalis Romania":
            return []
        return [
            _make_successfactors_capture(449524),
            _make_successfactors_capture(449524),
        ]

    monkeypatch.setattr(
        SAPSuccessFactorsCollector,
        "fetch",
        fake_successfactors_fetch,
    )

    result = await orchestrator.run_ingestion_pipeline(session)

    assert result == {
        "fetched": 2,
        "inserted": 1,
        "skipped": 1,
        "source_failures": 0,
        "expired_deleted": 0,
    }
