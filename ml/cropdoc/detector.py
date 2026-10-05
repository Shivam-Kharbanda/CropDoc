"""Optional YOLOv11 leaf detector.

The synopsis lists YOLOv11 as *optional*.  Its role here is **localisation, not
diagnosis**: when a farmer photographs a whole plant, the detector crops the
individual leaves so the classifier sees the close-up it was trained on.

Ultralytics is an optional dependency - if it is not installed the backend
silently falls back to classifying the full frame.

    pip install ultralytics
    python -m cropdoc.detector --weights yolo11n.pt --image field.jpg
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

#: COCO class ids that plausibly bound plant material when using a generic
#: (non-fine-tuned) YOLO model: 58 = potted plant.  A model fine-tuned on leaves
#: should be used in production; pass ``keep_classes=None`` to accept all.
DEFAULT_KEEP_CLASSES: Tuple[int, ...] = (58,)


@dataclass
class Detection:
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float
    class_id: int
    class_name: str

    @property
    def area(self) -> int:
        return max(0, self.x2 - self.x1) * max(0, self.y2 - self.y1)

    def to_dict(self) -> dict:
        return {
            "bbox": [self.x1, self.y1, self.x2, self.y2],
            "confidence": round(self.confidence, 4),
            "class_id": self.class_id,
            "class_name": self.class_name,
            "area": self.area,
        }


class LeafDetector:
    """Thin wrapper around an Ultralytics YOLO model."""

    def __init__(
        self,
        weights: str = "yolo11n.pt",
        confidence: float = 0.25,
        iou: float = 0.45,
        device: Optional[str] = None,
        keep_classes: Optional[Sequence[int]] = DEFAULT_KEEP_CLASSES,
    ) -> None:
        try:
            from ultralytics import YOLO
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise ImportError(
                "ultralytics is not installed. Install it with `pip install ultralytics` "
                "or run the pipeline without the optional detector."
            ) from exc

        self.model = YOLO(weights)
        self.confidence = confidence
        self.iou = iou
        self.device = device
        self.keep_classes = tuple(keep_classes) if keep_classes else None

    @staticmethod
    def is_available() -> bool:
        """True when ultralytics can be imported."""
        try:
            import ultralytics  # noqa: F401

            return True
        except ImportError:
            return False

    def detect(self, bgr: np.ndarray) -> List[Detection]:
        """Run detection on a BGR image and return filtered boxes."""
        results = self.model.predict(
            source=bgr,
            conf=self.confidence,
            iou=self.iou,
            device=self.device,
            verbose=False,
        )
        detections: List[Detection] = []
        names = getattr(self.model, "names", {}) or {}
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                class_id = int(box.cls.item())
                if self.keep_classes is not None and class_id not in self.keep_classes:
                    continue
                x1, y1, x2, y2 = (int(round(v)) for v in box.xyxy[0].tolist())
                detections.append(
                    Detection(
                        x1=x1,
                        y1=y1,
                        x2=x2,
                        y2=y2,
                        confidence=float(box.conf.item()),
                        class_id=class_id,
                        class_name=str(names.get(class_id, class_id)),
                    )
                )
        detections.sort(key=lambda d: d.area, reverse=True)
        return detections

    def crop_leaves(
        self,
        bgr: np.ndarray,
        max_crops: int = 5,
        padding: float = 0.05,
    ) -> List[Tuple[np.ndarray, Detection]]:
        """Return padded crops for the largest detections."""
        height, width = bgr.shape[:2]
        crops: List[Tuple[np.ndarray, Detection]] = []
        for detection in self.detect(bgr)[:max_crops]:
            pad_x = int(padding * (detection.x2 - detection.x1))
            pad_y = int(padding * (detection.y2 - detection.y1))
            x1 = max(0, detection.x1 - pad_x)
            y1 = max(0, detection.y1 - pad_y)
            x2 = min(width, detection.x2 + pad_x)
            y2 = min(height, detection.y2 + pad_y)
            if x2 > x1 and y2 > y1:
                crops.append((bgr[y1:y2, x1:x2].copy(), detection))
        return crops

    @staticmethod
    def draw(bgr: np.ndarray, detections: Sequence[Detection]) -> np.ndarray:
        """Annotate an image with detection boxes."""
        annotated = bgr.copy()
        for detection in detections:
            cv2.rectangle(annotated, (detection.x1, detection.y1), (detection.x2, detection.y2), (0, 200, 255), 2)
            label = f"{detection.class_name} {detection.confidence:.2f}"
            cv2.putText(
                annotated,
                label,
                (detection.x1, max(detection.y1 - 6, 12)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 200, 255),
                1,
                cv2.LINE_AA,
            )
        return annotated


def main(argv: Optional[list[str]] = None) -> int:  # pragma: no cover - manual tool
    parser = argparse.ArgumentParser(description="Run the optional YOLOv11 leaf detector on an image.")
    parser.add_argument("--weights", type=str, default="yolo11n.pt")
    parser.add_argument("--image", type=str, required=True)
    parser.add_argument("--output", type=str, default="detections.jpg")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--all-classes", action="store_true", help="Do not filter by class id.")
    args = parser.parse_args(argv)

    image = cv2.imread(args.image)
    if image is None:
        raise SystemExit(f"Could not read {args.image}")

    detector = LeafDetector(
        weights=args.weights,
        confidence=args.conf,
        keep_classes=None if args.all_classes else DEFAULT_KEEP_CLASSES,
    )
    detections = detector.detect(image)
    print(f"{len(detections)} detection(s)")
    for detection in detections:
        print(" ", detection.to_dict())

    cv2.imwrite(args.output, LeafDetector.draw(image, detections))
    print(f"Annotated image -> {Path(args.output).resolve()}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
