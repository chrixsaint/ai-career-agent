from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CareerProfileJobLink, Company, Job, JobSource
from app.models.job import EmploymentType
from app.schemas.jobs import (
    JobBrowseItemResponse,
    JobBrowseResponse,
    JobCompanyResponse,
    JobSourceResponse,
)


class TerminalSort:
    newest = "newest"


class JobBrowseService:
    """Query and paginate jobs using the repository's existing SQLModel schema."""

    @staticmethod
    def _apply_location_filter(
        stmt: sa.Select[tuple[Job]],
        location: str | None,
    ) -> sa.Select[tuple[Job]]:
        if not location:
            return stmt

        return stmt.where(func.lower(Job.location).like(f"%{location.lower()}%"))

    @staticmethod
    def _normalize_cutoff_datetime(value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    async def browse_jobs(
        self,
        *,
        session: AsyncSession,
        page: int,
        page_size: int,
        q: str | None = None,
        location: str | None = None,
        employment_type: EmploymentType | None = None,
        profile_id: UUID | None = None,
    ) -> JobBrowseResponse:
        offset = (page - 1) * page_size

        base_stmt = select(Job)

        if profile_id is not None:
            base_stmt = base_stmt.join(
                CareerProfileJobLink,
                CareerProfileJobLink.job_id == Job.id,
            )
            base_stmt = base_stmt.where(CareerProfileJobLink.profile_id == profile_id)

        if q:
            base_stmt = base_stmt.where(
                func.to_tsvector("english", Job.description).op("@@")(
                    func.plainto_tsquery("english", q)
                )
            )

        base_stmt = self._apply_location_filter(base_stmt, location)

        if employment_type is not None:
            base_stmt = base_stmt.where(Job.employment_type == employment_type)

        total_stmt = select(func.count()).select_from(base_stmt.subquery())
        total = int((await session.execute(total_stmt)).scalar_one() or 0)

        stmt = (
            base_stmt.order_by(Job.date_posted.desc()).offset(offset).limit(page_size)
        )
        result = await session.execute(stmt)
        jobs = result.scalars().all()

        items = [
            JobBrowseItemResponse(
                id=job.id,
                created_at=job.created_at,
                updated_at=job.updated_at,
                title=job.title,
                description=job.description,
                location=job.location,
                remote_status=job.remote_status,
                salary=job.salary,
                date_posted=job.date_posted,
                deadline=job.deadline,
                job_url=job.job_url,
                status=job.status,
                company=JobCompanyResponse.model_validate(job.company.model_dump()),
                source=JobSourceResponse.model_validate(job.source.model_dump()),
            )
            for job in jobs
            if job.company is not None and job.source is not None
        ]

        total_pages = 0 if total == 0 else (total + page_size - 1) // page_size

        return JobBrowseResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def search_terminal_jobs(
        self,
        *,
        session: AsyncSession,
        query: str | None,
        location: str | None,
        posted_after_utc: datetime | None,
        added_after_utc: datetime | None,
        prefer_created_at_sort: bool,
        source_name: str | None,
        limit: int,
        sort: str | None,
    ) -> list[Job]:
        """Return read-only terminal search results with DB-layer filtering."""
        stmt = (
            select(Job)
            .join(Company, Company.id == Job.company_id)
            .join(JobSource, JobSource.id == Job.source_id)
        )

        if query:
            text_query = query.strip()
            if text_query:
                searchable_text = func.concat_ws(
                    " ",
                    func.coalesce(Job.title, ""),
                    func.coalesce(Job.description, ""),
                    func.coalesce(Company.name, ""),
                )
                stmt = stmt.where(
                    func.to_tsvector("english", searchable_text).op("@@")(
                        func.plainto_tsquery("english", text_query)
                    )
                )

        stmt = self._apply_location_filter(stmt, location)

        if source_name:
            stmt = stmt.where(func.lower(JobSource.name) == source_name.strip().lower())

        normalized_cutoff = self._normalize_cutoff_datetime(posted_after_utc)
        if normalized_cutoff is not None:
            stmt = stmt.where(Job.date_posted.is_not(None))
            stmt = stmt.where(Job.date_posted >= normalized_cutoff)

        if added_after_utc is not None:
            stmt = stmt.where(Job.created_at >= added_after_utc)

        if sort == TerminalSort.newest or (sort is None and not prefer_created_at_sort):
            stmt = stmt.order_by(
                Job.date_posted.is_(None).asc(),
                Job.date_posted.desc(),
                Job.created_at.desc(),
            )
        elif sort is None and prefer_created_at_sort:
            stmt = stmt.order_by(Job.created_at.desc())

        stmt = stmt.limit(limit)
        result = await session.execute(stmt)
        return result.scalars().all()
