"""Fields (plots): repeat scans of one crop plus a spray log - "is my spray working?"."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from datetime import date as Date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

from ..core.security import get_current_user_id
from ..db.mongo import Database, get_database
from ..db.repositories import (
    MAX_PLOTS_PER_USER,
    MAX_TREATMENTS_PER_PLOT,
    PlotRepository,
    PredictionRepository,
    new_id,
    utc_now,
)
from ..schemas.common import MessageResponse
from ..services.knowledge import get_knowledge_base
from ..services.tracking import analyse_trend

router = APIRouter(prefix="/plots", tags=["fields"])
assign_router = APIRouter(prefix="/history", tags=["fields"])


# --------------------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------------------
def _clean_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


class PlotCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    crop: Optional[str] = Field(default=None, max_length=40)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "crop", "notes")
    @classmethod
    def _clean(cls, value: Optional[str]) -> Optional[str]:
        return _clean_text(value)


class PlotUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=60)
    crop: Optional[str] = Field(default=None, max_length=40)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name", "crop", "notes")
    @classmethod
    def _clean(cls, value: Optional[str]) -> Optional[str]:
        return _clean_text(value)


class TreatmentCreate(BaseModel):
    date: Date
    product: str = Field(min_length=1, max_length=120)
    notes: Optional[str] = Field(default=None, max_length=300)

    @field_validator("product", "notes")
    @classmethod
    def _clean(cls, value: Optional[str]) -> Optional[str]:
        return _clean_text(value)


class PlotAssignment(BaseModel):
    plot_id: Optional[str] = Field(default=None, max_length=64)


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
def _validate_crop(crop: Optional[str]) -> Optional[str]:
    if crop is None:
        return None
    crops = {c.casefold(): c for c in get_knowledge_base().crops()}
    match = crops.get(crop.casefold())
    if match is None:
        raise HTTPException(status_code=422, detail=f"Unknown crop '{crop}'.")
    return match


def _public(plot: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in plot.items() if key not in {"user_id", "_id"}}


def _alternatives(class_name: Optional[str], last_product: Optional[str]) -> List[Dict[str, Any]]:
    """Products for the current disease with a different active ingredient from the last spray."""
    if not class_name:
        return []
    entry = get_knowledge_base().get(class_name)
    if not entry:
        return []
    chemicals = entry.get("chemical") or []
    used = (last_product or "").strip().casefold()

    def same_product(name: str) -> bool:
        name = (name or "").casefold()
        return bool(used and name and (name in used or used in name))

    used_ingredients = {
        (c.get("active_ingredient") or "").casefold() for c in chemicals if same_product(c.get("name"))
    } - {""}
    return [
        {
            "name": c.get("name"),
            "active_ingredient": c.get("active_ingredient"),
            "dose": c.get("dose"),
            "phi_days": c.get("phi_days"),
        }
        for c in chemicals
        if not same_product(c.get("name"))
        and (c.get("active_ingredient") or "").casefold() not in used_ingredients
    ][:4]


async def _summary(plot: Dict[str, Any], user_id: str, repo: PlotRepository, offset: int) -> Dict[str, Any]:
    scans = await repo.scans(plot["id"], user_id)
    trend = analyse_trend(scans, plot.get("treatments") or [], utc_offset_minutes=offset)
    latest = scans[-1] if scans else None
    return {
        **_public(plot),
        "scan_count": len(scans),
        "treatment_count": len(plot.get("treatments") or []),
        "latest_scan": (
            {
                "id": latest["id"],
                "created_at": latest.get("created_at"),
                "label": latest.get("label"),
                "severity_level": latest.get("severity_level"),
                "severity_percentage": latest.get("severity_percentage"),
                "is_healthy": latest.get("is_healthy"),
            }
            if latest
            else None
        ),
        "status": trend["status"],
        "headline": trend["headline"],
        "next_rescan_date": trend.get("next_rescan_date"),
    }


async def _require_plot(plot_id: str, user_id: str, repo: PlotRepository) -> Dict[str, Any]:
    plot = await repo.get(plot_id, user_id)
    if plot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field not found.")
    return plot


Offset = Query(default=0, ge=-720, le=840, description="Viewer's UTC offset in minutes (IST = 330).")


# --------------------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------------------
@router.get("", summary="Your fields with their latest status")
async def list_plots(
    utc_offset_minutes: int = Offset,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    repo = PlotRepository(database)
    plots = await repo.list_for_user(user_id)
    items = [await _summary(plot, user_id, repo, utc_offset_minutes) for plot in plots]
    return {"items": items, "total": len(items), "limit": MAX_PLOTS_PER_USER}


@router.post("", status_code=status.HTTP_201_CREATED, summary="Create a field")
async def create_plot(
    payload: PlotCreate,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    repo = PlotRepository(database)
    if not payload.name:
        raise HTTPException(status_code=422, detail="Give the field a name.")
    if await repo.count_for_user(user_id) >= MAX_PLOTS_PER_USER:
        raise HTTPException(status_code=409, detail=f"You can track at most {MAX_PLOTS_PER_USER} fields.")
    if await repo.name_taken(user_id, payload.name):
        raise HTTPException(status_code=409, detail="You already have a field with this name.")
    plot = await repo.create(user_id, payload.name, _validate_crop(payload.crop), payload.notes)
    return {**_public(plot), "scan_count": 0, "treatment_count": 0, "latest_scan": None,
            "status": "no_data", "headline": "No usable scans yet", "next_rescan_date": None}


@router.get("/{plot_id}", summary="One field: scans, spray log and the treatment verdict")
async def get_plot(
    plot_id: str,
    utc_offset_minutes: int = Offset,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    repo = PlotRepository(database)
    plot = await _require_plot(plot_id, user_id, repo)
    scans = await repo.scans(plot_id, user_id)
    trend = analyse_trend(scans, plot.get("treatments") or [], utc_offset_minutes=utc_offset_minutes)

    latest = trend.get("latest") or {}
    if trend["status"] == "worsening" and trend.get("last_treatment"):
        trend["alternatives"] = _alternatives(latest.get("class_name"), trend["last_treatment"].get("product"))

    crop_mismatch = None
    if plot.get("crop"):
        others = sorted({s.get("crop") for s in scans if s.get("crop") and s.get("crop") != plot["crop"]})
        if others:
            crop_mismatch = (
                f"This field is set to {plot['crop']} but some scans show {', '.join(others)}. "
                "Move those scans to the right field so the trend stays meaningful."
            )
    return {**_public(plot), "scan_count": len(scans), "trend": trend, "crop_mismatch": crop_mismatch}


@router.patch("/{plot_id}", summary="Rename a field or change its crop / notes")
async def update_plot(
    plot_id: str,
    payload: PlotUpdate,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    repo = PlotRepository(database)
    await _require_plot(plot_id, user_id, repo)
    sent = payload.model_dump(exclude_unset=True)
    changes: Dict[str, Any] = {}
    if "name" in sent:
        if not payload.name:
            raise HTTPException(status_code=422, detail="The field name cannot be empty.")
        if await repo.name_taken(user_id, payload.name, exclude_id=plot_id):
            raise HTTPException(status_code=409, detail="You already have a field with this name.")
        changes["name"] = payload.name
    if "crop" in sent:
        changes["crop"] = _validate_crop(payload.crop)
    if "notes" in sent:
        changes["notes"] = payload.notes
    plot = await repo.update(plot_id, user_id, changes)
    return _public(plot)


@router.delete("/{plot_id}", response_model=MessageResponse, summary="Delete a field (its scans are kept)")
async def delete_plot(
    plot_id: str,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> MessageResponse:
    if not await PlotRepository(database).delete(plot_id, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field not found.")
    return MessageResponse(message="Field deleted. Its scans are still in your history.")


@router.post("/{plot_id}/treatments", status_code=status.HTTP_201_CREATED, summary="Log a spray")
async def add_treatment(
    plot_id: str,
    payload: TreatmentCreate,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    repo = PlotRepository(database)
    plot = await _require_plot(plot_id, user_id, repo)
    if not payload.product:
        raise HTTPException(status_code=422, detail="Enter the product that was sprayed.")
    # One day of slack: the farmer's local date can be ahead of the server's UTC date.
    if payload.date > datetime.now(timezone.utc).date() + timedelta(days=1):
        raise HTTPException(status_code=422, detail="The spray date cannot be in the future.")
    if payload.date < date.today() - timedelta(days=366):
        raise HTTPException(status_code=422, detail="The spray date is more than a year ago.")
    treatments = list(plot.get("treatments") or [])
    if len(treatments) >= MAX_TREATMENTS_PER_PLOT:
        raise HTTPException(status_code=409, detail=f"A field can hold at most {MAX_TREATMENTS_PER_PLOT} sprays.")
    entry = {
        "id": new_id(),
        "date": payload.date.isoformat(),
        "product": payload.product,
        "notes": payload.notes,
        "created_at": utc_now().isoformat(),
    }
    treatments.append(entry)
    await repo.set_treatments(plot_id, user_id, treatments)
    return entry


@router.delete("/{plot_id}/treatments/{treatment_id}", response_model=MessageResponse, summary="Remove a spray")
async def delete_treatment(
    plot_id: str,
    treatment_id: str,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> MessageResponse:
    repo = PlotRepository(database)
    plot = await _require_plot(plot_id, user_id, repo)
    treatments = list(plot.get("treatments") or [])
    remaining = [t for t in treatments if t.get("id") != treatment_id]
    if len(remaining) == len(treatments):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Spray entry not found.")
    await repo.set_treatments(plot_id, user_id, remaining)
    return MessageResponse(message="Spray removed.")


@assign_router.put("/{prediction_id}/plot", summary="File a scan under a field (or remove it with null)")
async def assign_scan(
    prediction_id: str,
    payload: PlotAssignment,
    user_id: str = Depends(get_current_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    predictions = PredictionRepository(database)
    if await predictions.get(prediction_id, user_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scan not found.")
    plot_id = (payload.plot_id or "").strip() or None
    plot = None
    if plot_id:
        plot = await _require_plot(plot_id, user_id, PlotRepository(database))
    await predictions.set_plot(prediction_id, user_id, plot_id)
    return {"id": prediction_id, "plot_id": plot_id, "plot_name": plot.get("name") if plot else None}
