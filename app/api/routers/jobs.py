from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.models.job import EmploymentType
from app.schemas.jobs import JobBrowseResponse
from app.services.jobs import JobBrowseService

SessionDep = Depends(get_session)
router = APIRouter(tags=["jobs"])


@router.get("/jobs", response_model=JobBrowseResponse)
async def browse_jobs(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    location: Annotated[str | None, Query()] = None,
    employment_type: Annotated[EmploymentType | None, Query()] = None,
    profile_id: Annotated[UUID | None, Query()] = None,
    session: AsyncSession = SessionDep,
) -> JobBrowseResponse:
    """Return a paginated job list ordered by most recent posting date first."""
    service = JobBrowseService()
    return await service.browse_jobs(
        session=session,
        page=page,
        page_size=page_size,
        q=q,
        location=location,
        employment_type=employment_type,
        profile_id=profile_id,
    )
