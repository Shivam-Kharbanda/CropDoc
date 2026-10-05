"""Standalone evaluation of a trained checkpoint.

    python -m cropdoc.evaluate --checkpoint runs/efficientnet_b0/best.pt \
        --data-root data/PlantVillage --split test
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from .config import Config
from .data import build_dataloaders
from .engine import evaluate as run_evaluation
from .models import load_model_from_checkpoint
from .reporting import save_classification_report, save_confusion_matrix, top_confusions
from .utils import load_checkpoint, resolve_device, save_json, setup_logging


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a trained crop-disease classifier.")
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--data-root", type=str, default=None, help="Defaults to the value stored in the checkpoint.")
    parser.add_argument("--split", type=str, default="test", choices=["train", "val", "test"])
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--device", type=str, default="auto")
    parser.add_argument("--output-dir", type=str, default=None, help="Defaults to <checkpoint dir>/eval_<split>.")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    checkpoint_path = Path(args.checkpoint)
    device = resolve_device(args.device)

    checkpoint = load_checkpoint(checkpoint_path, map_location=device)
    config = Config.from_dict(checkpoint.get("config", {}))
    if args.data_root:
        config.data.root = args.data_root
    if args.batch_size:
        config.data.batch_size = args.batch_size

    output_dir = Path(args.output_dir or checkpoint_path.parent / f"eval_{args.split}")
    output_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logging(output_dir)

    model, class_names = load_model_from_checkpoint(checkpoint, map_location=device)
    logger.info("Loaded %s (%d classes) from %s", checkpoint.get("arch"), len(class_names), checkpoint_path)

    bundle = build_dataloaders(config.data, config.augmentation, seed=config.runtime.seed)
    if bundle.class_names != class_names:
        logger.warning(
            "Dataset classes differ from the checkpoint's classes. "
            "Evaluating against the checkpoint's ordering; verify your data root."
        )

    loader = bundle.loaders.get(args.split)
    if loader is None:
        raise SystemExit(f"Split '{args.split}' contains no images under {config.data.root}.")

    criterion = torch.nn.CrossEntropyLoss()
    metrics, y_true, y_pred, probabilities = run_evaluation(
        model, loader, criterion, device, class_names, args.split
    )

    logger.info(
        "%s | acc %.4f | top3 %.4f | macro-F1 %.4f | macro-P %.4f | macro-R %.4f",
        args.split.upper(),
        metrics.accuracy,
        metrics.top3_accuracy,
        metrics.f1_macro,
        metrics.precision_macro,
        metrics.recall_macro,
    )

    payload = {
        "checkpoint": str(checkpoint_path),
        "split": args.split,
        "num_images": int(len(y_true)),
        **metrics.scalars(),
        "per_class_f1": metrics.per_class_f1,
    }

    if metrics.confusion_matrix is not None:
        save_confusion_matrix(metrics.confusion_matrix, class_names, output_dir / "confusion_matrix.png")
        np.savetxt(output_dir / "confusion_matrix.csv", metrics.confusion_matrix, fmt="%d", delimiter=",")
        payload["top_confusions"] = top_confusions(metrics.confusion_matrix, class_names)

    report = save_classification_report(y_true, y_pred, class_names, output_dir / "classification_report.txt")
    print(report)

    # Per-image predictions, handy for error analysis in the report.
    np.savez_compressed(
        output_dir / "predictions.npz",
        y_true=y_true,
        y_pred=y_pred,
        probabilities=probabilities,
        class_names=np.array(class_names),
    )

    save_json(output_dir / "metrics.json", payload)
    print(json.dumps({k: v for k, v in payload.items() if k not in {"per_class_f1", "top_confusions"}}, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
