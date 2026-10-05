"""Image pre-processing / augmentation pipelines (torchvision transforms v1).

Kept in one place so that training, evaluation and the FastAPI inference service
apply *exactly* the same normalisation - a very common source of accuracy drop
between notebook and production.
"""

from __future__ import annotations

from typing import List, Sequence

from torchvision import transforms

from .config import AugmentationConfig, DataConfig


def build_train_transform(data: DataConfig, aug: AugmentationConfig) -> transforms.Compose:
    """Augmentations for training.

    Leaf photographs are rotation- and flip-invariant, so geometric augmentation
    is aggressive; colour jitter is kept mild because hue/saturation carry real
    disease signal (chlorosis, necrosis).
    """
    steps: List[object] = [
        transforms.RandomResizedCrop(
            data.image_size,
            scale=tuple(aug.random_resized_crop_scale),
            ratio=(0.85, 1.18),
        ),
        transforms.RandomHorizontalFlip(p=aug.horizontal_flip),
        transforms.RandomVerticalFlip(p=aug.vertical_flip),
        transforms.RandomRotation(degrees=aug.rotation_degrees),
    ]

    if aug.color_jitter > 0:
        steps.append(
            transforms.ColorJitter(
                brightness=aug.color_jitter,
                contrast=aug.color_jitter,
                saturation=aug.color_jitter,
                hue=min(aug.color_jitter / 4.0, 0.08),
            )
        )

    if aug.gaussian_blur > 0:
        steps.append(
            transforms.RandomApply(
                [transforms.GaussianBlur(kernel_size=5, sigma=(0.1, 1.5))],
                p=aug.gaussian_blur,
            )
        )

    steps += [
        transforms.ToTensor(),
        transforms.Normalize(mean=data.mean, std=data.std),
    ]

    if aug.random_erasing > 0:
        steps.append(transforms.RandomErasing(p=aug.random_erasing, scale=(0.02, 0.12)))

    return transforms.Compose(steps)


def build_eval_transform(data: DataConfig) -> transforms.Compose:
    """Deterministic pipeline for validation / test / inference."""
    resize = int(round(data.image_size * 1.14))  # 224 -> 256, standard ImageNet ratio
    return transforms.Compose(
        [
            transforms.Resize(resize),
            transforms.CenterCrop(data.image_size),
            transforms.ToTensor(),
            transforms.Normalize(mean=data.mean, std=data.std),
        ]
    )


def build_inference_transform(
    image_size: int = 224,
    mean: Sequence[float] = (0.485, 0.456, 0.406),
    std: Sequence[float] = (0.229, 0.224, 0.225),
) -> transforms.Compose:
    """Standalone eval transform for the backend (no Config object required)."""
    resize = int(round(image_size * 1.14))
    return transforms.Compose(
        [
            transforms.Resize(resize),
            transforms.CenterCrop(image_size),
            transforms.ToTensor(),
            transforms.Normalize(mean=list(mean), std=list(std)),
        ]
    )


def build_tta_transforms(
    image_size: int = 224,
    mean: Sequence[float] = (0.485, 0.456, 0.406),
    std: Sequence[float] = (0.229, 0.224, 0.225),
) -> List[transforms.Compose]:
    """Test-time augmentation: identity + horizontal flip + vertical flip.

    Averaging these three logits typically adds ~0.3-0.8 % accuracy at 3x cost;
    the backend exposes it behind a flag.
    """
    resize = int(round(image_size * 1.14))
    base = [transforms.Resize(resize), transforms.CenterCrop(image_size)]
    tail = [transforms.ToTensor(), transforms.Normalize(mean=list(mean), std=list(std))]
    return [
        transforms.Compose(base + tail),
        transforms.Compose(base + [transforms.RandomHorizontalFlip(p=1.0)] + tail),
        transforms.Compose(base + [transforms.RandomVerticalFlip(p=1.0)] + tail),
    ]


def denormalize(tensor, mean: Sequence[float], std: Sequence[float]):
    """Undo normalisation so a tensor can be shown / overlaid (Grad-CAM)."""
    import torch

    mean_t = torch.tensor(list(mean), device=tensor.device).view(-1, 1, 1)
    std_t = torch.tensor(list(std), device=tensor.device).view(-1, 1, 1)
    return (tensor * std_t + mean_t).clamp(0, 1)
