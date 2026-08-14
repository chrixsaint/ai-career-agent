from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_session
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard import DashboardService

SessionDep = Depends(get_session)
router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    session: AsyncSession = SessionDep,
) -> DashboardSummaryResponse:
    """Return aggregate recommendations and profile-level metrics."""
    service = DashboardService()
    return await service.get_summary(session=session)
