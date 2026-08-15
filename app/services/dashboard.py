from __future__ import annotations

from uuid import UUID

from sqlalchemy import Column, MetaData, Numeric, String, Table, func, select
from sqlalchemy import Enum as SAEnum
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job import JobStatus
from app.schemas.dashboard import (
    DashboardSummaryResponse,
    ProfileMetricSummary,
    RecommendationStatusSummary,
)


class DashboardService:
    """Compute dashboard aggregates across the persisted recommendation datasets."""

    def __init__(self) -> None:
        metadata = MetaData()
        self.job_table = Table(
            "job",
            metadata,
            Column("id", String, primary_key=True),
            Column(
                "status",
                SAEnum(JobStatus, name="jobstatus", create_type=False),
                nullable=False,
            ),
        )
        self.recommendation_table = Table(
            "job_recommendation",
            metadata,
            Column("job_id", String, primary_key=True),
            Column("score", Numeric),
            Column("date_generated", String),
        )
        self.link_table = Table(
            "career_profile_job_link",
            metadata,
            Column("job_id", String, primary_key=True),
            Column("profile_id", String, primary_key=True),
        )
        self.profile_table = Table(
            "career_profile",
            metadata,
            Column("id", String, primary_key=True),
            Column("name", String, nullable=False),
        )

    async def get_total_discovered_jobs(
        self,
        session: AsyncSession,
    ) -> int:
        stmt = select(func.count(self.job_table.c.id)).where(
            self.job_table.c.status == "discovered"
        )
        result = await session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def get_total_recommendations(
        self,
        session: AsyncSession,
    ) -> int:
        stmt = select(func.count(self.recommendation_table.c.job_id))
        result = await session.execute(stmt)
        return int(result.scalar_one() or 0)

    async def get_recommendations_by_status(
        self,
        session: AsyncSession,
    ) -> list[RecommendationStatusSummary]:
        stmt = (
            select(
                self.job_table.c.status.label("status"),
                func.count(self.recommendation_table.c.job_id).label("count"),
            )
            .select_from(self.recommendation_table)
            .join(
                self.job_table,
                self.recommendation_table.c.job_id == self.job_table.c.id,
            )
            .group_by(self.job_table.c.status)
            .order_by(self.job_table.c.status.asc())
        )
        rows = (await session.execute(stmt)).mappings().all()

        return [
            RecommendationStatusSummary(
                status=(
                    row["status"].value
                    if isinstance(row["status"], JobStatus)
                    else str(row["status"])
                ),
                count=int(row["count"]),
            )
            for row in rows
        ]

    async def get_recommendations_by_profile(
        self,
        session: AsyncSession,
    ) -> list[ProfileMetricSummary]:
        stmt = (
            select(
                self.profile_table.c.id.label("profile_id"),
                self.profile_table.c.name.label("profile_name"),
                func.count(self.recommendation_table.c.job_id).label(
                    "recommendations_count"
                ),
                func.avg(self.recommendation_table.c.score).label(
                    "average_relevance_score"
                ),
            )
            .select_from(self.recommendation_table)
            .join(
                self.link_table,
                self.recommendation_table.c.job_id == self.link_table.c.job_id,
            )
            .join(
                self.profile_table,
                self.link_table.c.profile_id == self.profile_table.c.id,
            )
            .group_by(self.profile_table.c.id, self.profile_table.c.name)
            .order_by(
                func.count(self.recommendation_table.c.job_id).desc(),
                self.profile_table.c.name.asc(),
            )
        )
        rows = (await session.execute(stmt)).mappings().all()

        metrics: list[ProfileMetricSummary] = []
        for row in rows:
            raw_average = row["average_relevance_score"]
            average_value = float(raw_average) if raw_average is not None else 0.0
            profile_id = row["profile_id"]
            metrics.append(
                ProfileMetricSummary(
                    profile_id=UUID(str(profile_id)),
                    profile_name=str(row["profile_name"]),
                    recommendations_count=int(row["recommendations_count"]),
                    average_relevance_score=average_value,
                )
            )
        return metrics

    async def get_summary(
        self,
        session: AsyncSession,
    ) -> DashboardSummaryResponse:
        total_discovered_jobs = await self.get_total_discovered_jobs(session)
        total_recommendations = await self.get_total_recommendations(session)
        recommendations_by_status = await self.get_recommendations_by_status(session)
        recommendations_by_profile = await self.get_recommendations_by_profile(session)
        return DashboardSummaryResponse(
            total_discovered_jobs=total_discovered_jobs,
            total_recommendations=total_recommendations,
            recommendations_by_status=recommendations_by_status,
            recommendations_by_profile=recommendations_by_profile,
        )
