"""The core endpoint: upload a leaf photograph, get a full diagnosis.

One request performs the whole synopsis pipeline:

1. validate the upload,
2. classify the disease with confidence (EfficientNet-B0 / ResNet50),
3. estimate severity from the lesion area (OpenCV),
4. optionally localise leaves (YOLOv11),
5. build a severity-aware treatment plan from the knowledge base,
6. optionally score weather-driven spread risk for the farmer's location,
7. store the scan so it appears in history and on the dashboard.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from ..core.config import settings
from ..core.security import get_optional_user_id
from ..db.mongo import Database, get_database
from ..db.repositories import PlotRepository, PredictionRepository, new_id
from ..schemas.prediction import BatchPredictionResponse, PredictionResponse
from ..services.inference import ModelManager, get_model_manager
from ..services.knowledge import get_knowledge_base
from ..services.risk import assess_spread_risk
from ..services.storage import read_and_validate, store_image
from ..services.weather import WeatherUnavailable, weather_service

logger = logging.getLogger("cropdoc.predict")
router = APIRouter(prefix="/predict", tags=["detection"])


async def _weather_and_risk(
    class_name: str,
    severity_level: str,
    location: Optional[str],
    latitude: Optional[float],
    longitude: Optional[float],
) -> tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Fetch weather and score spread risk; never fail the whole prediction."""
    if not (location or (latitude is not None and longitude is not None)):
        return None, None
    if not settings.weather_enabled:
        return None, {
            "applicable": False,
            "reason": (
                "Weather-based spread prediction is unavailable: no OpenWeather API key is "
                "configured on the server (set OPENWEATHER_API_KEY in backend/.env)."
            ),
        }

    try:
        bundle = await weather_service.bundle(place=location, lat=latitude, lon=longitude)
    except WeatherUnavailable as exc:
        return None, {"applicable": False, "reason": str(exc)}
    except Exception as exc:  # noqa: BLE001 - weather must never break diagnosis
        logger.warning("Weather lookup failed: %s", exc)
        return None, {"applicable": False, "reason": "Weather service temporarily unavailable."}

    entry = get_knowledge_base().get(class_name)
    risk = (
        assess_spread_risk(entry, bundle["current"], bundle.get("daily"), severity_level)
        if entry
        else {"applicable": False, "reason": "No weather profile for this class."}
    )
    return bundle, risk


async def _resolve_plot(
    plot_id: Optional[str], user_id: Optional[str], database: Database
) -> Optional[Dict[str, Any]]:
    """The signed-in farmer's field, or a 404. Guests have no fields, so the id is ignored."""
    plot_id = (plot_id or "").strip()
    if not plot_id or not user_id:
        return None
    plot = await PlotRepository(database).get(plot_id, user_id)
    if plot is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Field not found.")
    return plot


