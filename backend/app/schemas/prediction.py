"""Request/response models for detection, history, dashboard and feedback."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------------------
# Prediction
# --------------------------------------------------------------------------------------
class ClassScore(BaseModel):
    class_name: str
    label: str
    crop: str
    disease: str
    probability: float
    confidence_pct: float


class SeverityPayload(BaseModel):
    level: str
    percentage: float
    leaf_area_px: int
    lesion_area_px: int
    lesion_count: int
    largest_lesion_ratio: float
    confidence: float
    advice: str
    band_min_pct: float
    band_max_pct: float
    index: int
    diagnostics: Dict[str, float] = Field(default_factory=dict)


class PredictionResponse(BaseModel):
    """The full result of analysing one leaf photograph."""

    id: str
    created_at: datetime

    # Classification
    class_name: str
    label: str
    crop: str
    disease: str
    pathogen_type: str
    confidence: float
    confidence_pct: float
    is_healthy: bool
    low_confidence: bool
    top_k: List[ClassScore] = Field(default_factory=list)

    # Quality signals
    leaf_likeness: float
    inference_ms: float
    warnings: List[str] = Field(default_factory=list)

    # Severity
    severity: Optional[SeverityPayload] = None

    # Explainability images (base64 data URIs)
    gradcam_image: Optional[str] = None
    severity_overlay_image: Optional[str] = None

    # Optional YOLO detections
    detections: List[Dict[str, Any]] = Field(default_factory=list)

    # Treatment plan
    recommendation: Optional[Dict[str, Any]] = None

    # Weather-driven spread risk (present when a location was supplied)
    weather: Optional[Dict[str, Any]] = None
    spread_risk: Optional[Dict[str, Any]] = None

    # Uncertainty layer: conformal prediction set, OOD flag, review need
    trust: Optional[Dict[str, Any]] = None

    # Treatment tracking: the field this scan was filed under
    plot_id: Optional[str] = None
    plot_name: Optional[str] = None

    saved: bool = Field(default=False, description="Whether the scan was stored in history.")
    filename: Optional[str] = Field(default=None, description="Original file name (batch uploads).")


class BatchPredictionResponse(BaseModel):
    """``results`` keep upload order; each ``errors`` entry has the failed file's ``index``."""

    total: int
    succeeded: int
    failed: int
    results: List[PredictionResponse] = Field(default_factory=list)
    errors: List[Dict[str, Any]] = Field(default_factory=list)


# --------------------------------------------------------------------------------------
# History
# --------------------------------------------------------------------------------------
class HistoryItem(BaseModel):
    id: str
    created_at: datetime
    class_name: str
    label: str
    crop: str
    disease: str
    pathogen_type: str
    confidence: float
    is_healthy: bool
    low_confidence: bool = False
    severity_level: Optional[str] = None
    severity_percentage: Optional[float] = None
    lesion_count: Optional[int] = None
    leaf_likeness: Optional[float] = None
    location: Optional[str] = None
    image_path: Optional[str] = None
    notes: Optional[str] = None
    spread_risk_score: Optional[float] = None
    spread_risk_level: Optional[str] = None
    plot_id: Optional[str] = None
    trust_verdict: Optional[str] = None
    prediction_set: List[str] = Field(default_factory=list)
    uncertainty: Optional[float] = None
    needs_review: Optional[bool] = None


class FeedbackSnapshot(BaseModel):
    was_correct: bool
    actual_class: Optional[str] = None
    comment: Optional[str] = None


class ScanDetail(HistoryItem):
    """One stored scan plus the signed-in farmer's own verdict on it, if given."""

    feedback: Optional[FeedbackSnapshot] = None


class HistoryPage(BaseModel):
    items: List[HistoryItem]
    total: int
    skip: int
    limit: int
    has_more: bool


# --------------------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------------------
class CountItem(BaseModel):
    label: str
    count: int


class DashboardResponse(BaseModel):
    total_scans: int
    scans_in_window: int
    window_days: int
    healthy_count: int
    diseased_count: int
    healthy_rate: float
    average_confidence: float
    average_severity_percentage: float
    top_diseases: List[Dict[str, Any]] = Field(default_factory=list)
    crops: List[Dict[str, Any]] = Field(default_factory=list)
    severity_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    pathogen_distribution: List[Dict[str, Any]] = Field(default_factory=list)
    timeline: List[Dict[str, Any]] = Field(default_factory=list)
    truncated: bool = False


# --------------------------------------------------------------------------------------
# Feedback
# --------------------------------------------------------------------------------------
class FeedbackRequest(BaseModel):
    prediction_id: str
    was_correct: bool
    actual_class: Optional[str] = Field(
        default=None, description="The true class, when the model got it wrong."
    )
    comment: Optional[str] = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    id: str
    prediction_id: str
    was_correct: bool
    message: str
