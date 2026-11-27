"""Single-image inference facade.

This is the *only* module the FastAPI backend needs to touch for prediction; it
hides checkpoint loading, preprocessing, TTA, Grad-CAM and severity behind one
class so that training-time and serving-time preprocessing can never drift.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
import torch
from PIL import Image

from .gradcam import GradCAM, overlay_heatmap
from .labels import is_healthy, pathogen_type, pretty_crop, pretty_disease, pretty_label
from .models import load_model_from_checkpoint
from .severity import SeverityResult, analyse_severity
from .transforms import build_inference_transform, build_tta_transforms
from .trust import Calibration, assess, find_calibration
from .utils import load_checkpoint, resolve_device

#: Below this top-1 probability the prediction is flagged as low-confidence and
#: the UI asks for a better photograph instead of showing a diagnosis.
DEFAULT_CONFIDENCE_THRESHOLD = 0.55


@dataclass
class ClassScore:
    class_name: str
    probability: float

    def to_dict(self) -> Dict[str, object]:
        return {
            "class_name": self.class_name,
            "label": pretty_label(self.class_name),
            "crop": pretty_crop(self.class_name),
            "disease": pretty_disease(self.class_name),
            "probability": round(self.probability, 4),
            "confidence_pct": round(self.probability * 100, 2),
        }


@dataclass
class PredictionResult:
    """Everything the API returns for one uploaded image."""

    class_name: str
    confidence: float
    top_k: List[ClassScore]
    is_healthy: bool
    crop: str
    disease: str
    pathogen: str
    low_confidence: bool
    leaf_likeness: float
    inference_ms: float
    severity: Optional[SeverityResult] = None
    gradcam_png_b64: Optional[str] = None
    severity_overlay_png_b64: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    trust: Optional[Dict[str, object]] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "class_name": self.class_name,
            "label": pretty_label(self.class_name),
            "crop": self.crop,
            "disease": self.disease,
            "pathogen_type": self.pathogen,
            "confidence": round(self.confidence, 4),
            "confidence_pct": round(self.confidence * 100, 2),
            "is_healthy": self.is_healthy,
            "low_confidence": self.low_confidence,
            "leaf_likeness": round(self.leaf_likeness, 3),
            "inference_ms": round(self.inference_ms, 1),
            "top_k": [score.to_dict() for score in self.top_k],
            "severity": self.severity.to_dict() if self.severity else None,
            "gradcam_image": self.gradcam_png_b64,
            "severity_overlay_image": self.severity_overlay_png_b64,
            "warnings": self.warnings,
            "trust": self.trust,
        }


def encode_png_b64(bgr: np.ndarray) -> str:
    """Encode a BGR array as a base64 data URI (PNG) for JSON transport."""
    success, buffer = cv2.imencode(".png", bgr)
    if not success:
        raise RuntimeError("Failed to encode image to PNG.")
    return "data:image/png;base64," + base64.b64encode(buffer.tobytes()).decode("ascii")


def leaf_likeness_score(bgr: np.ndarray) -> float:
    """Cheap sanity check that the upload actually shows plant material.

    Returns the fraction of pixels that look like vegetation (green-to-yellow
    hue with reasonable saturation).  A selfie or a screenshot scores near 0,
    which lets the API warn the user instead of confidently naming a disease.
    """
    small = cv2.resize(bgr, (128, 128), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2HSV)
    hue, saturation, value = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    plantish = (hue >= 12) & (hue <= 95) & (saturation >= 35) & (value >= 30)
    return float(plantish.mean())


class DiseasePredictor:
    """Loads a trained checkpoint once and serves predictions."""

    def __init__(
        self,
        checkpoint_path: str | Path,
        device: str = "auto",
        confidence_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD,
        enable_tta: bool = False,
    ) -> None:
        self.checkpoint_path = Path(checkpoint_path)
        if not self.checkpoint_path.exists():
            raise FileNotFoundError(
                f"Model checkpoint not found: {self.checkpoint_path}\n"
                "Train one with  python -m cropdoc.train --config configs/efficientnet_b0.yaml"
            )

        self.device = resolve_device(device)
        checkpoint = load_checkpoint(self.checkpoint_path, map_location=self.device)
        self.model, self.class_names = load_model_from_checkpoint(checkpoint, map_location=self.device)
        self.model.to(self.device).eval()

        self.image_size = int(checkpoint.get("image_size", 224))
        normalization = checkpoint.get("normalization", {}) or {}
        self.mean: Sequence[float] = normalization.get("mean", [0.485, 0.456, 0.406])
        self.std: Sequence[float] = normalization.get("std", [0.229, 0.224, 0.225])
        self.arch = str(checkpoint.get("arch", "unknown"))
        self.trained_metrics: Dict = checkpoint.get("metrics", {}) or {}

        self.transform = build_inference_transform(self.image_size, self.mean, self.std)
        self.tta_transforms = build_tta_transforms(self.image_size, self.mean, self.std)
        self.confidence_threshold = confidence_threshold
        self.enable_tta = enable_tta

        # Conformal calibration is optional: without it the trust layer still works,
        # but reports itself as uncalibrated.
        self.calibration: Optional[Calibration] = None
        self.calibration_error: Optional[str] = None
        try:
            self.calibration = find_calibration(self.checkpoint_path, self.class_names)
        except Exception as exc:  # noqa: BLE001 - a bad calibration file must not stop serving
            self.calibration_error = str(exc)

    # -- info ----------------------------------------------------------------------------
    def info(self) -> Dict[str, object]:
        return {
            "architecture": self.arch,
            "checkpoint": str(self.checkpoint_path),
            "num_classes": len(self.class_names),
            "classes": self.class_names,
            "image_size": self.image_size,
            "device": str(self.device),
            "tta_enabled": self.enable_tta,
            "confidence_threshold": self.confidence_threshold,
            "training_metrics": self.trained_metrics,
            "calibration": self.calibration_info(),
        }

    def calibration_info(self) -> Dict[str, object]:
        if self.calibration is None:
            return {
                "calibrated": False,
                "error": self.calibration_error,
                "how_to": f"cd ml && python -m cropdoc.calibrate --checkpoint {self.checkpoint_path}",
            }
        payload = self.calibration.to_dict()
        payload.pop("class_names", None)
        return {"calibrated": True, **payload}

    # -- preprocessing -------------------------------------------------------------------
    @staticmethod
    def decode(payload: bytes) -> Tuple[Image.Image, np.ndarray]:
        """Bytes -> (RGB PIL image, BGR numpy array)."""
        try:
            pil_image = Image.open(io.BytesIO(payload))
            pil_image.load()
            pil_image = pil_image.convert("RGB")
        except Exception as exc:  # noqa: BLE001 - any decode failure is a bad upload
            raise ValueError(f"Could not decode the uploaded image: {exc}") from exc
        bgr = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
        return pil_image, bgr

    def _forward(self, pil_image: Image.Image) -> np.ndarray:
        """Softmax probabilities, optionally averaged over TTA views."""
        return self._forward_with_logits(pil_image)[0]

    def _forward_with_logits(self, pil_image: Image.Image) -> Tuple[np.ndarray, np.ndarray]:
        """(probabilities, logits); under TTA both are averaged over the views."""
        with torch.no_grad():
            if self.enable_tta:
                batch = torch.stack([transform(pil_image) for transform in self.tta_transforms])
                logits = self.model(batch.to(self.device)).float()
                probabilities = torch.softmax(logits, dim=1).mean(dim=0)
                logits = logits.mean(dim=0)
            else:
                tensor = self.transform(pil_image).unsqueeze(0).to(self.device)
                logits = self.model(tensor).float()[0]
                probabilities = torch.softmax(logits, dim=0)
        return probabilities.cpu().numpy(), logits.cpu().numpy()

    # -- main ----------------------------------------------------------------------------
    def predict(
        self,
        payload: bytes,
        top_k: int = 3,
        with_severity: bool = True,
        with_gradcam: bool = True,
        with_severity_overlay: bool = False,
    ) -> PredictionResult:
        """Full analysis of one uploaded image."""
        import time

        pil_image, bgr = self.decode(payload)
        warnings: List[str] = []

        likeness = leaf_likeness_score(bgr)
        if likeness < 0.12:
            warnings.append(
                "This image does not look like a plant leaf. Upload a clear, close-up photo of a single leaf."
            )

        started = time.perf_counter()
        probabilities, logits = self._forward_with_logits(pil_image)
        elapsed_ms = (time.perf_counter() - started) * 1000.0

        k = max(1, min(top_k, len(self.class_names)))
        order = np.argsort(-probabilities)[:k]
        top_scores = [ClassScore(self.class_names[int(i)], float(probabilities[int(i)])) for i in order]

        best = top_scores[0]
        low_confidence = best.probability < self.confidence_threshold
        if low_confidence:
            warnings.append(
                f"Low confidence ({best.probability * 100:.1f} %). "
                "Retake the photo in daylight with the leaf filling the frame."
            )

        healthy = is_healthy(best.class_name)

        trust: Optional[Dict[str, object]] = None
        try:
            trust = assess(logits, probabilities, self.class_names, self.calibration, leaf_likeness=likeness)
        except Exception as exc:  # noqa: BLE001 - the trust layer must never break prediction
            warnings.append(f"Uncertainty analysis unavailable: {exc}")

        severity: Optional[SeverityResult] = None
        if with_severity:
            try:
                severity = analyse_severity(bgr, predicted_healthy=healthy)
            except Exception as exc:  # noqa: BLE001 - severity must never break prediction
                warnings.append(f"Severity analysis unavailable: {exc}")

        gradcam_b64: Optional[str] = None
        if with_gradcam:
            try:
                tensor = self.transform(pil_image).unsqueeze(0).to(self.device)
                with GradCAM(self.model, self.model.gradcam_target_layer()) as cam_extractor:
                    cam = cam_extractor(tensor, class_index=int(order[0]))
                display = _fit_for_display(bgr)
                gradcam_b64 = encode_png_b64(overlay_heatmap(display, cam))
            except Exception as exc:  # noqa: BLE001 - explainability is best-effort
                warnings.append(f"Grad-CAM unavailable: {exc}")

        overlay_b64: Optional[str] = None
        if with_severity_overlay:
            try:
                from .severity import severity_overlay

                overlay_b64 = encode_png_b64(severity_overlay(bgr))
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"Severity overlay unavailable: {exc}")

        return PredictionResult(
            class_name=best.class_name,
            confidence=best.probability,
            top_k=top_scores,
            is_healthy=healthy,
            crop=pretty_crop(best.class_name),
            disease=pretty_disease(best.class_name),
            pathogen=pathogen_type(best.class_name),
            low_confidence=low_confidence,
            leaf_likeness=likeness,
            inference_ms=elapsed_ms,
            severity=severity,
            gradcam_png_b64=gradcam_b64,
            severity_overlay_png_b64=overlay_b64,
            warnings=warnings,
            trust=trust,
        )

    def predict_batch(self, payloads: Sequence[bytes], **kwargs) -> List[PredictionResult]:
        """Sequential batch helper (used by the bulk-upload endpoint)."""
        return [self.predict(payload, **kwargs) for payload in payloads]


def _fit_for_display(bgr: np.ndarray, max_side: int = 512) -> np.ndarray:
    """Downscale large uploads so the base64 payload stays small."""
    height, width = bgr.shape[:2]
    scale = min(1.0, max_side / float(max(height, width)))
    if scale >= 1.0:
        return bgr
    return cv2.resize(bgr, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
