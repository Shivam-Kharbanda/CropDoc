"""Community outbreak map and early-warning alerts built from pooled scans."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from ..core.config import settings
from ..core.security import get_optional_user_id
from ..db.mongo import Database, get_database
from ..db.repositories import PredictionRepository, UserRepository
from ..services.knowledge import get_knowledge_base
from ..services.outbreaks import (
    EPS_KM,
    OUTBREAK_MIN_FARMS,
    build_clusters,
    combine_with_weather,
    is_reportable,
    nearby_alerts,
    valid_coordinates,
)
from ..services.risk import assess_spread_risk, classify_risk
from ..services.weather import WeatherUnavailable, weather_service

logger = logging.getLogger("cropdoc.outbreaks")
router = APIRouter(prefix="/outbreaks", tags=["outbreaks"])


async def _reports(database: Database, days: int) -> List[Dict[str, Any]]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    return await PredictionRepository(database).recent_reports(since)


@router.get("/map", summary="Disease hotspots reported by farmers")
async def outbreak_map(
    days: int = Query(default=14, ge=1, le=60),
    crop: Optional[str] = Query(default=None, max_length=40),
    user_id: Optional[str] = Depends(get_optional_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    reports = await _reports(database, days)
    if crop:
        reports = [r for r in reports if (r.get("crop") or "").casefold() == crop.casefold()]
    clusters = build_clusters(reports)

    mine: List[Dict[str, Any]] = []
    if user_id:
        # The farmer's own scans at their exact position - their data, shown only to them.
        for r in reports:
            if r.get("user_id") == user_id and valid_coordinates(r.get("latitude"), r.get("longitude")):
                mine.append(
                    {
                        "id": r["id"],
                        "lat": r["latitude"],
                        "lon": r["longitude"],
                        "label": r.get("label"),
                        "severity_level": r.get("severity_level"),
                        "created_at": r.get("created_at"),
                        "counted": is_reportable(r),
                    }
                )
    return {
        "days": days,
        "crop": crop,
        "clusters": clusters,
        "outbreaks": sum(1 for c in clusters if c["status"] == "outbreak"),
        "reports_counted": sum(c["reports"] for c in clusters),
        "mine": mine,
        "rules": {
            "cluster_distance_km": EPS_KM,
            "outbreak_min_farms": OUTBREAK_MIN_FARMS,
            "counts_only": "confident disease diagnoses with a location",
        },
    }


@router.get("/alerts", summary="Outbreak pressure around a farm, combined with the weather")
async def outbreak_alerts(
    latitude: Optional[float] = Query(default=None, ge=-90, le=90),
    longitude: Optional[float] = Query(default=None, ge=-180, le=180),
    location: Optional[str] = Query(default=None, max_length=120),
    radius_km: float = Query(default=25.0, ge=5, le=100),
    days: int = Query(default=14, ge=1, le=60),
    user_id: Optional[str] = Depends(get_optional_user_id),
    database: Database = Depends(get_database),
) -> Dict[str, Any]:
    place_name: Optional[str] = None
    if latitude is None or longitude is None:
        if latitude is not None or longitude is not None:
            raise HTTPException(status_code=422, detail="Send both latitude and longitude.")
        if not location and user_id:
            user = await UserRepository(database).get_by_id(user_id)
            location = (user or {}).get("farm_location")
        if not location:
            raise HTTPException(
                status_code=422,
                detail="Share your GPS location or enter your farm location to see nearby outbreaks.",
            )
        if not settings.weather_enabled:
            raise HTTPException(
                status_code=422,
                detail="Place names need the weather service to find coordinates - use the GPS button instead.",
            )
        try:
            latitude, longitude, place_name = await weather_service.geocode(location)
        except WeatherUnavailable as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - network trouble is not the farmer's fault
            logger.warning("Geocoding failed: %s", exc)
            raise HTTPException(status_code=503, detail="Could not look up that place right now. Try the GPS button.") from exc
    if not valid_coordinates(latitude, longitude):
        raise HTTPException(status_code=422, detail="Those coordinates are not a valid farm location.")

    reports = await _reports(database, days)
    alerts = nearby_alerts(reports, latitude, longitude, radius_km, exclude_user_id=user_id)

    weather_used = False
    weather_note: Optional[str] = None
    bundle = None
    if alerts and settings.weather_enabled:
        try:
            bundle = await weather_service.bundle(lat=latitude, lon=longitude)
            weather_used = True
            place_name = place_name or (bundle.get("current") or {}).get("location") or None
        except Exception as exc:  # noqa: BLE001 - alerts still work without weather
            logger.warning("Weather for outbreak alerts failed: %s", exc)
            weather_note = "Weather unavailable right now - scores use nearby reports only."
    elif alerts:
        weather_note = "Add an OpenWeather key to blend the local weather into these scores."

    knowledge = get_knowledge_base()
    for alert in alerts:
        weather_score = None
        entry = knowledge.get(alert["class_name"])
        if bundle and entry:
            try:
                risk = assess_spread_risk(entry, bundle["current"], bundle.get("daily"), "Moderate")
                if risk.get("applicable", True):
                    weather_score = risk.get("risk_score")
                    alert["weather_risk_level"] = risk.get("risk_level")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Risk scoring failed for %s: %s", alert["class_name"], exc)
        alert["weather_score"] = weather_score
        alert["pressure_score"] = combine_with_weather(alert["outbreak_score"], weather_score)
        alert["pressure_level"] = classify_risk(alert["pressure_score"])["level"]
        if entry:
            alert["prevention"] = (entry.get("prevention") or [])[:3]
            alert["spread_rate"] = entry.get("spread_rate")
    alerts.sort(key=lambda a: -a["pressure_score"])

    top = alerts[0] if alerts else None
    if top:
        headline = (
            f"{top['label']}: {top['reports']} report{'s' if top['reports'] != 1 else ''} from "
            f"{top['farms']} farm{'s' if top['farms'] != 1 else ''} within {round(radius_km)} km"
        )
    else:
        headline = f"No confident disease reports from other farms within {round(radius_km)} km in the last {days} days."

    return {
        "location": {"name": place_name, "lat": round(latitude, 4), "lon": round(longitude, 4)},
        "radius_km": radius_km,
        "days": days,
        "alerts": alerts,
        "headline": headline,
        "weather_used": weather_used,
        "weather_note": weather_note,
    }
