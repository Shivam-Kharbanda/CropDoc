"""Generate a small **synthetic** leaf dataset so the whole stack can be run
end-to-end without first downloading the ~2 GB PlantVillage archive.

The images are procedurally drawn leaves: an elliptical blade with a midrib and
side veins, plus disease-specific lesions (dark necrotic spots, orange rust
pustules, white powdery patches, yellow mosaic mottling).  They are *not* a
substitute for real data - a model trained on them is only good enough to prove
that training, checkpointing, the API, Grad-CAM and the UI all work.

    python scripts/make_demo_dataset.py --output data/demo --per-class 60
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np

# A representative slice of the PlantVillage taxonomy: three crops, one healthy
# class each, and one disease per pathogen family.
DEMO_CLASSES: Dict[str, Dict[str, object]] = {
    "Tomato___healthy": {"leaf": (46, 130, 60), "lesion": None},
    "Tomato___Late_blight": {"leaf": (44, 120, 58), "lesion": "necrotic"},
    "Tomato___Tomato_mosaic_virus": {"leaf": (52, 140, 72), "lesion": "mosaic"},
    "Potato___healthy": {"leaf": (40, 118, 52), "lesion": None},
    "Potato___Early_blight": {"leaf": (42, 116, 55), "lesion": "concentric"},
    "Corn_(maize)___Common_rust_": {"leaf": (48, 132, 62), "lesion": "rust"},
    "Grape___healthy": {"leaf": (38, 112, 50), "lesion": None},
    "Squash___Powdery_mildew": {"leaf": (44, 126, 58), "lesion": "powdery"},
}

SPLIT_RATIOS: List[Tuple[str, float]] = [("train", 0.7), ("val", 0.15), ("test", 0.15)]


def _leaf_mask(size: int, rng: random.Random) -> np.ndarray:
    """Elliptical blade with a wobbly outline, centred in the frame."""
    mask = np.zeros((size, size), dtype=np.uint8)
    centre = (size // 2, size // 2)
    axes = (int(size * rng.uniform(0.30, 0.40)), int(size * rng.uniform(0.40, 0.47)))
    angle = rng.uniform(0, 180)
    cv2.ellipse(mask, centre, axes, angle, 0, 360, 255, -1)

    # Wobble the border so the outline is not a perfect ellipse.
    noise = np.zeros_like(mask, dtype=np.float32)
    cv2.randn(noise, 0, 40)
    noise = cv2.GaussianBlur(noise, (0, 0), size * 0.05)
    mask = np.where(mask.astype(np.float32) + noise > 120, 255, 0).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    return mask


def _draw_veins(image: np.ndarray, mask: np.ndarray, colour: Tuple[int, int, int], rng: random.Random) -> None:
    size = image.shape[0]
    centre = size // 2
    tip_top = (centre + rng.randint(-8, 8), int(size * 0.08))
    tip_bottom = (centre + rng.randint(-8, 8), int(size * 0.92))
    vein_colour = tuple(int(min(255, channel * 1.35 + 18)) for channel in colour)

    cv2.line(image, tip_top, tip_bottom, vein_colour, max(1, size // 110), cv2.LINE_AA)
    for step in range(6):
        t = 0.15 + step * 0.13
        y = int(tip_top[1] + t * (tip_bottom[1] - tip_top[1]))
        spread = int(size * 0.28 * math.sin(math.pi * t))
        cv2.line(image, (centre, y), (centre - spread, y - spread // 2), vein_colour, 1, cv2.LINE_AA)
        cv2.line(image, (centre, y), (centre + spread, y - spread // 2), vein_colour, 1, cv2.LINE_AA)
    image[mask == 0] = 0


def _add_lesions(image: np.ndarray, mask: np.ndarray, kind: str, rng: random.Random) -> None:
    """Paint disease-specific symptoms inside the leaf."""
    size = image.shape[0]
    points = np.column_stack(np.where(mask > 0))
    if points.size == 0:
        return

    def random_point() -> Tuple[int, int]:
        y, x = points[rng.randrange(len(points))]
        return int(x), int(y)

    if kind == "necrotic":  # late blight - irregular dark-brown water-soaked patches
        for _ in range(rng.randint(4, 9)):
            centre = random_point()
            radius = rng.randint(size // 22, size // 9)
            cv2.circle(image, centre, radius, (28, 42, 62), -1, cv2.LINE_AA)
            cv2.circle(image, centre, radius + rng.randint(2, 6), (52, 84, 110), 2, cv2.LINE_AA)

    elif kind == "concentric":  # early blight - target-like rings
        for _ in range(rng.randint(3, 6)):
            centre = random_point()
            radius = rng.randint(size // 18, size // 8)
            for ring in range(radius, 2, -max(2, radius // 4)):
                shade = 40 + (radius - ring) * 3
                cv2.circle(image, centre, ring, (min(shade, 90), min(shade + 30, 130), min(shade + 55, 160)), -1, cv2.LINE_AA)

    elif kind == "rust":  # common rust - small orange-brown pustules
        for _ in range(rng.randint(30, 70)):
            centre = random_point()
            radius = rng.randint(2, max(3, size // 45))
            cv2.circle(image, centre, radius, (30, 95, 165), -1, cv2.LINE_AA)

    elif kind == "powdery":  # powdery mildew - diffuse white talc-like patches
        overlay = image.copy()
        for _ in range(rng.randint(5, 11)):
            centre = random_point()
            axes = (rng.randint(size // 14, size // 6), rng.randint(size // 16, size // 7))
            cv2.ellipse(overlay, centre, axes, rng.uniform(0, 180), 0, 360, (232, 236, 238), -1, cv2.LINE_AA)
        blurred = cv2.GaussianBlur(overlay, (0, 0), size * 0.02)
        cv2.addWeighted(blurred, 0.6, image, 0.4, 0, image)
        image[mask == 0] = 0

    elif kind == "mosaic":  # mosaic virus - yellow-green mottling
        mottle = np.zeros_like(image, dtype=np.float32)
        cv2.randn(mottle, 0, 55)
        mottle = cv2.GaussianBlur(mottle, (0, 0), size * 0.035)
        mottle[:, :, 0] *= 0.2   # keep blue low
        mottle[:, :, 2] *= 1.5   # push red up -> yellow with the existing green
        blended = np.clip(image.astype(np.float32) + mottle, 0, 255).astype(np.uint8)
        image[:] = blended
        image[mask == 0] = 0


def render_leaf(class_name: str, size: int, rng: random.Random) -> np.ndarray:
    """Draw one synthetic leaf image (BGR)."""
    spec = DEMO_CLASSES[class_name]
    base_colour: Tuple[int, int, int] = spec["leaf"]  # type: ignore[assignment]

    # Soil-like background so the segmentation step has something to remove.
    background = np.full((size, size, 3), (58, 66, 82), dtype=np.uint8)
    noise = np.zeros_like(background, dtype=np.float32)
    cv2.randn(noise, 0, 18)
    background = np.clip(background.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    mask = _leaf_mask(size, rng)
    leaf = np.zeros_like(background)
    jitter = [rng.randint(-12, 12) for _ in range(3)]
    colour = tuple(int(np.clip(channel + delta, 0, 255)) for channel, delta in zip(base_colour, jitter))
    leaf[mask > 0] = colour

    texture = np.zeros_like(leaf, dtype=np.float32)
    cv2.randn(texture, 0, 12)
    leaf = np.clip(leaf.astype(np.float32) + texture, 0, 255).astype(np.uint8)
    leaf[mask == 0] = 0

    _draw_veins(leaf, mask, colour, rng)
    if spec["lesion"]:
        _add_lesions(leaf, mask, str(spec["lesion"]), rng)

    image = background.copy()
    image[mask > 0] = leaf[mask > 0]

    # Light vignette + blur so it does not look perfectly synthetic.
    image = cv2.GaussianBlur(image, (3, 3), 0)
    gradient = np.linspace(0.85, 1.1, size, dtype=np.float32)
    image = np.clip(image.astype(np.float32) * gradient[None, :, None], 0, 255).astype(np.uint8)
    return image


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a synthetic demo leaf dataset.")
    parser.add_argument("--output", type=str, default="data/demo")
    parser.add_argument("--per-class", type=int, default=60, help="Images per class (across all splits).")
    parser.add_argument("--size", type=int, default=224)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    np.random.seed(args.seed)
    output_root = Path(args.output)

    total = 0
    for class_name in DEMO_CLASSES:
        counts = {}
        remaining = args.per_class
        for index, (split, ratio) in enumerate(SPLIT_RATIOS):
            count = remaining if index == len(SPLIT_RATIOS) - 1 else max(1, int(round(args.per_class * ratio)))
            counts[split] = min(count, remaining)
            remaining -= counts[split]

        for split, count in counts.items():
            target_dir = output_root / split / class_name
            target_dir.mkdir(parents=True, exist_ok=True)
            for index in range(count):
                image = render_leaf(class_name, args.size, rng)
                cv2.imwrite(str(target_dir / f"{class_name}_{split}_{index:04d}.jpg"), image)
                total += 1
        print(f"  {class_name:<45} {counts}")

    print(f"\nWrote {total} synthetic images to {output_root.resolve()}")
    print("Next:  python -m cropdoc.train --config configs/demo.yaml")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