async def _analyse_one(
    payload: bytes,
    mime: str,
    models: ModelManager,
    user_id: Optional[str],
    repository: PredictionRepository,
    *,
    top_k: int,
    with_gradcam: bool,
    with_overlay: bool,
    prefer_organic: bool,
    location: Optional[str],
    latitude: Optional[float],
    longitude: Optional[float],
    notes: Optional[str],
    plot: Optional[Dict[str, Any]] = None,
) -> PredictionResponse:
    """Run the full pipeline for a single image."""
    result = await models.predict(
        payload,
        top_k=top_k,
        with_severity=True,
        with_gradcam=with_gradcam,
        with_severity_overlay=with_overlay,
    )

    knowledge = get_knowledge_base()
    result.update(knowledge.display_names(result["class_name"]))
    result["pathogen_type"] = knowledge.pathogen_type(result["class_name"])
    for candidate in result.get("top_k") or []:
        candidate.update(knowledge.display_names(candidate["class_name"]))
    trust = result.get("trust") or None
    for member in (trust or {}).get("prediction_set") or []:
        member.update(knowledge.display_names(member["class_name"]))

    severity = result.get("severity") or {}
    severity_level = severity.get("level", "Moderate")

    detections = await models.detect_leaves(payload) if models.detector_ready else []

    recommendation = knowledge.recommend(
        class_name=result["class_name"],
        severity_level=severity_level,
        prefer_organic=prefer_organic,
        confidence=result["confidence"],
    )

    if trust and trust.get("verdict") == "ambiguous":
        others = [m["label"] for m in trust["prediction_set"] if m["class_name"] != result["class_name"]]
        note = (
            "The model cannot rule out: " + ", ".join(others) + ". Compare the symptoms of each "
            "(Disease Library) or retake the photo before buying chemicals."
        )
        recommendation["caution"] = (recommendation.get("caution", "") + " " + note).strip()
    elif trust and trust.get("verdict") == "uncertain":
        note = (
            "The model is less sure about this photo than usual. Check the symptoms in the Disease "
            "Library or retake the photo before buying chemicals."
        )
        recommendation["caution"] = (recommendation.get("caution", "") + " " + note).strip()

    weather, risk = await _weather_and_risk(
        result["class_name"], severity_level, location, latitude, longitude
    )

    # A place name geocoded for the weather also places the scan on the outbreak map.
    stored_lat, stored_lon = latitude, longitude
    if (stored_lat is None or stored_lon is None) and weather and weather.get("location"):
        stored_lat, stored_lon = weather["location"].get("lat"), weather["location"].get("lon")

    prediction_id = new_id()
    created_at = datetime.now(timezone.utc)

    image_path = store_image(payload, prediction_id, mime) if user_id else None

    saved = False
    if user_id:
        # The stored record is deliberately compact: the base64 Grad-CAM images
        # are large and are not needed to render the history list.
        await repository.save(
            {
                "id": prediction_id,
                "user_id": user_id,
                "created_at": created_at,
                "class_name": result["class_name"],
                "label": result["label"],
                "crop": result["crop"],
                "disease": result["disease"],
                "pathogen_type": result["pathogen_type"],
                "confidence": result["confidence"],
                "is_healthy": result["is_healthy"],
                "low_confidence": result["low_confidence"],
                "severity_level": severity.get("level"),
                "severity_percentage": severity.get("percentage"),
                "lesion_count": severity.get("lesion_count"),
                "leaf_likeness": result.get("leaf_likeness"),
                "location": location,
                "latitude": stored_lat,
                "longitude": stored_lon,
                "image_path": image_path,
                "notes": notes,
                "spread_risk_score": (risk or {}).get("risk_score"),
                "spread_risk_level": (risk or {}).get("risk_level"),
                "plot_id": plot["id"] if plot else None,
                "trust_verdict": (trust or {}).get("verdict"),
                "prediction_set": [m["class_name"] for m in (trust or {}).get("prediction_set") or []],
                "uncertainty": (trust or {}).get("entropy"),
                "needs_review": (trust or {}).get("needs_review"),
                "ood": (trust or {}).get("ood"),
            }
        )
        saved = True

    return PredictionResponse(
        id=prediction_id,
        created_at=created_at,
        detections=detections,
        recommendation=recommendation,
        weather=weather,
        spread_risk=risk,
        trust=trust,
        plot_id=plot["id"] if (plot and saved) else None,
        plot_name=plot.get("name") if (plot and saved) else None,
        saved=saved,
        **{
            key: result[key]
            for key in (
                "class_name", "label", "crop", "disease", "pathogen_type",
                "confidence", "confidence_pct", "is_healthy", "low_confidence",
                "top_k", "leaf_likeness", "inference_ms", "warnings",
                "severity", "gradcam_image", "severity_overlay_image",
            )
        },
    )


