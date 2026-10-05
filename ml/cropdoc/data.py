"""Dataset discovery, stratified splitting and DataLoader construction.

Supports two on-disk layouts:

1. **Pre-split** (what ``scripts/prepare_dataset.py`` produces)::

       root/train/<class>/*.jpg
       root/val/<class>/*.jpg
       root/test/<class>/*.jpg

2. **Flat ImageFolder** (raw PlantVillage download)::

       root/<class>/*.jpg

   In this case a *stratified* train/val/test split is generated on the fly so
   every class keeps its proportion in each split.

``extra_roots`` lets a second dataset (PlantDoc - real field photographs) be
merged into the same class space for robustness; classes missing from the extra
dataset are simply skipped.

The worker-count guard and the split helper follow the approach used in the
reference repository (Daraan/CropAndWeedDetection, ``utils.py``), adapted here
for image *classification* with stratification.
"""

from __future__ import annotations

import os
import warnings
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler

from .config import AugmentationConfig, DataConfig
from .transforms import build_eval_transform, build_train_transform

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".JPG", ".JPEG", ".PNG"}
SPLIT_NAMES = ("train", "val", "test")


# --------------------------------------------------------------------------------------
# Dataset
# --------------------------------------------------------------------------------------
class LeafDataset(Dataset):
    """List-of-(path, label) dataset with a shared class vocabulary.

    Using an explicit sample list (rather than ``ImageFolder``) is what allows a
    single class index space to span several dataset roots.
    """

    def __init__(
        self,
        samples: Sequence[Tuple[str, int]],
        class_names: Sequence[str],
        transform=None,
    ) -> None:
        self.samples = list(samples)
        self.class_names = list(class_names)
        self.transform = transform

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, index: int):
        path, label = self.samples[index]
        try:
            image = Image.open(path).convert("RGB")
        except (OSError, ValueError) as exc:  # truncated / corrupt file
            warnings.warn(f"Unreadable image {path} ({exc}); substituting a blank frame.", stacklevel=2)
            image = Image.new("RGB", (224, 224), (0, 0, 0))
        if self.transform is not None:
            image = self.transform(image)
        return image, label

    @property
    def targets(self) -> List[int]:
        return [label for _, label in self.samples]

    def class_counts(self) -> Dict[str, int]:
        counter = Counter(self.targets)
        return {self.class_names[index]: counter.get(index, 0) for index in range(len(self.class_names))}


# --------------------------------------------------------------------------------------
# Discovery helpers
# --------------------------------------------------------------------------------------
def _is_image(path: Path) -> bool:
    return path.suffix in IMAGE_EXTENSIONS


def list_class_dirs(root: Path) -> List[str]:
    """Immediate sub-directories that contain at least one image."""
    if not root.exists():
        return []
    names = []
    for child in sorted(root.iterdir()):
        if child.is_dir() and any(_is_image(f) for f in child.iterdir() if f.is_file()):
            names.append(child.name)
    return names


def has_predefined_splits(root: Path) -> bool:
    """True when ``root`` contains train/ and val/ sub-directories."""
    return (root / "train").is_dir() and (root / "val").is_dir()


def collect_samples(root: Path, class_to_index: Dict[str, int]) -> List[Tuple[str, int]]:
    """All images under ``root/<class>/`` mapped to the shared index space."""
    samples: List[Tuple[str, int]] = []
    for class_name, index in class_to_index.items():
        class_dir = root / class_name
        if not class_dir.is_dir():
            continue
        for file_path in sorted(class_dir.rglob("*")):
            if file_path.is_file() and _is_image(file_path):
                samples.append((str(file_path), index))
    return samples


def discover_class_names(roots: Sequence[Path]) -> List[str]:
    """Union of class folders across every root (and across split folders)."""
    names: set[str] = set()
    for root in roots:
        if has_predefined_splits(root):
            for split in SPLIT_NAMES:
                names.update(list_class_dirs(root / split))
        else:
            names.update(list_class_dirs(root))
    return sorted(names)


def stratified_split(
    samples: Sequence[Tuple[str, int]],
    val_split: float,
    test_split: float,
    seed: int = 42,
) -> Dict[str, List[Tuple[str, int]]]:
    """Split while preserving each class's proportion in every partition.

    Classes with very few images always keep at least one sample in train.
    """
    if not 0.0 <= val_split < 1.0 or not 0.0 <= test_split < 1.0:
        raise ValueError("val_split and test_split must be in [0, 1)")
    if val_split + test_split >= 1.0:
        raise ValueError("val_split + test_split must be < 1.0")

    rng = np.random.default_rng(seed)
    by_class: Dict[int, List[Tuple[str, int]]] = {}
    for sample in samples:
        by_class.setdefault(sample[1], []).append(sample)

    splits: Dict[str, List[Tuple[str, int]]] = {name: [] for name in SPLIT_NAMES}
    for label in sorted(by_class):
        items = by_class[label]
        order = rng.permutation(len(items))
        shuffled = [items[i] for i in order]
        total = len(shuffled)

        n_test = int(round(total * test_split))
        n_val = int(round(total * val_split))
        # Never starve the training split.
        while total - n_val - n_test < 1 and (n_val + n_test) > 0:
            if n_test >= n_val:
                n_test -= 1
            else:
                n_val -= 1

        splits["test"].extend(shuffled[:n_test])
        splits["val"].extend(shuffled[n_test : n_test + n_val])
        splits["train"].extend(shuffled[n_test + n_val :])

    for name in SPLIT_NAMES:
        rng.shuffle(splits[name])  # type: ignore[arg-type]
    return splits


