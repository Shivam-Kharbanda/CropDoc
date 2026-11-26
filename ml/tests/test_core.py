"""Tests for labels, config, data splitting, models and Grad-CAM."""

from __future__ import annotations

import numpy as np
import pytest
import torch

from cropdoc.config import Config
from cropdoc.data import (
    class_weights_for_loss,
    make_balanced_sampler,
    stratified_split,
)
from cropdoc.engine import EarlyStopping, compute_metrics
from cropdoc.gradcam import GradCAM, attention_bbox, overlay_heatmap
from cropdoc.labels import (
    PLANTVILLAGE_CLASSES,
    is_healthy,
    load_labels,
    pathogen_type,
    pretty_crop,
    pretty_disease,
    pretty_label,
    save_labels,
    split_class,
)
from cropdoc.models import SUPPORTED_ARCHITECTURES, build_model
from cropdoc.transforms import build_inference_transform
from scripts.prepare_dataset import split_by_leaf


class TestLabels:
    def test_plantvillage_has_38_classes(self):
        assert len(PLANTVILLAGE_CLASSES) == 38
        assert len(set(PLANTVILLAGE_CLASSES)) == 38

    @pytest.mark.parametrize(
        "class_name,crop,disease",
        [
            ("Tomato___Late_blight", "Tomato", "Late Blight"),
            ("Apple___Apple_scab", "Apple", "Apple Scab"),
            ("Corn_(maize)___Common_rust_", "Corn (maize)", "Common Rust"),
            ("Pepper,_bell___healthy", "Pepper, Bell", "Healthy"),
        ],
    )
    def test_pretty_names(self, class_name, crop, disease):
        assert pretty_crop(class_name) == crop
        assert pretty_disease(class_name) == disease
        assert pretty_label(class_name) == f"{crop} - {disease}"

    def test_healthy_detection(self):
        healthy = [c for c in PLANTVILLAGE_CLASSES if is_healthy(c)]
        # 12 of the 14 crops ship a healthy class; PlantVillage has none for
        # Orange (only Huanglongbing) or Squash (only powdery mildew).
        assert len(healthy) == 12
        assert "Orange___healthy" not in PLANTVILLAGE_CLASSES
        assert "Squash___healthy" not in PLANTVILLAGE_CLASSES
        assert not is_healthy("Tomato___Late_blight")

    @pytest.mark.parametrize(
        "class_name,expected",
        [
            ("Tomato___Late_blight", "fungal"),
            ("Tomato___Bacterial_spot", "bacterial"),
            ("Tomato___Tomato_mosaic_virus", "viral"),
            ("Tomato___Spider_mites Two-spotted_spider_mite", "pest"),
            ("Tomato___healthy", "none"),
            ("Orange___Haunglongbing_(Citrus_greening)", "bacterial"),
        ],
    )
    def test_pathogen_typing(self, class_name, expected):
        assert pathogen_type(class_name) == expected

    def test_every_class_resolves_to_a_known_pathogen_family(self):
        unknown = [c for c in PLANTVILLAGE_CLASSES if pathogen_type(c) == "unknown"]
        assert unknown == []

    def test_split_class_handles_unseparated_names(self):
        assert split_class("weird_label") == ("Unknown", "weird_label")

    def test_labels_roundtrip(self, tmp_path):
        path = tmp_path / "labels.json"
        save_labels(path, PLANTVILLAGE_CLASSES)
        assert load_labels(path) == PLANTVILLAGE_CLASSES


class TestConfig:
    def test_defaults_and_roundtrip(self, tmp_path):
        config = Config()
        path = tmp_path / "config.yaml"
        config.save(path)
        assert Config.load(path).to_dict() == config.to_dict()

    def test_overrides_apply(self):
        config = Config().apply_overrides({"optim.epochs": 7, "model.name": "resnet50"})
        assert config.optim.epochs == 7
        assert config.model.name == "resnet50"

    def test_none_overrides_are_ignored(self):
        config = Config().apply_overrides({"optim.epochs": None})
        assert config.optim.epochs == Config().optim.epochs

    def test_unknown_override_raises(self):
        with pytest.raises(KeyError):
            Config().apply_overrides({"optim.does_not_exist": 1})


