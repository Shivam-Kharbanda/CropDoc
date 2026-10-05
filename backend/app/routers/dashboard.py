"""Dashboard aggregates."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..core.security import get_current_user_id
from ..db.mongo import Database, get_database
from ..db.repositories import PredictionRepository
from ..schemas.prediction import DashboardResponse

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse, summary="Scan statistics for the signed-in farmer")
async def dashboard(
    days: int = Query(default=30, ge=1, le=365, description="Size of the trend window."),
    utc_offset_minutes: int = Query(
        default=0, ge=-720, le=840, description="Viewer's UTC offset (IST = 330) for daily buckets."
    ),
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> DashboardResponse:
    """Totals, healthy-vs-diseased split, top diseases, severity mix and a daily timeline."""
    stats = await PredictionRepository(database).dashboard_stats(
        user_id, days=days, utc_offset_minutes=utc_offset_minutes
    )
    return DashboardResponse(**stats)
