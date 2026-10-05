"""Shared fixtures: procedurally drawn leaves with a *known* lesion area.

Having ground truth lets the severity tests assert real numbers instead of just
"it returned something".
"""

from __future__ import annotations

import math
from typing import Tuple

import cv2
import numpy as np
import pytest

LEAF_GREEN = (50, 130, 60)      # BGR
LESION_BROWN = (30, 45, 65)     # BGR
BACKGROUND_GREY = (120, 120, 120)


def draw_leaf(
    size: int = 400,
    lesion_fraction: float = 0.0,
    leaf_bgr: Tuple[int, int, int] = LEAF_GREEN,
    lesion_bgr: Tuple[int, int, int] = LESION_BROWN,
    background: Tuple[int, int, int] = BACKGROUND_GREY,
    noise: float = 8.0,
    lobed: bool = False,
    seed: int = 0,
) -> Tuple[np.ndarray, float, int]:
    """Return ``(bgr_image, actual_lesion_percentage, leaf_area_px)``."""
    rng = np.random.default_rng(seed)
    image = np.full((size, size, 3), background, dtype=np.uint8)
    leaf_mask = np.zeros((size, size), np.uint8)

    if lobed:
        points = []
        for degrees in range(360):
            angle = math.radians(degrees)
            radius = size * 0.35 + size * 0.11 * math.cos(5 * angle)
            points.append([int(size / 2 + radius * math.cos(angle)),
                           int(size / 2 + radius * math.sin(angle))])
        cv2.fillPoly(leaf_mask, [np.array(points)], 255)
    else:
        cv2.ellipse(leaf_mask, (size // 2, size // 2),
                    (int(size * 0.33), int(size * 0.44)), 0, 0, 360, 255, -1)

    leaf_area = int((leaf_mask > 0).sum())
    image[leaf_mask > 0] = leaf_bgr

    grain = np.zeros_like(image, dtype=np.float32)
    cv2.randn(grain, 0, noise)
    image = np.clip(image.astype(np.float32) + grain, 0, 255).astype(np.uint8)
    image[leaf_mask == 0] = background

    lesion_mask = np.zeros_like(leaf_mask)
    target = int(leaf_area * lesion_fraction)
    if target > 0:
        candidates = np.column_stack(np.where(leaf_mask > 0))
        placed, guard = 0, 0
        while placed < target and guard < 4000:
            guard += 1
            y, x = candidates[rng.integers(len(candidates))]
            radius = int(rng.integers(max(3, size // 60), max(5, size // 22)))
            blob = np.zeros_like(leaf_mask)
            cv2.circle(blob, (int(x), int(y)), radius, 255, -1)
            lesion_mask = cv2.bitwise_or(lesion_mask, cv2.bitwise_and(blob, leaf_mask))
            placed = int((lesion_mask > 0).sum())
    image[lesion_mask > 0] = lesion_bgr

    actual_pct = 100.0 * float((lesion_mask > 0).sum()) / leaf_area
    return image, actual_pct, leaf_area


@pytest.fixture
def healthy_leaf() -> np.ndarray:
    image, _, _ = draw_leaf(lesion_fraction=0.0, seed=1)
    return image


@pytest.fixture
def diseased_leaf() -> Tuple[np.ndarray, float]:
    image, actual, _ = draw_leaf(lesion_fraction=0.20, seed=2)
    return image, actual


@pytest.fixture
def leaf_jpeg_bytes(healthy_leaf: np.ndarray) -> bytes:
    ok, buffer = cv2.imencode(".jpg", healthy_leaf)
    assert ok
    return buffer.tobytes()