class TestSplitting:
    def _samples(self, per_class):
        return [(f"{label}_{i}.jpg", label) for label, count in enumerate(per_class) for i in range(count)]

    def test_split_is_stratified_and_lossless(self):
        samples = self._samples([100, 60, 40])
        splits = stratified_split(samples, val_split=0.2, test_split=0.2, seed=42)

        total = sum(len(v) for v in splits.values())
        assert total == len(samples)
        # No image may appear in two splits.
        paths = [p for split in splits.values() for p, _ in split]
        assert len(paths) == len(set(paths))

        for label, count in enumerate([100, 60, 40]):
            in_test = sum(1 for _, lbl in splits["test"] if lbl == label)
            assert abs(in_test / count - 0.2) < 0.06

    def test_tiny_classes_keep_a_training_sample(self):
        splits = stratified_split(self._samples([1, 2, 3]), 0.3, 0.3, seed=0)
        for label in range(3):
            assert sum(1 for _, lbl in splits["train"] if lbl == label) >= 1

    def test_split_is_deterministic(self):
        samples = self._samples([30, 30])
        assert stratified_split(samples, 0.2, 0.2, seed=1) == stratified_split(samples, 0.2, 0.2, seed=1)

    def test_grouped_split_keeps_multiple_photos_of_each_leaf_together(self):
        samples = []
        leaf_map = {}
        photo_pairs = []
        for i in range(10):
            front = f"capture___leaf {i} front.JPG"
            back = f"capture___leaf {i} back copy.JPG"
            photo_pairs.append((front, back))
            samples.extend([(front, 0), (back, 0)])
            for side in ("front", "back"):
                leaf_map[f"leaf {i} {side}"] = [f"Other:::{i}", f"Apple:::{i}"]

        splits = split_by_leaf(samples, ["Apple"], leaf_map, 0.2, 0.2, seed=42)
        assert {name: len(images) for name, images in splits.items()} == {"train": 12, "val": 4, "test": 4}
        split_for = {path: name for name, images in splits.items() for path, _ in images}
        assert set(split_for) == {path for path, _ in samples}
        assert all(split_for[front] == split_for[back] for front, back in photo_pairs)

    @pytest.mark.parametrize("val,test", [(0.6, 0.5), (-0.1, 0.2), (0.2, 1.0)])
    def test_invalid_ratios_raise(self, val, test):
        with pytest.raises(ValueError):
            stratified_split(self._samples([10]), val, test)

    def test_balanced_sampler_and_loss_weights_favour_rare_classes(self):
        targets = [0] * 90 + [1] * 10
        sampler = make_balanced_sampler(targets, 2)
        weights = np.asarray(sampler.weights, dtype=float)
        assert weights[95] > weights[5]  # the rare class is sampled more often

        loss_weights = class_weights_for_loss(targets, 2)
        assert loss_weights[1] > loss_weights[0]


class TestModels:
    @pytest.mark.parametrize("arch", ["efficientnet_b0", "resnet50", "mobilenet_v3_small"])
    def test_forward_shape(self, arch):
        model = build_model(arch=arch, num_classes=5, pretrained=False)
        output = model(torch.randn(2, 3, 224, 224))
        assert output.shape == (2, 5)

    def test_unknown_architecture_raises(self):
        with pytest.raises(ValueError):
            build_model(arch="not_a_model", num_classes=3, pretrained=False)

    def test_supported_architectures_all_build(self):
        for arch in SUPPORTED_ARCHITECTURES:
            build_model(arch=arch, num_classes=2, pretrained=False)

    def test_freeze_then_unfreeze(self):
        model = build_model("efficientnet_b0", num_classes=4, pretrained=False)
        model.freeze_backbone()
        trainable = [p for p in model.parameters() if p.requires_grad]
        assert 0 < len(trainable) < len(list(model.parameters()))
        model.eval()
        model.train()
        assert not model.backbone.features.training
        assert model.backbone.classifier.training

        model.unfreeze_backbone()
        assert all(p.requires_grad for p in model.parameters())
        assert model.backbone.features.training

    def test_param_groups_use_discriminative_learning_rates(self):
        model = build_model("resnet50", num_classes=4, pretrained=False)
        groups = model.param_groups(head_lr=1e-3, backbone_lr=1e-5)
        by_name = {group["name"]: group for group in groups}
        assert by_name["head"]["lr"] > by_name["backbone"]["lr"]

    def test_checkpoint_roundtrip_preserves_predictions(self, tmp_path):
        from cropdoc.models import load_model_from_checkpoint
        from cropdoc.utils import load_checkpoint, save_checkpoint

        model = build_model("efficientnet_b0", num_classes=3, pretrained=False).eval()
        config = Config()
        config.model.name = "efficientnet_b0"
        path = tmp_path / "ckpt.pt"
        save_checkpoint(path, model, ["a", "b", "c"], config.to_dict(), 0, {})

        restored, classes = load_model_from_checkpoint(load_checkpoint(path))
        assert classes == ["a", "b", "c"]

        sample = torch.randn(1, 3, 224, 224)
        with torch.no_grad():
            assert torch.allclose(model(sample), restored(sample), atol=1e-5)


