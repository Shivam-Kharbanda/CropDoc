"""OpenCV-based disease **severity** estimation.

The classifier answers *which* disease; this module answers *how bad it is*.

Pipeline
--------
1. **Leaf segmentation** - keep only leaf pixels and drop the background.
   Two cues are combined: an ExG (Excess Green) style vegetation index and a
   broad HSV window that also accepts chlorotic/necrotic (yellow-brown) tissue,
   because a severely diseased leaf is no longer green.
2. **Lesion detection inside the leaf** - a pixel is "symptomatic" when it is
   (a) markedly less green than healthy tissue (low ExG), or
   (b) dark/necrotic (low value in HSV), or
   (c) yellow-orange chlorotic (hue in the yellow band with high saturation).
3. **Ratio -> class** - the diseased-area percentage is mapped to
   Healthy / Mild / Moderate / Severe using agronomic thresholds.

Everything is classical CV: no training data, no labels, and it runs in a few
milliseconds on CPU, which keeps the API response fast.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

# Severity bands expressed as *percentage of leaf area showing symptoms*.
# Ranges follow the coarse scales used in plant-pathology field scoring.
SEVERITY_BANDS: List[Tuple[str, float, float]] = [
    ("Healthy", 0.0, 2.0),
    ("Mild", 2.0, 10.0),
    ("Moderate", 10.0, 30.0),
    ("Severe", 30.0, 100.01),
]

SEVERITY_ORDER = ["Healthy", "Mild", "Moderate", "Severe"]

SEVERITY_ADVICE: Dict[str, str] = {
    "Healthy": "No visible lesions. Continue routine monitoring.",
    "Mild": "Early infection. Remove affected leaves and start preventive treatment.",
    "Moderate": "Established infection. Begin curative spraying on the recommended schedule.",
    "Severe": "Advanced infection. Treat immediately, remove badly affected plants and review irrigation.",
}


@dataclass
class SeverityResult:
    """Outcome of a severity analysis."""

    level: str
    percentage: float
    leaf_area_px: int
    lesion_area_px: int
    lesion_count: int
    largest_lesion_ratio: float
    confidence: float
    advice: str
    band: Tuple[float, float]
    diagnostics: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            "level": self.level,
            "percentage": round(self.percentage, 2),
            "leaf_area_px": self.leaf_area_px,
            "lesion_area_px": self.lesion_area_px,
            "lesion_count": self.lesion_count,
            "largest_lesion_ratio": round(self.largest_lesion_ratio, 4),
            "confidence": round(self.confidence, 3),
            "advice": self.advice,
            "band_min_pct": self.band[0],
            "band_max_pct": min(self.band[1], 100.0),
            "index": SEVERITY_ORDER.index(self.level),
            "diagnostics": {k: round(v, 4) for k, v in self.diagnostics.items()},
        }


# --------------------------------------------------------------------------------------
# Segmentation helpers
# --------------------------------------------------------------------------------------
def _excess_green(bgr: np.ndarray) -> np.ndarray:
    """ExG = 2G - R - B, normalised to [-1, 1]. Classic vegetation index."""
    image = bgr.astype(np.float32) / 255.0
    blue, green, red = image[:, :, 0], image[:, :, 1], image[:, :, 2]
    total = blue + green + red + 1e-6
    return (2.0 * green - red - blue) / total


#: Minimum Excess-Green value for a pixel to count as living plant tissue.
#: ExG is a *ratio*, so this threshold is invariant to exposure: grey backdrops
#: give ~0.0 and brown soil gives a negative value, while even a dark green leaf
#: sits well above 0.3.
VEGETATION_EXG = 0.05


def _largest_component(mask: np.ndarray) -> np.ndarray:
    """Keep only the biggest blob (these datasets show one leaf per image)."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return mask
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return np.where(labels == largest, 255, 0).astype(np.uint8)


