"""cropdoc - deep-learning core of the Smart Crop Disease Detection project.

Sub-modules
-----------
config      Typed configuration objects (YAML backed).
data        PlantVillage / PlantDoc dataset loading and splitting.
transforms  Train / eval image augmentation pipelines.
models      EfficientNet-B0 and ResNet50 classifiers.
engine      Reusable train / validate loops with AMP and early stopping.
train       CLI entry point for training.
evaluate    CLI entry point for test-set evaluation and reports.
hopt        Optuna hyper-parameter search.
gradcam     Grad-CAM explainability overlays.
severity    OpenCV lesion-area severity estimation.
predict     Single-image inference facade used by the FastAPI backend.
export      TorchScript / ONNX export.
detector    Optional YOLOv11 leaf detector wrapper.
"""

__version__ = "1.0.0"

__all__ = [
    "config",
    "data",
    "transforms",
    "models",
    "engine",
    "gradcam",
    "severity",
    "predict",
    "labels",
]
