"""Calibrate a trained checkpoint so the app can say how sure it really is.

    cd ml
    python -m cropdoc.calibrate --checkpoint runs/efficientnet_b0/best.pt

Writes ``calibration.json`` next to the checkpoint. It is fitted on the
**validation** split (never seen in training) and checked on the **test**
split, so the reported coverage is an honest estimate. Restart the backend
afterwards to load it.

On a CPU, ``--max-per-class 60`` calibrates in a couple of minutes using a
class-stratified subset of the validation images.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import numpy as np
import torch
from torch.utils.data import DataLoader

from .config import Config
from .data import LeafDataset, build_dataloaders
from .models import load_model_from_checkpoint
from .transforms import build_inference_transform
from .trust import CALIBRATION_FILENAME, calibrate, evaluate_sets, softmax
from .utils import load_checkpoint, resolve_device


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fit conformal prediction sets and an OOD threshold.")
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--data-root", type=str, default=None, help="Defaults to the root stored in the checkpoint.")
    parser.add_argument(
        "--alpha",
        type=str,
        default="auto",
        help="Allowed error rate (0.01 = 99%% coverage). 'auto' picks the strictest rate the model can honour.",
    )
    parser.add_argument("--max-per-class", type=int, default=0, help="Cap images per class (0 = all).")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--device", type=str, default="auto")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args(argv)


def _subsample(samples: Sequence[Tuple[str, int]], max_per_class: int, seed: int) -> List[Tuple[str, int]]:
    if max_per_class <= 0:
        return list(samples)
    grouped = defaultdict(list)
    for sample in samples:
        grouped[sample[1]].append(sample)
    rng = random.Random(seed)
    chosen: List[Tuple[str, int]] = []
    for label in sorted(grouped):
        items = grouped[label]
        rng.shuffle(items)
        chosen.extend(items[:max_per_class])
    return chosen


@torch.no_grad()
def collect_logits(model, dataset, device, batch_size: int) -> Tuple[np.ndarray, np.ndarray]:
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=False, num_workers=0)
    all_logits, all_labels = [], []
    model.eval()
    for images, labels in loader:
        all_logits.append(model(images.to(device)).float().cpu().numpy())
        all_labels.append(labels.numpy())
    return np.concatenate(all_logits), np.concatenate(all_labels)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    checkpoint_path = Path(args.checkpoint)
    device = resolve_device(args.device)

    checkpoint = load_checkpoint(checkpoint_path, map_location=device)
    config = Config.from_dict(checkpoint.get("config", {}))
    if args.data_root:
        config.data.root = args.data_root
    config.data.num_workers = 0

    model, class_names = load_model_from_checkpoint(checkpoint, map_location=device)
    model.to(device).eval()

    bundle = build_dataloaders(config.data, config.augmentation, seed=config.runtime.seed)
    if list(bundle.class_names) != list(class_names):
        raise SystemExit(
            "The dataset's classes do not match the checkpoint's classes - check --data-root."
        )
    val_dataset = bundle.datasets.get("val")
    if val_dataset is None or len(val_dataset) == 0:
        raise SystemExit(f"No validation images under {config.data.root}; calibration needs held-out data.")

    # Exactly the preprocessing the backend uses at serving time.
    normalization = checkpoint.get("normalization", {}) or {}
    transform = build_inference_transform(
        int(checkpoint.get("image_size", config.data.image_size)),
        normalization.get("mean", config.data.mean),
        normalization.get("std", config.data.std),
    )

    def subset(dataset) -> LeafDataset:
        return LeafDataset(_subsample(dataset.samples, args.max_per_class, args.seed), class_names, transform)

    calibration_set = subset(val_dataset)
    print(f"Calibrating on {len(calibration_set)} validation images ({len(class_names)} classes)...")
    logits, labels = collect_logits(model, calibration_set, device, args.batch_size)
    alpha = None if args.alpha.strip().lower() == "auto" else float(args.alpha)
    if alpha is not None and not 0.0 < alpha < 1.0:
        raise SystemExit("--alpha must be between 0 and 1, or 'auto'.")
    result = calibrate(logits, labels, class_names, alpha=alpha)
    result.created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    result.evaluation["validation"] = evaluate_sets(softmax(logits), labels, result.qhat)

    test_dataset = bundle.datasets.get("test")
    if test_dataset is not None and len(test_dataset):
        test_set = subset(test_dataset)
        print(f"Checking the guarantee on {len(test_set)} test images...")
        test_logits, test_labels = collect_logits(model, test_set, device, args.batch_size)
        result.evaluation["test"] = evaluate_sets(softmax(test_logits), test_labels, result.qhat)

    output = checkpoint_path.with_name(CALIBRATION_FILENAME)
    result.save(output)
    print(json.dumps({k: v for k, v in result.to_dict().items() if k != "class_names"}, indent=2))
    print(f"Saved {output}. Restart the backend to use it.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
