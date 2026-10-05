"""Figures and text reports produced after training/evaluation.

Everything here degrades gracefully: if matplotlib is not installed the run
continues and only logs a warning (plots are for the project report, not for
the model itself).
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np

from .utils import get_logger


def _matplotlib():
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        return plt
    except ImportError:  # pragma: no cover - optional dependency
        get_logger().warning("matplotlib not installed - skipping figure generation.")
        return None


def save_training_curves(history: Sequence[Dict[str, float]], path: str | Path) -> None:
    """Loss / accuracy / F1 / LR curves in a single 2x2 figure."""
    plt = _matplotlib()
    if plt is None or not history:
        return

    epochs = [record["epoch"] for record in history]
    figure, axes = plt.subplots(2, 2, figsize=(12, 8))
    figure.suptitle("Training progress - Smart Crop Disease Detection", fontsize=13)

    axes[0][0].plot(epochs, [r.get("train_loss", 0) for r in history], label="train")
    axes[0][0].plot(epochs, [r.get("val_loss", 0) for r in history], label="val")
    axes[0][0].set_title("Loss")
    axes[0][0].set_xlabel("epoch")
    axes[0][0].legend()
    axes[0][0].grid(alpha=0.3)

    axes[0][1].plot(epochs, [r.get("train_accuracy", 0) for r in history], label="train")
    axes[0][1].plot(epochs, [r.get("val_accuracy", 0) for r in history], label="val")
    axes[0][1].set_title("Accuracy")
    axes[0][1].set_xlabel("epoch")
    axes[0][1].legend()
    axes[0][1].grid(alpha=0.3)

    axes[1][0].plot(epochs, [r.get("val_f1_macro", 0) for r in history], color="tab:green")
    axes[1][0].set_title("Validation macro-F1")
    axes[1][0].set_xlabel("epoch")
    axes[1][0].grid(alpha=0.3)

    axes[1][1].plot(epochs, [r.get("lr", 0) for r in history], color="tab:red")
    axes[1][1].set_title("Learning rate")
    axes[1][1].set_xlabel("epoch")
    axes[1][1].set_yscale("log")
    axes[1][1].grid(alpha=0.3)

    figure.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=140)
    plt.close(figure)
    get_logger().info("Saved training curves -> %s", path)


def save_confusion_matrix(
    matrix: np.ndarray,
    class_names: Sequence[str],
    path: str | Path,
    normalize: bool = True,
) -> None:
    """Row-normalised confusion matrix heatmap."""
    plt = _matplotlib()
    if plt is None:
        return

    data = matrix.astype(np.float64)
    if normalize:
        row_sums = data.sum(axis=1, keepdims=True)
        row_sums[row_sums == 0] = 1.0
        data = data / row_sums

    size = max(8, min(0.42 * len(class_names), 26))
    figure, axis = plt.subplots(figsize=(size, size))
    image = axis.imshow(data, interpolation="nearest", cmap="viridis", vmin=0, vmax=1 if normalize else None)
    figure.colorbar(image, ax=axis, fraction=0.046, pad=0.04)

    short_names = [name.replace("___", " / ").replace("_", " ")[:32] for name in class_names]
    axis.set_xticks(range(len(class_names)))
    axis.set_yticks(range(len(class_names)))
    axis.set_xticklabels(short_names, rotation=90, fontsize=7)
    axis.set_yticklabels(short_names, fontsize=7)
    axis.set_xlabel("Predicted")
    axis.set_ylabel("True")
    axis.set_title("Confusion matrix" + (" (row-normalised)" if normalize else ""))

    figure.tight_layout()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=150)
    plt.close(figure)
    get_logger().info("Saved confusion matrix -> %s", path)


def save_classification_report(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    class_names: Sequence[str],
    path: str | Path,
) -> str:
    """Per-class precision / recall / F1 table (sklearn text format)."""
    from sklearn.metrics import classification_report

    report = classification_report(
        y_true,
        y_pred,
        labels=list(range(len(class_names))),
        target_names=list(class_names),
        digits=4,
        zero_division=0,
    )
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(report, encoding="utf-8")
    get_logger().info("Saved classification report -> %s", path)
    return report


def top_confusions(
    matrix: np.ndarray,
    class_names: Sequence[str],
    limit: int = 15,
) -> List[Dict[str, object]]:
    """Most frequent off-diagonal mistakes - useful for the analysis chapter."""
    pairs: List[Dict[str, object]] = []
    for true_index in range(matrix.shape[0]):
        for pred_index in range(matrix.shape[1]):
            if true_index == pred_index or matrix[true_index][pred_index] == 0:
                continue
            pairs.append(
                {
                    "true": class_names[true_index],
                    "predicted": class_names[pred_index],
                    "count": int(matrix[true_index][pred_index]),
                }
            )
    pairs.sort(key=lambda item: item["count"], reverse=True)  # type: ignore[arg-type,return-value]
    return pairs[:limit]
