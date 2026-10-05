"""Health and model-introspection endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..core.config import settings
from ..db.mongo import Database, get_database
from ..schemas.common import HealthResponse, ModelInfoResponse
from ..services.inference import ModelManager, get_model_manager
from ..services.knowledge import get_knowledge_base

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Service health and readiness")
async def health(
    database: Database = Depends(get_database),
    models: ModelManager = Depends(get_model_manager),
) -> HealthResponse:
    """Reports what is actually working, so a misconfiguration is visible at a glance."""
    knowledge = get_knowledge_base()
    return HealthResponse(
        status="ok",
        app=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
        database=database.backend,
        model_loaded=models.is_ready,
        model_error=models.load_error,
        weather_configured=settings.weather_enabled,
        detector_enabled=models.detector_ready,
        knowledge_base_classes=len(knowledge.diseases),
    )


@router.get("/model", response_model=ModelInfoResponse, summary="Loaded model details")
async def model_info(models: ModelManager = Depends(get_model_manager)) -> ModelInfoResponse:
    """Architecture, class list and the metrics the checkpoint was saved with."""
    return ModelInfoResponse(**models.info())
