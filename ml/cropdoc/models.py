"""Classification backbones.

The synopsis names **EfficientNet-B0** and **ResNet50**; both are provided here
behind one factory so the two can be compared with an identical training recipe.
MobileNetV3-Small is included as a lightweight baseline for the deployment
comparison table in the report.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Tuple

import torch
import torch.nn as nn
from torchvision import models

SUPPORTED_ARCHITECTURES: Tuple[str, ...] = (
    "efficientnet_b0",
    "efficientnet_b1",
    "resnet50",
    "resnet18",
    "mobilenet_v3_small",
)


def _weights_for(name: str, pretrained: bool):
    """Resolve torchvision's enum-based weights API (falls back for old versions)."""
    if not pretrained:
        return None
    enum_names = {
        "efficientnet_b0": "EfficientNet_B0_Weights",
        "efficientnet_b1": "EfficientNet_B1_Weights",
        "resnet50": "ResNet50_Weights",
        "resnet18": "ResNet18_Weights",
        "mobilenet_v3_small": "MobileNet_V3_Small_Weights",
    }
    enum = getattr(models, enum_names[name], None)
    if enum is None:  # torchvision < 0.13
        return True  # type: ignore[return-value]
    return enum.DEFAULT


class LeafClassifier(nn.Module):
    """Backbone + dropout + linear head, with helpers for staged fine-tuning."""

    def __init__(
        self,
        arch: str = "efficientnet_b0",
        num_classes: int = 38,
        pretrained: bool = True,
        dropout: float = 0.3,
    ) -> None:
        super().__init__()
        if arch not in SUPPORTED_ARCHITECTURES:
            raise ValueError(
                f"Unsupported architecture '{arch}'. Choose one of {SUPPORTED_ARCHITECTURES}."
            )
        self.arch = arch
        self.num_classes = num_classes
        self._backbone_frozen = False

        weights = _weights_for(arch, pretrained)
        backbone = getattr(models, arch)(weights=weights)

        if arch.startswith("efficientnet"):
            in_features = backbone.classifier[-1].in_features
            backbone.classifier = nn.Sequential(
                nn.Dropout(p=dropout, inplace=True),
                nn.Linear(in_features, num_classes),
            )
            self._head_module_names = ("classifier",)
            self._feature_layer_name = "features"
        elif arch.startswith("resnet"):
            in_features = backbone.fc.in_features
            backbone.fc = nn.Sequential(
                nn.Dropout(p=dropout),
                nn.Linear(in_features, num_classes),
            )
            self._head_module_names = ("fc",)
            self._feature_layer_name = "layer4"
        else:  # mobilenet_v3_small
            in_features = backbone.classifier[-1].in_features
            backbone.classifier[-1] = nn.Linear(in_features, num_classes)
            self._head_module_names = ("classifier",)
            self._feature_layer_name = "features"

        self.backbone = backbone

    # -- forward ------------------------------------------------------------------------
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)

    # -- staged fine-tuning --------------------------------------------------------------
    def _head_parameters(self) -> Iterable[nn.Parameter]:
        for name in self._head_module_names:
            yield from getattr(self.backbone, name).parameters()

    def _head_parameter_ids(self) -> set[int]:
        return {id(p) for p in self._head_parameters()}

    def freeze_backbone(self) -> None:
        """Train only the new head - used for the warm-up epochs."""
        self._backbone_frozen = True
        head_ids = self._head_parameter_ids()
        for parameter in self.backbone.parameters():
            parameter.requires_grad = id(parameter) in head_ids
        self.train(self.training)

    def unfreeze_backbone(self) -> None:
        self._backbone_frozen = False
        for parameter in self.backbone.parameters():
            parameter.requires_grad = True
        self.train(self.training)

    def train(self, mode: bool = True) -> LeafClassifier:
        super().train(mode)
        if mode and self._backbone_frozen:
            self.backbone.eval()
            for name in self._head_module_names:
                getattr(self.backbone, name).train()
        return self

    def param_groups(self, head_lr: float, backbone_lr: float) -> List[Dict[str, object]]:
        """Discriminative learning rates: small LR for pretrained features,
        larger LR for the randomly initialised head."""
        head_ids = self._head_parameter_ids()
        head_params, backbone_params = [], []
        for parameter in self.backbone.parameters():
            if not parameter.requires_grad:
                continue
            (head_params if id(parameter) in head_ids else backbone_params).append(parameter)

        groups: List[Dict[str, object]] = []
        if backbone_params:
            groups.append({"params": backbone_params, "lr": backbone_lr, "name": "backbone"})
        if head_params:
            groups.append({"params": head_params, "lr": head_lr, "name": "head"})
        return groups

    # -- explainability ------------------------------------------------------------------
    def gradcam_target_layer(self) -> nn.Module:
        """Last convolutional stage - the layer Grad-CAM hooks into."""
        module = getattr(self.backbone, self._feature_layer_name)
        if isinstance(module, nn.Sequential):
            return module[-1]
        return module


def build_model(
    arch: str = "efficientnet_b0",
    num_classes: int = 38,
    pretrained: bool = True,
    dropout: float = 0.3,
) -> LeafClassifier:
    """Factory used by training, evaluation and the inference service."""
    return LeafClassifier(arch=arch, num_classes=num_classes, pretrained=pretrained, dropout=dropout)


def load_model_from_checkpoint(
    checkpoint: Dict[str, object],
    map_location: str | torch.device = "cpu",
) -> Tuple[LeafClassifier, List[str]]:
    """Rebuild the exact model stored in a checkpoint dict."""
    class_names: List[str] = list(checkpoint["class_names"])  # type: ignore[arg-type]
    config: Dict = checkpoint.get("config", {})  # type: ignore[assignment]
    arch = checkpoint.get("arch") or config.get("model", {}).get("name", "efficientnet_b0")
    dropout = float(config.get("model", {}).get("dropout", 0.3))

    model = build_model(
        arch=str(arch),
        num_classes=len(class_names),
        pretrained=False,  # weights come from the checkpoint
        dropout=dropout,
    )
    model.load_state_dict(checkpoint["model_state"])  # type: ignore[arg-type]
    model.to(map_location)
    model.eval()
    return model, class_names
