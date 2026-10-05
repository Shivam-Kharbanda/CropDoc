"""Small shared helpers: seeding, device selection, meters, logging, checkpoints."""

from __future__ import annotations

import json
import logging
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import torch

LOGGER_NAME = "cropdoc"


def setup_logging(output_dir: Optional[str | Path] = None, level: int = logging.INFO) -> logging.Logger:
    """Console logger, plus a ``train.log`` file when an output dir is given."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%H:%M:%S")

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    logger.addHandler(console)

    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(output_dir / "train.log", encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)


def seed_everything(seed: int = 42, deterministic: bool = False) -> None:
    """Make a run reproducible across python / numpy / torch."""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)
    if deterministic:
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
    else:
        torch.backends.cudnn.benchmark = True


def resolve_device(preference: str = "auto") -> torch.device:
    """Pick CUDA, then Apple-silicon MPS, then CPU."""
    preference = (preference or "auto").lower()
    if preference != "auto":
        return torch.device(preference)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def amp_supported(device: torch.device) -> bool:
    """Mixed precision is only worth enabling on CUDA."""
    return device.type == "cuda"


class AverageMeter:
    """Running mean of a scalar (loss, accuracy, ...)."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.sum = 0.0
        self.count = 0
        self.avg = 0.0
        self.last = 0.0

    def update(self, value: float, n: int = 1) -> None:
        self.last = float(value)
        self.sum += float(value) * n
        self.count += n
        self.avg = self.sum / max(self.count, 1)


@dataclass
class Timer:
    """Context manager reporting wall-clock seconds."""

    label: str = "block"
    seconds: float = 0.0

    def __enter__(self) -> "Timer":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.seconds = time.perf_counter() - self._start


def count_parameters(model: torch.nn.Module) -> Dict[str, int]:
    total = sum(p.numel() for p in model.parameters())
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    return {"total": total, "trainable": trainable, "frozen": total - trainable}


def save_json(path: str | Path, payload: Dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def save_checkpoint(
    path: str | Path,
    model: torch.nn.Module,
    class_names: list[str],
    config: Dict[str, Any],
    epoch: int,
    metrics: Dict[str, float],
    optimizer: Optional[torch.optim.Optimizer] = None,
) -> None:
    """Checkpoint carries everything the backend needs to rebuild the model."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "model_state": model.state_dict(),
        "class_names": list(class_names),
        "config": config,
        "epoch": epoch,
        "metrics": metrics,
        "arch": config.get("model", {}).get("name", "unknown"),
        "image_size": config.get("data", {}).get("image_size", 224),
        "normalization": {
            "mean": config.get("data", {}).get("mean", [0.485, 0.456, 0.406]),
            "std": config.get("data", {}).get("std", [0.229, 0.224, 0.225]),
        },
    }
    if optimizer is not None:
        payload["optimizer_state"] = optimizer.state_dict()
    torch.save(payload, path)


def load_checkpoint(path: str | Path, map_location: str | torch.device = "cpu") -> Dict[str, Any]:
    """Load a checkpoint saved by :func:`save_checkpoint`.

    ``weights_only=False`` is required because the checkpoint stores the config
    dictionary alongside the tensors; only load checkpoints you produced.
    """
    try:
        return torch.load(path, map_location=map_location, weights_only=False)
    except TypeError:  # torch < 2.0 has no weights_only kwarg
        return torch.load(path, map_location=map_location)


def human_time(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"
