"""Grad-CAM explainability.

Produces the heat-map that shows *where* the network looked when it made its
diagnosis - the single most useful trust-building feature for a farmer-facing
tool, and an easy figure for the project report.

Implementation is self-contained (forward + backward hooks on the last conv
stage), so no extra dependency is needed.

Reference: Selvaraju et al., "Grad-CAM: Visual Explanations from Deep Networks
via Gradient-based Localization", ICCV 2017.
"""

from __future__ import annotations

from typing import Optional, Sequence

import cv2
import numpy as np
import torch
import torch.nn as nn


class GradCAM:
    """Compute class-discriminative activation maps for a CNN classifier."""

    def __init__(self, model: nn.Module, target_layer: nn.Module) -> None:
        self.model = model
        self.target_layer = target_layer
        self.activations: Optional[torch.Tensor] = None
        self.gradients: Optional[torch.Tensor] = None
        self._handles = [
            target_layer.register_forward_hook(self._save_activation),
            # full_backward_hook is the non-deprecated API for grad capture
            target_layer.register_full_backward_hook(self._save_gradient),
        ]

    # -- hooks ---------------------------------------------------------------------------
    def _save_activation(self, _module, _inputs, output) -> None:
        self.activations = output.detach()

    def _save_gradient(self, _module, _grad_input, grad_output) -> None:
        self.gradients = grad_output[0].detach()

    def remove(self) -> None:
        """Detach hooks - always call this (or use the context manager)."""
        for handle in self._handles:
            handle.remove()
        self._handles = []

    def __enter__(self) -> "GradCAM":
        return self

    def __exit__(self, *exc) -> None:
        self.remove()

    # -- main ----------------------------------------------------------------------------
    def __call__(self, input_tensor: torch.Tensor, class_index: Optional[int] = None) -> np.ndarray:
        """Return an HxW heat-map in [0, 1] for a single image tensor (1,C,H,W)."""
        if input_tensor.dim() == 3:
            input_tensor = input_tensor.unsqueeze(0)
        if input_tensor.size(0) != 1:
            raise ValueError("GradCAM expects a single image (batch size 1).")

        was_training = self.model.training
        self.model.eval()

        # Gradients are required even though we are in "inference" - so no no_grad here.
        input_tensor = input_tensor.clone().requires_grad_(True)
        logits = self.model(input_tensor)
        if class_index is None:
            class_index = int(logits.argmax(dim=1).item())

        self.model.zero_grad(set_to_none=True)
        logits[0, class_index].backward(retain_graph=False)

        if self.activations is None or self.gradients is None:
            raise RuntimeError("Grad-CAM hooks captured nothing - is the target layer correct?")

        # Channel importance = global-average-pooled gradients.
        weights = self.gradients.mean(dim=(2, 3), keepdim=True)
        cam = (weights * self.activations).sum(dim=1, keepdim=True)
        cam = torch.relu(cam)

        cam = torch.nn.functional.interpolate(
            cam, size=input_tensor.shape[-2:], mode="bilinear", align_corners=False
        )
        cam = cam[0, 0].cpu().numpy()

        cam -= cam.min()
        maximum = cam.max()
        if maximum > 1e-8:
            cam /= maximum
        else:  # completely flat map - avoid dividing by ~0
            cam = np.zeros_like(cam)

        if was_training:
            self.model.train()
        return cam


def overlay_heatmap(
    image_bgr: np.ndarray,
    cam: np.ndarray,
    alpha: float = 0.45,
    colormap: int = cv2.COLORMAP_JET,
) -> np.ndarray:
    """Blend a [0,1] heat-map onto a BGR image."""
    height, width = image_bgr.shape[:2]
    resized = cv2.resize(cam, (width, height), interpolation=cv2.INTER_LINEAR)
    heatmap = cv2.applyColorMap(np.uint8(255 * np.clip(resized, 0, 1)), colormap)
    return cv2.addWeighted(heatmap, alpha, image_bgr, 1 - alpha, 0)


def gradcam_on_image(
    model: nn.Module,
    target_layer: nn.Module,
    input_tensor: torch.Tensor,
    original_bgr: np.ndarray,
    class_index: Optional[int] = None,
    alpha: float = 0.45,
) -> np.ndarray:
    """One-shot helper: tensor in, overlaid BGR image out."""
    with GradCAM(model, target_layer) as cam_extractor:
        cam = cam_extractor(input_tensor, class_index)
    return overlay_heatmap(original_bgr, cam, alpha=alpha)


def attention_bbox(cam: np.ndarray, threshold: float = 0.5) -> Optional[Sequence[int]]:
    """Bounding box (x, y, w, h) around the strongest activation region.

    Useful when the optional YOLO detector is not enabled but the UI still wants
    to point at the affected area.
    """
    mask = (cam >= threshold).astype(np.uint8) * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    largest = max(contours, key=cv2.contourArea)
    return cv2.boundingRect(largest)
