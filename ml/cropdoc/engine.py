"""Training / validation engine: optimisers, schedulers, metrics, early stopping."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from tqdm import tqdm

from .config import OptimConfig
from .utils import AverageMeter, amp_supported, get_logger


# --------------------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------------------
@dataclass
class MetricResult:
    loss: float = 0.0
    accuracy: float = 0.0
    top3_accuracy: float = 0.0
    precision_macro: float = 0.0
    recall_macro: float = 0.0
    f1_macro: float = 0.0
    per_class_f1: Dict[str, float] = field(default_factory=dict)
    confusion_matrix: Optional[np.ndarray] = None

    def scalars(self, prefix: str = "") -> Dict[str, float]:
        return {
            f"{prefix}loss": self.loss,
            f"{prefix}accuracy": self.accuracy,
            f"{prefix}top3_accuracy": self.top3_accuracy,
            f"{prefix}precision_macro": self.precision_macro,
            f"{prefix}recall_macro": self.recall_macro,
            f"{prefix}f1_macro": self.f1_macro,
        }


def compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    probabilities: Optional[np.ndarray],
    class_names: Sequence[str],
    loss: float = 0.0,
) -> MetricResult:
    """Accuracy / macro-P / macro-R / macro-F1 / top-3 / confusion matrix.

    Macro-F1 is the headline number: it weights a rare disease as heavily as a
    common one, which matters for an imbalanced dataset like PlantVillage.
    """
    from sklearn.metrics import (
        confusion_matrix,
        f1_score,
        precision_score,
        recall_score,
    )

    num_classes = len(class_names)
    labels = list(range(num_classes))
    accuracy = float((y_true == y_pred).mean()) if y_true.size else 0.0

    top3 = 0.0
    if probabilities is not None and probabilities.size and num_classes >= 3:
        top3_indices = np.argsort(-probabilities, axis=1)[:, :3]
        top3 = float(np.mean([label in row for label, row in zip(y_true, top3_indices)]))
    elif probabilities is not None:
        top3 = accuracy

    per_class = f1_score(y_true, y_pred, labels=labels, average=None, zero_division=0)

    return MetricResult(
        loss=loss,
        accuracy=accuracy,
        top3_accuracy=top3,
        precision_macro=float(precision_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        recall_macro=float(recall_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        f1_macro=float(f1_score(y_true, y_pred, labels=labels, average="macro", zero_division=0)),
        per_class_f1={name: float(score) for name, score in zip(class_names, per_class)},
        confusion_matrix=confusion_matrix(y_true, y_pred, labels=labels),
    )


# --------------------------------------------------------------------------------------
# Optimiser / scheduler / loss
# --------------------------------------------------------------------------------------
def build_optimizer(param_groups: List[Dict[str, object]], cfg: OptimConfig) -> torch.optim.Optimizer:
    name = cfg.optimizer.lower()
    if name == "adamw":
        return torch.optim.AdamW(param_groups, lr=cfg.lr, weight_decay=cfg.weight_decay)
    if name == "adam":
        return torch.optim.Adam(param_groups, lr=cfg.lr, weight_decay=cfg.weight_decay)
    if name == "sgd":
        return torch.optim.SGD(
            param_groups, lr=cfg.lr, momentum=0.9, weight_decay=cfg.weight_decay, nesterov=True
        )
    if name == "rmsprop":
        return torch.optim.RMSprop(param_groups, lr=cfg.lr, weight_decay=cfg.weight_decay, momentum=0.9)
    raise ValueError(f"Unknown optimizer '{cfg.optimizer}'")


def build_scheduler(
    optimizer: torch.optim.Optimizer,
    cfg: OptimConfig,
    steps_per_epoch: int,
) -> Tuple[Optional[object], str]:
    """Returns ``(scheduler, step_mode)`` where ``step_mode`` is
    ``"batch"``, ``"epoch"`` or ``"metric"``."""
    name = (cfg.scheduler or "none").lower()

    if name == "cosine":
        total_steps = max(cfg.epochs * steps_per_epoch, 1)
        warmup_steps = max(cfg.warmup_epochs * steps_per_epoch, 0)

        def lr_lambda(step: int) -> float:
            if warmup_steps and step < warmup_steps:
                return (step + 1) / warmup_steps
            progress = (step - warmup_steps) / max(total_steps - warmup_steps, 1)
            return 0.5 * (1.0 + math.cos(math.pi * min(progress, 1.0)))

        return torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda), "batch"

    if name == "plateau":
        return (
            torch.optim.lr_scheduler.ReduceLROnPlateau(
                optimizer, mode="max", factor=0.3, patience=2, min_lr=1e-7
            ),
            "metric",
        )

    if name == "step":
        return torch.optim.lr_scheduler.StepLR(optimizer, step_size=max(cfg.epochs // 3, 1), gamma=0.1), "epoch"

    if name == "onecycle":
        max_lrs = [group.get("lr", cfg.lr) for group in optimizer.param_groups]
        return (
            torch.optim.lr_scheduler.OneCycleLR(
                optimizer,
                max_lr=max_lrs,
                epochs=cfg.epochs,
                steps_per_epoch=max(steps_per_epoch, 1),
                pct_start=0.3,
            ),
            "batch",
        )

    return None, "none"


def build_criterion(cfg: OptimConfig, class_weights: Optional[torch.Tensor] = None) -> nn.Module:
    """Cross-entropy with label smoothing (and optional class weights)."""
    return nn.CrossEntropyLoss(weight=class_weights, label_smoothing=cfg.label_smoothing)


# --------------------------------------------------------------------------------------
# Loops
# --------------------------------------------------------------------------------------
def train_one_epoch(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    optimizer: torch.optim.Optimizer,
    device: torch.device,
    cfg: OptimConfig,
    scaler: Optional[torch.cuda.amp.GradScaler] = None,
    scheduler: Optional[object] = None,
    scheduler_mode: str = "none",
    epoch: int = 0,
    log_every: int = 25,
    on_step: Optional[Callable[[int, float], None]] = None,
) -> Dict[str, float]:
    model.train()
    loss_meter, acc_meter = AverageMeter(), AverageMeter()
    use_amp = cfg.amp and amp_supported(device) and scaler is not None

    progress = tqdm(loader, desc=f"Epoch {epoch + 1} [train]", leave=False, dynamic_ncols=True)
    for step, (images, targets) in enumerate(progress):
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)

        optimizer.zero_grad(set_to_none=True)

        with torch.autocast(device_type=device.type, enabled=use_amp):
            logits = model(images)
            loss = criterion(logits, targets)

        if use_amp:
            scaler.scale(loss).backward()
            if cfg.grad_clip:
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
            scaler.step(optimizer)
            scaler.update()
        else:
            loss.backward()
            if cfg.grad_clip:
                torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
            optimizer.step()

        if scheduler is not None and scheduler_mode == "batch":
            scheduler.step()  # type: ignore[union-attr]

        batch_size = targets.size(0)
        accuracy = (logits.detach().argmax(1) == targets).float().mean().item()
        loss_meter.update(loss.item(), batch_size)
        acc_meter.update(accuracy, batch_size)

        if step % max(log_every, 1) == 0:
            progress.set_postfix(loss=f"{loss_meter.avg:.4f}", acc=f"{acc_meter.avg:.4f}")
        if on_step is not None:
            on_step(step, loss_meter.avg)

    return {"loss": loss_meter.avg, "accuracy": acc_meter.avg}


@torch.no_grad()
def evaluate(
    model: nn.Module,
    loader: DataLoader,
    criterion: Optional[nn.Module],
    device: torch.device,
    class_names: Sequence[str],
    description: str = "val",
) -> Tuple[MetricResult, np.ndarray, np.ndarray, np.ndarray]:
    """Run a full pass and return ``(metrics, y_true, y_pred, probabilities)``."""
    model.eval()
    loss_meter = AverageMeter()
    all_targets: List[np.ndarray] = []
    all_probabilities: List[np.ndarray] = []

    for images, targets in tqdm(loader, desc=f"[{description}]", leave=False, dynamic_ncols=True):
        images = images.to(device, non_blocking=True)
        targets = targets.to(device, non_blocking=True)
        logits = model(images)
        if criterion is not None:
            loss_meter.update(criterion(logits, targets).item(), targets.size(0))
        all_probabilities.append(torch.softmax(logits.float(), dim=1).cpu().numpy())
        all_targets.append(targets.cpu().numpy())

    if not all_targets:
        return MetricResult(), np.array([]), np.array([]), np.array([])

    y_true = np.concatenate(all_targets)
    probabilities = np.concatenate(all_probabilities)
    y_pred = probabilities.argmax(axis=1)
    metrics = compute_metrics(y_true, y_pred, probabilities, class_names, loss=loss_meter.avg)
    return metrics, y_true, y_pred, probabilities


# --------------------------------------------------------------------------------------
# Early stopping
# --------------------------------------------------------------------------------------
class EarlyStopping:
    """Stop when the monitored metric has not improved for ``patience`` epochs."""

    def __init__(self, patience: int = 6, mode: str = "max", min_delta: float = 1e-4) -> None:
        if mode not in {"min", "max"}:
            raise ValueError("mode must be 'min' or 'max'")
        self.patience = patience
        self.mode = mode
        self.min_delta = min_delta
        self.best: Optional[float] = None
        self.counter = 0
        self.should_stop = False

    def is_improvement(self, value: float) -> bool:
        if self.best is None:
            return True
        if self.mode == "max":
            return value > self.best + self.min_delta
        return value < self.best - self.min_delta

    def step(self, value: float) -> bool:
        """Returns True when ``value`` is a new best."""
        if self.is_improvement(value):
            self.best = value
            self.counter = 0
            return True
        self.counter += 1
        if self.patience > 0 and self.counter >= self.patience:
            self.should_stop = True
            get_logger().info(
                "Early stopping triggered (no improvement for %d epochs).", self.counter
            )
        return False