@router.post(
    "",
    response_model=PredictionResponse,
    summary="Detect disease, severity and treatment for one leaf image",
)
async def predict(
    file: UploadFile = File(..., description="A close-up photograph of a single leaf."),
    location: Optional[str] = Form(default=None, description="Place name, e.g. 'Chandigarh,IN'."),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    notes: Optional[str] = Form(default=None, max_length=1000),
    plot_id: Optional[str] = Form(default=None, max_length=64, description="File the scan under one of your fields."),
    prefer_organic: bool = Form(default=False),
    top_k: int = Form(default=3, ge=1, le=10),
    include_gradcam: bool = Form(default=True),
    include_overlay: bool = Form(default=False),
    user_id: Optional[str] = Depends(get_optional_user_id),
    models: ModelManager = Depends(get_model_manager),
    database: Database = Depends(get_database),
) -> PredictionResponse:
    """Analyse a leaf photograph.

    Works without signing in; scans are only stored in history when a valid
    bearer token is supplied.
    """
    plot = await _resolve_plot(plot_id, user_id, database)
    payload, mime = await read_and_validate(file)
    return await _analyse_one(
        payload,
        mime,
        models,
        user_id,
        PredictionRepository(database),
        top_k=top_k,
        with_gradcam=include_gradcam,
        with_overlay=include_overlay,
        prefer_organic=prefer_organic,
        location=location,
        latitude=latitude,
        longitude=longitude,
        notes=notes,
        plot=plot,
    )


@router.post(
    "/batch",
    response_model=BatchPredictionResponse,
    summary="Analyse several leaf images in one request",
)
async def predict_batch(
    files: List[UploadFile] = File(..., description="Up to `max_batch_images` leaf photographs."),
    location: Optional[str] = Form(default=None),
    latitude: Optional[float] = Form(default=None),
    longitude: Optional[float] = Form(default=None),
    notes: Optional[str] = Form(default=None, max_length=1000),
    plot_id: Optional[str] = Form(default=None, max_length=64),
    prefer_organic: bool = Form(default=False),
    include_gradcam: bool = Form(default=False),
    user_id: Optional[str] = Depends(get_optional_user_id),
    models: ModelManager = Depends(get_model_manager),
    database: Database = Depends(get_database),
) -> BatchPredictionResponse:
    """Scan a whole batch - useful for surveying a field row by row.

    Grad-CAM defaults to *off* here because the base64 overlays would make the
    response enormous for a 10-image batch.
    """
    if len(files) > settings.max_batch_images:
        raise HTTPException(
            status_code=413,
            detail=f"At most {settings.max_batch_images} images can be analysed per request.",
        )
    # Fail the whole request up front rather than reporting N identical per-file errors.
    models.require()
    plot = await _resolve_plot(plot_id, user_id, database)

    repository = PredictionRepository(database)
    results: List[PredictionResponse] = []
    errors: List[Dict[str, Any]] = []

    for index, upload in enumerate(files):
        filename = upload.filename or "unnamed"
        try:
            payload, mime = await read_and_validate(upload)
            result = await _analyse_one(
                payload,
                mime,
                models,
                user_id,
                repository,
                top_k=3,
                with_gradcam=include_gradcam,
                with_overlay=False,
                prefer_organic=prefer_organic,
                location=location,
                latitude=latitude,
                longitude=longitude,
                notes=notes,
                plot=plot,
            )
            result.filename = filename
            results.append(result)
        except HTTPException as exc:
            errors.append({"index": index, "filename": filename, "error": str(exc.detail)})
        except Exception as exc:  # noqa: BLE001 - one bad image must not sink the batch
            logger.exception("Batch item failed: %s", filename)
            errors.append({"index": index, "filename": filename, "error": str(exc)})

    return BatchPredictionResponse(
        total=len(files),
        succeeded=len(results),
        failed=len(errors),
        results=results,
        errors=errors,
    )


@router.get("/classes", summary="Classes the loaded model can recognise")
async def supported_classes(
    models: ModelManager = Depends(get_model_manager),
    include_treatments: bool = Query(default=False),
) -> Dict[str, Any]:
    """Lets the UI show which crops and diseases are actually supported."""
    knowledge = get_knowledge_base()
    classes = models.class_names()
    payload = {
        "model_loaded": models.is_ready,
        "count": len(classes),
        "classes": [
            {
                "class_name": name,
                **knowledge.display_names(name),
                "pathogen_type": knowledge.pathogen_type(name),
                "has_treatment_entry": knowledge.has(name),
            }
            for name in classes
        ],
        "crops": sorted({knowledge.display_names(name)["crop"] for name in classes}),
    }
    if include_treatments:
        payload["treatments"] = {name: knowledge.get(name) for name in classes if knowledge.has(name)}
    return payload
