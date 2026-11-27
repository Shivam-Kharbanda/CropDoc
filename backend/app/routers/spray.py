"""Spray calculator: tank-wise quantities, cost, "is it worth it?" and the harvest lock."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..services.knowledge import SEVERITY_ORDER, get_knowledge_base
from ..services.spray import build_spray_plan

router = APIRouter(prefix="/spray", tags=["spray"])


class SprayPlanRequest(BaseModel):
    class_name: str = Field(max_length=120)
    severity_level: str = "Moderate"
    prefer_organic: bool = False
    area: float = Field(gt=0, le=10_000, description="Field size in `area_unit`.")
    area_unit: Literal["acre", "hectare", "kanal"] = "acre"
    tank_litres: float = Field(default=15.0, ge=1, le=2_000, description="Sprayer tank size.")
    water_l_per_acre: float = Field(default=200.0, ge=20, le=1_000, description="Spray volume per acre.")
    prices: Dict[str, float] = Field(default_factory=dict, description="Product name -> INR per kg or litre.")
    crop_value_per_acre: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    application_cost_per_acre: float = Field(default=0.0, ge=0, le=100_000, description="Labour/fuel per acre per round.")
    harvest_date: Optional[date] = None
    start_date: Optional[date] = None
    risk_score: Optional[float] = Field(default=None, ge=0, le=100)

    @field_validator("prices")
    @classmethod
    def _valid_prices(cls, value: Dict[str, float]) -> Dict[str, float]:
        if len(value) > 50:
            raise ValueError("Too many prices.")
        for name, price in value.items():
            if price is None or price < 0 or price > 1_000_000:
                raise ValueError(f"Price for {name!r} must be between 0 and 10 lakh.")
        return value


@router.post("/plan", summary="Quantities per tank, programme cost, economics and harvest safety")
async def spray_plan(payload: SprayPlanRequest) -> Dict[str, Any]:
    knowledge = get_knowledge_base()
    entry = knowledge.get(payload.class_name)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Unknown disease class '{payload.class_name}'.")
    if payload.severity_level not in SEVERITY_ORDER:
        raise HTTPException(status_code=422, detail="severity_level must be Healthy, Mild, Moderate or Severe.")

    today = date.today()
    start = payload.start_date or today
    if start < today - timedelta(days=1):
        raise HTTPException(status_code=422, detail="The first spray date cannot be in the past.")
    if payload.harvest_date and payload.harvest_date < today - timedelta(days=1):
        raise HTTPException(status_code=422, detail="The harvest date is in the past.")
    if payload.harvest_date and payload.harvest_date > today + timedelta(days=400):
        raise HTTPException(status_code=422, detail="The harvest date is more than a year away.")

    recommendation = knowledge.recommend(
        class_name=payload.class_name,
        severity_level=payload.severity_level,
        prefer_organic=payload.prefer_organic,
    )
    return build_spray_plan(
        recommendation,
        entry,
        area=payload.area,
        area_unit=payload.area_unit,
        tank_litres=payload.tank_litres,
        water_l_per_acre=payload.water_l_per_acre,
        prices=payload.prices,
        crop_value_per_acre=payload.crop_value_per_acre,
        application_cost_per_acre=payload.application_cost_per_acre,
        harvest_date=payload.harvest_date,
        start_date=start,
        risk_score=payload.risk_score,
        today=today,
    )
