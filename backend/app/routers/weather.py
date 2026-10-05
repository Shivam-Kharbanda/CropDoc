"""Weather and disease-spread-risk endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from ..core.config import settings
from ..schemas.common import LocationModel, RiskResponse, WeatherResponse
from ..services.knowledge import get_knowledge_base
from ..services.risk import assess_spread_risk
from ..services.weather import WeatherUnavailable, weather_service

router = APIRouter(prefix="/weather", tags=["weather"])


def _unavailable(exc: WeatherUnavailable) -> HTTPException:
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.get("", response_model=WeatherResponse, summary="Current weather and 5-day forecast")
async def current_weather(
    location: Optional[str] = Query(default=None, description="Place name, e.g. 'Ludhiana,IN'."),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
) -> WeatherResponse:
    """Provide either a place name or a latitude/longitude pair."""
    if not location and (lat is None or lon is None):
        raise HTTPException(
            status_code=422,
            detail="Provide either 'location' or both 'lat' and 'lon'.",
        )
    try:
        bundle = await weather_service.bundle(place=location, lat=lat, lon=lon)
    except WeatherUnavailable as exc:
        raise _unavailable(exc) from exc

    return WeatherResponse(
        location=LocationModel(**bundle["location"]),
        current=bundle["current"],
        daily=bundle["daily"],
        forecast=bundle["forecast"],
    )


@router.get("/risk", response_model=RiskResponse, summary="Weather-driven spread risk for a disease")
async def spread_risk(
    class_name: str = Query(..., description="PlantVillage class, e.g. 'Tomato___Late_blight'."),
    location: Optional[str] = Query(default=None),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
    severity_level: str = Query(default="Moderate", pattern="^(Healthy|Mild|Moderate|Severe)$"),
) -> RiskResponse:
    """Score how favourable the weather is for this disease to spread.

    Returns today's risk index plus a five-day outlook and the best spray window.
    """
    knowledge = get_knowledge_base()
    entry = knowledge.get(class_name)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown disease class '{class_name}'. See GET /api/treatments for valid values.",
        )
    if not location and (lat is None or lon is None):
        raise HTTPException(
            status_code=422,
            detail="Provide either 'location' or both 'lat' and 'lon'.",
        )

    try:
        bundle = await weather_service.bundle(place=location, lat=lat, lon=lon)
    except WeatherUnavailable as exc:
        raise _unavailable(exc) from exc

    risk = assess_spread_risk(entry, bundle["current"], bundle.get("daily"), severity_level)

    return RiskResponse(
        class_name=class_name,
        disease=entry["disease"],
        crop=entry["crop"],
        severity_level=severity_level,
        location=LocationModel(**bundle["location"]),
        current=bundle["current"],
        risk=risk,
    )


@router.get("/status", summary="Whether weather features are configured")
async def weather_status() -> dict:
    """Lets the UI hide weather panels instead of showing broken ones."""
    return {
        "configured": settings.weather_enabled,
        "provider": "OpenWeather",
        "cache_seconds": settings.weather_cache_seconds,
        "hint": (
            None
            if settings.weather_enabled
            else "Set OPENWEATHER_API_KEY in backend/.env to enable weather and spread prediction."
        ),
    }