def check_worker_count(requested_workers: int) -> int:
    """Clamp ``num_workers`` to the number of usable CPUs.

    Ported from the reference repository's ``utils.check_worker_count`` (which
    in turn mirrors the guard inside ``torch.utils.data.DataLoader``); oversized
    worker pools are a frequent cause of stalled training on shared machines.
    """
    max_suggested: Optional[int] = None
    if hasattr(os, "sched_getaffinity"):
        try:
            max_suggested = len(os.sched_getaffinity(0))  # type: ignore[attr-defined]
        except Exception:  # pragma: no cover - platform dependent
            max_suggested = None
    if max_suggested is None:
        max_suggested = os.cpu_count()
    if max_suggested is None:
        return requested_workers
    if requested_workers > max_suggested:
        warnings.warn(
            f"num_workers={requested_workers} exceeds the {max_suggested} available CPUs; "
            f"clamping to {max_suggested}.",
            stacklevel=2,
        )
        return max_suggested
    return requested_workers


def make_balanced_sampler(targets: Sequence[int], num_classes: int) -> WeightedRandomSampler:
    """Inverse-frequency sampler so rare diseases are not drowned out.

    PlantVillage is noticeably imbalanced (e.g. ~5 000 Orange HLB images vs ~150
    Potato healthy), which otherwise biases the model toward the majority class.
    """
    counts = np.bincount(np.asarray(targets, dtype=np.int64), minlength=num_classes).astype(np.float64)
    counts[counts == 0] = 1.0
    class_weights = 1.0 / counts
    sample_weights = class_weights[np.asarray(targets, dtype=np.int64)]
    return WeightedRandomSampler(
        weights=torch.as_tensor(sample_weights, dtype=torch.double),
        num_samples=len(targets),
        replacement=True,
    )


def class_weights_for_loss(targets: Sequence[int], num_classes: int) -> torch.Tensor:
    """Normalised inverse-frequency weights for ``CrossEntropyLoss``."""
    counts = np.bincount(np.asarray(targets, dtype=np.int64), minlength=num_classes).astype(np.float64)
    counts[counts == 0] = 1.0
    weights = counts.sum() / (num_classes * counts)
    return torch.as_tensor(weights, dtype=torch.float32)


# --------------------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------------------
class DataBundle:
    """Everything the training loop needs, assembled once."""

    def __init__(
        self,
        class_names: List[str],
        datasets: Dict[str, LeafDataset],
        loaders: Dict[str, Optional[DataLoader]],
    ) -> None:
        self.class_names = class_names
        self.datasets = datasets
        self.loaders = loaders

    @property
    def num_classes(self) -> int:
        return len(self.class_names)

    @property
    def train_loader(self) -> DataLoader:
        loader = self.loaders["train"]
        if loader is None:
            raise RuntimeError("No training data was found.")
        return loader

    @property
    def val_loader(self) -> Optional[DataLoader]:
        return self.loaders.get("val")

    @property
    def test_loader(self) -> Optional[DataLoader]:
        return self.loaders.get("test")

    def summary(self) -> Dict[str, Dict[str, int]]:
        return {name: dataset.class_counts() for name, dataset in self.datasets.items()}


def build_dataloaders(
    data_cfg: DataConfig,
    aug_cfg: AugmentationConfig,
    seed: int = 42,
) -> DataBundle:
    """Build train/val/test loaders from the configured dataset root(s)."""
    roots = [Path(data_cfg.root)] + [Path(extra) for extra in data_cfg.extra_roots]
    missing = [str(root) for root in roots if not root.exists()]
    if missing:
        raise FileNotFoundError(
            "Dataset root(s) not found: "
            + ", ".join(missing)
            + "\nDownload PlantVillage/PlantDoc first (see ml/scripts/download_datasets.py) "
              "or generate the demo set with ml/scripts/make_demo_dataset.py."
        )

    class_names = discover_class_names(roots)
    if not class_names:
        raise RuntimeError(f"No class folders with images found under {roots}.")
    class_to_index = {name: index for index, name in enumerate(class_names)}

    split_samples: Dict[str, List[Tuple[str, int]]] = {name: [] for name in SPLIT_NAMES}
    for root in roots:
        if data_cfg.use_predefined_splits and has_predefined_splits(root):
            for split in SPLIT_NAMES:
                split_dir = root / split
                if split_dir.is_dir():
                    split_samples[split].extend(collect_samples(split_dir, class_to_index))
        else:
            flat = collect_samples(root, class_to_index)
            generated = stratified_split(flat, data_cfg.val_split, data_cfg.test_split, seed=seed)
            for split in SPLIT_NAMES:
                split_samples[split].extend(generated[split])

    train_transform = build_train_transform(data_cfg, aug_cfg)
    eval_transform = build_eval_transform(data_cfg)

    datasets: Dict[str, LeafDataset] = {}
    loaders: Dict[str, Optional[DataLoader]] = {}
    workers = check_worker_count(data_cfg.num_workers)

    for split in SPLIT_NAMES:
        samples = split_samples[split]
        if not samples:
            loaders[split] = None
            continue
        is_train = split == "train"
        dataset = LeafDataset(
            samples,
            class_names,
            transform=train_transform if is_train else eval_transform,
        )
        datasets[split] = dataset

        sampler = None
        shuffle = False
        if is_train:
            if data_cfg.balance_classes:
                sampler = make_balanced_sampler(dataset.targets, len(class_names))
            else:
                shuffle = True

        loaders[split] = DataLoader(
            dataset,
            batch_size=data_cfg.batch_size,
            shuffle=shuffle,
            sampler=sampler,
            num_workers=workers,
            pin_memory=data_cfg.pin_memory and torch.cuda.is_available(),
            drop_last=is_train and len(dataset) > data_cfg.batch_size,
            persistent_workers=workers > 0,
        )

    return DataBundle(class_names, datasets, loaders)
