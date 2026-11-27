"""Shared response models: health, weather, treatments."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    environment: str
    database: str
    model_loaded: bool
    model_error: Optional[str] = None
    weather_configured: bool
    detector_enabled: bool
    knowledge_base_classes: int


class ModelInfoResponse(BaseModel):
    loaded: bool
    error: Optional[str] = None
    architecture: Optional[str] = None
    checkpoint: Optional[str] = None
    num_classes: Optional[int] = None
    classes: List[str] = Field(default_factory=list)
    image_size: Optional[int] = None
    device: Optional[str] = None
    tta_enabled: Optional[bool] = None
    confidence_threshold: Optional[float] = None
    detector_enabled: Optional[bool] = None
    training_metrics: Dict[str, Any] = Field(default_factory=dict)
    calibration: Dict[str, Any] = Field(default_factory=dict)


class LocationModel(BaseModel):
    name: str
    lat: float
    lon: float


class WeatherResponse(BaseModel):
    location: LocationModel
    current: Dict[str, Any]
    daily: List[Dict[str, Any]] = Field(default_factory=list)
    forecast: List[Dict[str, Any]] = Field(default_factory=list)


class RiskResponse(BaseModel):
    class_name: str
    disease: str
    crop: str
    severity_level: str
    location: LocationModel
    current: Dict[str, Any]
    risk: Dict[str, Any]


class TreatmentSummary(BaseModel):
    class_name: str
    crop: str
    disease: str
    pathogen_type: str
    summary: str


class TreatmentDetail(BaseModel):
    class_name: str
    crop: str
    disease: str
    pathogen_type: str
    scientific_name: Optional[str] = None
    summary: str
    symptoms: List[str] = Field(default_factory=list)
    favourable_conditions: Optional[Dict[str, Any]] = None
    spread_rate: str
    yield_loss_pct: str
    chemical: List[Dict[str, Any]] = Field(default_factory=list)
    biological_organic: List[Dict[str, Any]] = Field(default_factory=list)
    fertilizer: List[Dict[str, Any]] = Field(default_factory=list)
    prevention: List[str] = Field(default_factory=list)
    severity_actions: Dict[str, List[str]] = Field(default_factory=dict)


class MessageResponse(BaseModel):
    message: str
    detail: Optional[str] = None
