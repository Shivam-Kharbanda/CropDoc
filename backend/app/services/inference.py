"""Model lifecycle for the API.

Loads the trained checkpoint once at startup and serves predictions from it.
If no checkpoint exists the API still starts - every other feature (treatment
lookup, weather risk, dashboard) keeps working and ``/api/predict`` returns a
clear 503 telling the operator to train a model, rather than the server
refusing to boot.

Inference runs in a worker thread so a slow CPU forward pass cannot block the
event loop and stall every other request.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from ..core.config import settings

logger = logging.getLogger("cropdoc.inference")


class ModelManager:
    """Holds the loaded predictor and the reason if loading failed."""

    def __init__(self) -> None:
        self._predictor = None
        self._detector = None
        self.load_error: Optional[str] = None
        self.checkpoint_path: Optional[str] = None

    # -- lifecycle -----------------------------------------------------------------------
    def resolve_checkpoint(self) -> Optional[Path]:
        """First existing path among the configured checkpoint and its fallbacks."""
        candidates = [settings.model_checkpoint, *settings.model_checkpoint_fallbacks]
        for candidate in candidates:
            path = Path(candidate)
            if path.exists():
                return path
        return None

    def load(self) -> None:
        """Called on startup. Never raises - failure is recorded, not fatal."""
        checkpoint = self.resolve_checkpoint()
        if checkpoint is None:
            searched = [settings.model_checkpoint, *settings.model_checkpoint_fallbacks]
            self.load_error = (
                "No trained model checkpoint found. Searched:\n  "
                + "\n  ".join(searched)
                + "\nTrain one with:  cd ml && python -m cropdoc.train --config configs/efficientnet_b0.yaml"
                + "\nOr generate a demo model:  cd ml && python scripts/make_demo_dataset.py && "
                  "python -m cropdoc.train --config configs/demo.yaml"
            )
            logger.warning(self.load_error.splitlines()[0])
            return

        try:
            from cropdoc.predict import DiseasePredictor

            self._predictor = DiseasePredictor(
                checkpoint_path=checkpoint,
                device=settings.model_device,
                confidence_threshold=settings.confidence_threshold,
                enable_tta=settings.enable_tta,
            )
            self.checkpoint_path = str(checkpoint)
            self.load_error = None
            info = self._predictor.info()
            logger.info(
                "Model ready: %s | %d classes | device=%s | checkpoint=%s",
                info["architecture"], info["num_classes"], info["device"], checkpoint,
            )
        except Exception as exc:  # noqa: BLE001 - report, do not crash the API
            self.load_error = f"Failed to load model from {checkpoint}: {exc}"
            logger.exception("Model loading failed")

        if settings.enable_detector:
            self._load_detector()

    def _load_detector(self) -> None:
        """Optional YOLOv11 leaf detector - absence is not an error."""
        try:
            from cropdoc.detector import LeafDetector

            if not LeafDetector.is_available():
                logger.info("ultralytics not installed - the optional leaf detector stays disabled.")
                return
            self._detector = LeafDetector(weights=settings.detector_weights, keep_classes=None)
            logger.info("YOLOv11 leaf detector loaded from %s", settings.detector_weights)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not load the optional leaf detector: %s", exc)
            self._detector = None

    def unload(self) -> None:
        self._predictor = None
        self._detector = None

    # -- state ---------------------------------------------------------------------------
    @property
    def is_ready(self) -> bool:
        return self._predictor is not None

    @property
    def detector_ready(self) -> bool:
        return self._detector is not None

    def info(self) -> Dict[str, Any]:
        if self._predictor is None:
            return {"loaded": False, "error": self.load_error}
        return {"loaded": True, "detector_enabled": self.detector_ready, **self._predictor.info()}

    def class_names(self) -> List[str]:
        return list(self._predictor.class_names) if self._predictor else []

    def require(self):
        """Return the predictor or raise a 503 with actionable instructions."""
        if self._predictor is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=self.load_error or "The disease-detection model is not loaded.",
            )
        return self._predictor

    # -- prediction ----------------------------------------------------------------------
    async def predict(
        self,
        payload: bytes,
        top_k: int = 3,
        with_severity: bool = True,
        with_gradcam: Optional[bool] = None,
        with_severity_overlay: bool = False,
    ) -> Dict[str, Any]:
        """Run inference off the event loop and return the serialisable result."""
        predictor = self.require()
        use_gradcam = settings.enable_gradcam if with_gradcam is None else with_gradcam

        def _run() -> Dict[str, Any]:
            return predictor.predict(
                payload,
                top_k=top_k,
                with_severity=with_severity,
                with_gradcam=use_gradcam,
                with_severity_overlay=with_severity_overlay,
            ).to_dict()

        try:
            return await asyncio.to_thread(_run)
        except ValueError as exc:  # unreadable upload
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    async def detect_leaves(self, payload: bytes) -> List[Dict[str, Any]]:
        """Optional localisation pass; returns [] when the detector is off."""
        if self._detector is None:
            return []

        def _run() -> List[Dict[str, Any]]:
            import cv2
            import numpy as np

            buffer = np.frombuffer(payload, dtype=np.uint8)
            image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
            if image is None:
                return []
            return [d.to_dict() for d in self._detector.detect(image)]

        try:
            return await asyncio.to_thread(_run)
        except Exception as exc:  # noqa: BLE001 - detection is best-effort
            logger.warning("Leaf detection failed: %s", exc)
            return []


#: Module-level singleton wired up in the application lifespan.
model_manager = ModelManager()


def get_model_manager() -> ModelManager:
    """FastAPI dependency."""
    return model_manager
