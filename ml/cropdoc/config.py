"""Typed, YAML-backed configuration for training and evaluation."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class DataConfig:
    """Where the images live and how they are split."""

    root: str = "data/PlantVillage"
    #: Optional second dataset merged in for real-world robustness (PlantDoc).
    extra_roots: List[str] = field(default_factory=list)
    image_size: int = 224
    #: Used only when the dataset is a single flat ImageFolder that must be split.
    val_split: float = 0.15
    test_split: float = 0.15
    #: If the root already contains train/ val/ test/ folders, they are used directly.
    use_predefined_splits: bool = True
    batch_size: int = 32
    num_workers: int = 4
    pin_memory: bool = True
    #: Oversample rare classes with a WeightedRandomSampler.
    balance_classes: bool = True
    mean: List[float] = field(default_factory=lambda: [0.485, 0.456, 0.406])
    std: List[float] = field(default_factory=lambda: [0.229, 0.224, 0.225])


@dataclass
class AugmentationConfig:
    """Training-time augmentation knobs (kept explicit for the report)."""

    horizontal_flip: float = 0.5
    vertical_flip: float = 0.2
    rotation_degrees: float = 25.0
    color_jitter: float = 0.2
    random_resized_crop_scale: List[float] = field(default_factory=lambda: [0.7, 1.0])
    gaussian_blur: float = 0.1
    random_erasing: float = 0.15


@dataclass
class ModelConfig:
    """Backbone selection.  ``efficientnet_b0`` and ``resnet50`` are the two
    architectures named in the project synopsis."""

    name: str = "efficientnet_b0"
    pretrained: bool = True
    dropout: float = 0.3
    #: Freeze the backbone for the first N epochs (feature-extraction warm-up).
    freeze_backbone_epochs: int = 2


@dataclass
class OptimConfig:
    epochs: int = 25
    lr: float = 3e-4
    #: Learning rate used for the pretrained backbone (discriminative fine-tuning).
    backbone_lr: float = 3e-5
    weight_decay: float = 1e-4
    optimizer: str = "adamw"
    scheduler: str = "cosine"  # cosine | plateau | step | none
    warmup_epochs: int = 1
    label_smoothing: float = 0.1
    grad_clip: float = 1.0
    amp: bool = True
    early_stopping_patience: int = 6
    #: Metric that drives checkpointing / early stopping.
    monitor: str = "val_f1_macro"


@dataclass
class RuntimeConfig:
    seed: int = 42
    device: str = "auto"  # auto | cuda | mps | cpu
    output_dir: str = "runs/efficientnet_b0"
    experiment_name: str = "cropdoc"
    log_every: int = 25
    tensorboard: bool = True
    save_last: bool = True


@dataclass
class Config:
    data: DataConfig = field(default_factory=DataConfig)
    augmentation: AugmentationConfig = field(default_factory=AugmentationConfig)
    model: ModelConfig = field(default_factory=ModelConfig)
    optim: OptimConfig = field(default_factory=OptimConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)

    # -- (de)serialisation -------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(self.to_dict(), sort_keys=False), encoding="utf-8")

    @classmethod
    def from_dict(cls, payload: Optional[Dict[str, Any]]) -> "Config":
        payload = payload or {}
        return cls(
            data=DataConfig(**payload.get("data", {})),
            augmentation=AugmentationConfig(**payload.get("augmentation", {})),
            model=ModelConfig(**payload.get("model", {})),
            optim=OptimConfig(**payload.get("optim", {})),
            runtime=RuntimeConfig(**payload.get("runtime", {})),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(payload)

    # -- CLI overrides -----------------------------------------------------------------
    def apply_overrides(self, overrides: Dict[str, Any]) -> "Config":
        """Apply ``section.field=value`` style overrides coming from argparse.

        ``None`` values are ignored so that "flag not passed" never clobbers the
        YAML default.
        """
        for dotted, value in overrides.items():
            if value is None:
                continue
            section_name, _, field_name = dotted.partition(".")
            section = getattr(self, section_name, None)
            if section is None or not hasattr(section, field_name):
                raise KeyError(f"Unknown config override: {dotted}")
            setattr(section, field_name, value)
        return self