def _fill_holes(mask: np.ndarray) -> np.ndarray:
    """Fill interior holes so lesions inside the blade count as leaf area."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return mask
    filled = np.zeros_like(mask)
    cv2.drawContours(filled, contours, -1, 255, thickness=cv2.FILLED)
    return filled


def _significant_components(mask: np.ndarray, min_ratio: float = 0.02) -> np.ndarray:
    """Keep every blob at least ``min_ratio`` of the largest blob's area.

    Unlike :func:`_largest_component` this preserves the *scattered islands* of
    green that remain when a leaf is mostly covered in lesions - discarding them
    is what makes a heavily diseased leaf appear tiny and its lesion ratio
    collapse.
    """
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return mask
    areas = stats[1:, cv2.CC_STAT_AREA]
    threshold = float(areas.max()) * min_ratio
    keep = np.zeros_like(mask)
    for index, area in enumerate(areas, start=1):
        if area >= threshold:
            keep[labels == index] = 255
    return keep


def _convex_hull_mask(mask: np.ndarray) -> np.ndarray:
    """Filled convex hull of every white pixel."""
    points = cv2.findNonZero(mask)
    if points is None:
        return mask
    hull = cv2.convexHull(points)
    out = np.zeros_like(mask)
    cv2.drawContours(out, [hull], -1, 255, thickness=cv2.FILLED)
    return out


def _drop_background_coloured(bgr: np.ndarray, hull: np.ndarray, vegetation: np.ndarray) -> np.ndarray:
    """Remove hull pixels whose colour matches the surrounding background.

    The convex hull of a *lobed* leaf (grape, tomato) reaches across the notches
    and swallows some background.  Comparing each hull pixel against the median
    colour outside the hull trims those pixels back out.  Green tissue is never
    removed, so a mis-estimated background can only under-correct.
    """
    outside = hull == 0
    if outside.sum() < 0.02 * hull.size:
        return hull  # leaf fills the frame - nothing reliable to compare against

    lab = cv2.cvtColor(cv2.GaussianBlur(bgr, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    background_reference = np.median(lab[outside], axis=0)
    distance = np.linalg.norm(lab - background_reference, axis=2)

    background_like = (distance < 18.0) & (hull > 0) & (vegetation == 0)
    refined = hull.copy()
    refined[background_like] = 0
    return refined


def segment_leaf(bgr: np.ndarray) -> np.ndarray:
    """Binary mask (uint8 0/255) of the leaf, background removed.

    Vegetation (Excess Green) is the *primary* cue rather than a broad hue
    window: brown soil and wooden benches fall inside the yellow-brown hue range
    that diseased tissue also occupies, so a hue-led mask happily swallows the
    background and destroys the area ratio.  ExG separates them cleanly.

    The leaf outline is then taken as the convex hull of the surviving green
    tissue, which recovers the full blade even when lesions cover most of it -
    a plain "largest connected component" underestimates the area by up to 80 %
    on a heavily diseased leaf, and that error goes straight into the severity
    percentage.
    """
    blurred = cv2.GaussianBlur(bgr, (5, 5), 0)
    exg = _excess_green(blurred)
    small_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    vegetation = (exg > VEGETATION_EXG).astype(np.uint8) * 255
    vegetation = cv2.morphologyEx(vegetation, cv2.MORPH_OPEN, small_kernel, iterations=1)
    vegetation = _significant_components(vegetation)

    if (vegetation > 0).sum() >= 0.005 * vegetation.size:
        hull = _convex_hull_mask(vegetation)
        mask = _drop_background_coloured(bgr, hull, vegetation)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, small_kernel, iterations=2)
        mask = _fill_holes(_largest_component(mask))
    else:
        # Fallback 1: an almost entirely necrotic/chlorotic leaf has no green
        # core left, so accept yellow-brown tissue by hue instead.
        hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)
        hue, saturation, value = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        tissue = (hue >= 8) & (hue <= 95) & (saturation >= 50) & (value >= 40)
        mask = tissue.astype(np.uint8) * 255
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, small_kernel, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, small_kernel, iterations=2)
        mask = _fill_holes(_largest_component(mask))

    # Fallback 2: segmentation collapsed entirely - analyse the central 80 %.
    if (mask > 0).sum() < 0.02 * mask.size:
        height, width = mask.shape
        mask = np.zeros_like(mask)
        mask[int(0.1 * height) : int(0.9 * height), int(0.1 * width) : int(0.9 * width)] = 255

    return mask


#: Below this Excess-Green value the tissue carries essentially no chlorophyll
#: signal and is treated as symptomatic regardless of the leaf's own statistics.
#: This is the one absolute cue - it is what lets a *completely* necrotic leaf
#: still be scored as severe, which a purely relative rule could never do.
DEAD_TISSUE_EXG = 0.02


def detect_lesions(bgr: np.ndarray, leaf_mask: np.ndarray) -> Tuple[np.ndarray, Dict[str, float]]:
    """Binary mask of symptomatic tissue *within* the leaf, plus diagnostics.

    All four symptom rules are expressed *relative to the leaf's own colour
    statistics* (percentiles of its healthy tissue) rather than as fixed
    thresholds.  That makes the estimate invariant to exposure, shade and
    cultivar: a dark cultivar photographed in low light and a bright one in
    full sun both yield the same reading, which fixed thresholds do not.
    """
    blurred = cv2.GaussianBlur(bgr, (3, 3), 0)
    hsv = cv2.cvtColor(blurred, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0].astype(np.float32)
    saturation = hsv[:, :, 1].astype(np.float32)
    value = hsv[:, :, 2].astype(np.float32)
    exg = _excess_green(blurred)

    leaf_bool = leaf_mask > 0
    leaf_pixels = int(leaf_bool.sum())
    if leaf_pixels == 0:
        return np.zeros_like(leaf_mask), {"leaf_pixels": 0.0}

    # Reference statistics of this particular leaf's healthy tissue.
    exg_ref = float(np.percentile(exg[leaf_bool], 75))
    value_ref = float(np.percentile(value[leaf_bool], 60))
    saturation_ref = float(np.percentile(saturation[leaf_bool], 60))

    # 1. Loss of green - markedly less chlorophyll than this leaf's healthy tissue.
    green_deficit = exg < (0.40 * exg_ref)
    # ... plus the absolute cue for tissue with no green left at all.
    dead_tissue = exg < DEAD_TISSUE_EXG

    # 2. Necrosis - substantially darker than the leaf's typical brightness.
    necrosis = value < (0.55 * value_ref)

    # 3. Chlorosis - yellow-orange hue AND a real reduction in greenness
    #    (the greenness test is what stops naturally yellow-green leaves from
    #    being flagged wholesale).
    chlorosis = (
        (hue >= 15)
        & (hue <= 38)
        & (saturation >= 0.5 * saturation_ref)
        & (exg < 0.65 * exg_ref)
    )
    # ... and an absolute counterpart, for the case where the WHOLE leaf has
    # yellowed: then there is no healthy tissue left to compare against and the
    # relative rule above stays silent.  Healthy green sits at hue >= 35 in
    # OpenCV's scale, so hue < 30 with real saturation is unambiguously
    # chlorotic rather than merely a yellow-green cultivar.
    absolute_chlorosis = (
        (hue >= 8) & (hue < 30) & (saturation >= 60) & (exg < 0.25)
    )
    chlorosis = chlorosis | absolute_chlorosis

    # 4. Powdery mildew - brighter and much less saturated than healthy tissue.
    powdery = (value > 1.20 * value_ref) & (saturation < 0.50 * saturation_ref)

    symptomatic = (green_deficit | dead_tissue | necrosis | chlorosis | powdery) & leaf_bool
    lesion_mask = (symptomatic.astype(np.uint8)) * 255

    # Remove speckle: veins and JPEG noise produce isolated pixels.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    lesion_mask = cv2.morphologyEx(lesion_mask, cv2.MORPH_OPEN, kernel, iterations=1)
    lesion_mask = cv2.morphologyEx(lesion_mask, cv2.MORPH_CLOSE, kernel, iterations=1)

    # Drop components smaller than 0.02 % of the leaf (noise, not lesions).
    min_area = max(int(0.0002 * leaf_pixels), 12)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(lesion_mask, connectivity=8)
    cleaned = np.zeros_like(lesion_mask)
    kept = 0
    largest_area = 0
    for index in range(1, count):
        area = int(stats[index, cv2.CC_STAT_AREA])
        if area >= min_area:
            cleaned[labels == index] = 255
            kept += 1
            largest_area = max(largest_area, area)

    diagnostics = {
        "leaf_pixels": float(leaf_pixels),
        "exg_ref_p75": exg_ref,
        "value_ref_p60": value_ref,
        "saturation_ref_p60": saturation_ref,
        "green_deficit_ratio": float((green_deficit & leaf_bool).sum()) / leaf_pixels,
        "chlorosis_ratio": float((chlorosis & leaf_bool).sum()) / leaf_pixels,
        "necrosis_ratio": float((necrosis & leaf_bool).sum()) / leaf_pixels,
        "powdery_ratio": float((powdery & leaf_bool).sum()) / leaf_pixels,
        "dead_tissue_ratio": float((dead_tissue & leaf_bool).sum()) / leaf_pixels,
        "lesion_components": float(kept),
        "largest_lesion_px": float(largest_area),
    }
    return cleaned, diagnostics


def classify_severity(percentage: float) -> Tuple[str, Tuple[float, float]]:
    """Map a diseased-area percentage to a severity band."""
    for name, low, high in SEVERITY_BANDS:
        if low <= percentage < high:
            return name, (low, high)
    return SEVERITY_BANDS[-1][0], (SEVERITY_BANDS[-1][1], SEVERITY_BANDS[-1][2])


# --------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------
def analyse_severity(
    bgr: np.ndarray,
    predicted_healthy: bool = False,
    max_side: int = 512,
) -> SeverityResult:
    """Estimate severity for a BGR image (as returned by ``cv2.imread``).

    ``predicted_healthy`` lets the classifier's verdict damp the CV estimate:
    when the network is confident the leaf is healthy, small colour variations
    (shadow, natural senescence) should not be reported as disease.
    """
    if bgr is None or bgr.size == 0:
        raise ValueError("Empty image passed to analyse_severity().")

    # Work on a bounded resolution for consistent thresholds and speed.
    height, width = bgr.shape[:2]
    scale = min(1.0, max_side / float(max(height, width)))
    if scale < 1.0:
        bgr = cv2.resize(bgr, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)

    leaf_mask = segment_leaf(bgr)
    lesion_mask, diagnostics = detect_lesions(bgr, leaf_mask)

    leaf_area = int((leaf_mask > 0).sum())
    lesion_area = int((lesion_mask > 0).sum())
    percentage = 100.0 * lesion_area / leaf_area if leaf_area else 0.0

    if predicted_healthy:
        # Trust the classifier: scale the CV reading down and cap it in the
        # healthy/mild region instead of contradicting the diagnosis outright.
        percentage = min(percentage * 0.35, 4.0)
        lesion_area = int(round(leaf_area * percentage / 100.0))

    contours, _ = cv2.findContours(lesion_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    lesion_count = len(contours)
    largest_ratio = float(diagnostics.get("largest_lesion_px", 0.0)) / leaf_area if leaf_area else 0.0

    level, band = classify_severity(percentage)

    # Confidence: high when the leaf is well segmented and the reading sits
    # clearly inside a band rather than on a boundary.
    coverage = leaf_area / float(leaf_mask.size)
    coverage_score = min(coverage / 0.25, 1.0)
    band_width = max(band[1] - band[0], 1e-6)
    distance_to_edge = min(percentage - band[0], band[1] - percentage) / band_width
    confidence = float(np.clip(0.55 + 0.3 * coverage_score + 0.3 * distance_to_edge, 0.3, 0.99))

    return SeverityResult(
        level=level,
        percentage=percentage,
        leaf_area_px=leaf_area,
        lesion_area_px=lesion_area,
        lesion_count=lesion_count,
        largest_lesion_ratio=largest_ratio,
        confidence=confidence,
        advice=SEVERITY_ADVICE[level],
        band=band,
        diagnostics=diagnostics,
    )


def severity_overlay(
    bgr: np.ndarray,
    alpha: float = 0.45,
    max_side: int = 512,
    outline_leaf: bool = True,
) -> np.ndarray:
    """Visual overlay: lesions tinted red, leaf outline in green.

    Returned as BGR so it can be encoded straight to PNG/JPEG by the backend.
    """
    height, width = bgr.shape[:2]
    scale = min(1.0, max_side / float(max(height, width)))
    if scale < 1.0:
        bgr = cv2.resize(bgr, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)

    leaf_mask = segment_leaf(bgr)
    lesion_mask, _ = detect_lesions(bgr, leaf_mask)

    overlay = bgr.copy()
    tint = np.zeros_like(bgr)
    tint[:, :, 2] = 255  # red channel in BGR
    lesion_bool = lesion_mask > 0
    overlay[lesion_bool] = cv2.addWeighted(bgr, 1 - alpha, tint, alpha, 0)[lesion_bool]

    if outline_leaf:
        contours, _ = cv2.findContours(leaf_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(overlay, contours, -1, (0, 220, 0), 2)

    return overlay


def analyse_severity_from_bytes(payload: bytes, predicted_healthy: bool = False) -> Optional[SeverityResult]:
    """Convenience wrapper for the API layer (decodes raw upload bytes)."""
    buffer = np.frombuffer(payload, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        return None
    return analyse_severity(image, predicted_healthy=predicted_healthy)