class TestGradCAM:
    def test_cam_shape_and_range(self):
        model = build_model("efficientnet_b0", num_classes=4, pretrained=False)
        tensor = torch.randn(1, 3, 224, 224)
        with GradCAM(model, model.gradcam_target_layer()) as cam_extractor:
            cam = cam_extractor(tensor)
        assert cam.shape == (224, 224)
        assert 0.0 <= cam.min() and cam.max() <= 1.0

    def test_rejects_batches(self):
        model = build_model("resnet18", num_classes=3, pretrained=False)
        with GradCAM(model, model.gradcam_target_layer()) as cam_extractor:
            with pytest.raises(ValueError):
                cam_extractor(torch.randn(4, 3, 224, 224))

    def test_hooks_are_removed_on_exit(self):
        model = build_model("resnet18", num_classes=3, pretrained=False)
        extractor = GradCAM(model, model.gradcam_target_layer())
        extractor.remove()
        assert extractor._handles == []

    def test_model_returns_to_training_mode(self):
        model = build_model("resnet18", num_classes=3, pretrained=False)
        model.train()
        with GradCAM(model, model.gradcam_target_layer()) as cam_extractor:
            cam_extractor(torch.randn(1, 3, 224, 224))
        assert model.training

    def test_overlay_and_bbox(self):
        image = np.zeros((64, 64, 3), np.uint8)
        cam = np.zeros((64, 64), np.float32)
        cam[20:40, 20:40] = 1.0
        assert overlay_heatmap(image, cam).shape == image.shape
        x, y, w, h = attention_bbox(cam, threshold=0.5)
        assert w > 0 and h > 0

    def test_bbox_returns_none_when_flat(self):
        assert attention_bbox(np.zeros((32, 32), np.float32)) is None


class TestEngine:
    def test_metrics_on_perfect_predictions(self):
        y = np.array([0, 1, 2, 0, 1, 2])
        probabilities = np.eye(3)[y]
        metrics = compute_metrics(y, y, probabilities, ["a", "b", "c"])
        assert metrics.accuracy == 1.0
        assert metrics.f1_macro == 1.0

    def test_metrics_on_all_wrong_predictions(self):
        y_true = np.array([0, 0, 0])
        y_pred = np.array([1, 1, 1])
        probabilities = np.eye(2)[y_pred]
        metrics = compute_metrics(y_true, y_pred, probabilities, ["a", "b"])
        assert metrics.accuracy == 0.0

    def test_early_stopping_triggers_after_patience(self):
        stopper = EarlyStopping(patience=2, mode="max")
        assert stopper.step(0.5) is True
        assert stopper.step(0.4) is False
        assert stopper.should_stop is False
        stopper.step(0.3)
        assert stopper.should_stop is True

    def test_early_stopping_resets_on_improvement(self):
        stopper = EarlyStopping(patience=2, mode="max")
        stopper.step(0.5)
        stopper.step(0.4)
        assert stopper.step(0.9) is True
        assert stopper.counter == 0


class TestTransforms:
    def test_inference_transform_output_shape(self):
        from PIL import Image

        transform = build_inference_transform(224)
        tensor = transform(Image.new("RGB", (500, 380), (20, 120, 40)))
        assert tensor.shape == (3, 224, 224)
