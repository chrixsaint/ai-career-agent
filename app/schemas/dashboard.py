from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class RecommendationStatusSummary(BaseModel):
    """Aggregate metric of recommended jobs grouped by their active status."""

    status: str = Field(
        ...,
        description="The lifecycle status of the recommended job.",
    )
    count: int = Field(
        ...,
        description="Count of recommendations currently in this status.",
    )


class ProfileMetricSummary(BaseModel):
    """Summary of recommendations generated for a specific career profile."""

    profile_id: UUID = Field(
        ..., description="The unique identifier of the career profile."
    )
    profile_name: str = Field(..., description="The unique name of the career profile.")
    recommendations_count: int = Field(
        ..., description="Total recommendations generated for this profile."
    )
    average_relevance_score: float = Field(
        ...,
        description="The mathematical average score of matches under this profile.",
    )


class DashboardSummaryResponse(BaseModel):
    """The complete physical data contract representing user metrics."""

    total_discovered_jobs: int = Field(
        ...,
        description="The count of jobs with a status of 'discovered'.",
    )
    total_recommendations: int = Field(
        ..., description="The total count of rows in the recommendation table."
    )
    recommendations_by_status: list[RecommendationStatusSummary] = Field(
        ...,
        description="Breakdown of recommendations grouped by their job status.",
    )
    recommendations_by_profile: list[ProfileMetricSummary] = Field(
        ...,
        description="Breakdown of recommendation counts and score metrics by profile.",
    )
