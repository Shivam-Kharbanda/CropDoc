"""Class-label helpers.

The training pipeline never hard-codes the class list - it is derived from the
dataset directory and persisted next to the checkpoint (``labels.json``).  The
constants here only provide *canonical* metadata for the PlantVillage taxonomy
so that pretty names, crop names and pathogen types are available even before a
model has been trained.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Sequence

# --------------------------------------------------------------------------------------
# Canonical PlantVillage taxonomy (38 classes, "<Crop>___<Condition>")
# --------------------------------------------------------------------------------------
PLANTVILLAGE_CLASSES: List[str] = [
    "Apple___Apple_scab",
    "Apple___Black_rot",
    "Apple___Cedar_apple_rust",
    "Apple___healthy",
    "Blueberry___healthy",
    "Cherry_(including_sour)___Powdery_mildew",
    "Cherry_(including_sour)___healthy",
    "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
    "Corn_(maize)___Common_rust_",
    "Corn_(maize)___Northern_Leaf_Blight",
    "Corn_(maize)___healthy",
    "Grape___Black_rot",
    "Grape___Esca_(Black_Measles)",
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)",
    "Grape___healthy",
    "Orange___Haunglongbing_(Citrus_greening)",
    "Peach___Bacterial_spot",
    "Peach___healthy",
    "Pepper,_bell___Bacterial_spot",
    "Pepper,_bell___healthy",
    "Potato___Early_blight",
    "Potato___Late_blight",
    "Potato___healthy",
    "Raspberry___healthy",
    "Soybean___healthy",
    "Squash___Powdery_mildew",
    "Strawberry___Leaf_scorch",
    "Strawberry___healthy",
    "Tomato___Bacterial_spot",
    "Tomato___Early_blight",
    "Tomato___Late_blight",
    "Tomato___Leaf_Mold",
    "Tomato___Septoria_leaf_spot",
    "Tomato___Spider_mites Two-spotted_spider_mite",
    "Tomato___Target_Spot",
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "Tomato___Tomato_mosaic_virus",
    "Tomato___healthy",
]

#: Separator used by PlantVillage between crop and condition.
CROP_SEPARATOR = "___"

#: Pathogen family per condition keyword - drives the weather-risk model.
PATHOGEN_KEYWORDS = {
    "fungal": [
        "scab", "rot", "rust", "mildew", "blight", "leaf_spot", "leaf spot",
        "esca", "measles", "scorch", "mold", "target_spot", "target spot",
        "anthracnose", "smut",
    ],
    "bacterial": ["bacterial", "greening", "haunglongbing", "huanglongbing", "wilt"],
    "viral": ["virus", "mosaic", "curl"],
    "pest": ["mite", "mites", "aphid", "borer", "worm"],
}


def is_healthy(class_name: str) -> bool:
    """True when the label denotes a healthy leaf."""
    return "healthy" in class_name.lower()


def split_class(class_name: str) -> tuple[str, str]:
    """Split ``Tomato___Late_blight`` into ``("Tomato", "Late_blight")``.

    Falls back gracefully for labels that do not use the PlantVillage separator.
    """
    if CROP_SEPARATOR in class_name:
        crop, condition = class_name.split(CROP_SEPARATOR, 1)
    elif "__" in class_name:
        crop, condition = class_name.split("__", 1)
    else:
        crop, condition = "Unknown", class_name
    return crop, condition


def _titleise(raw: str) -> str:
    """Turn ``Cercospora_leaf_spot Gray_leaf_spot`` into readable text."""
    text = raw.replace("_", " ").replace("  ", " ").strip()
    text = re.sub(r"\s+", " ", text)
    # Preserve bracketed scientific names as-is, title-case the rest.
    parts = []
    for token in text.split(" "):
        if token.startswith("(") or token.isupper():
            parts.append(token)
        else:
            parts.append(token[:1].upper() + token[1:])
    return " ".join(parts)


def pretty_crop(class_name: str) -> str:
    """Human readable crop name, e.g. ``Pepper, Bell``."""
    crop, _ = split_class(class_name)
    return _titleise(crop.replace(",_", ", "))


def pretty_disease(class_name: str) -> str:
    """Human readable condition name, e.g. ``Late Blight`` / ``Healthy``."""
    _, condition = split_class(class_name)
    return _titleise(condition)


def pretty_label(class_name: str) -> str:
    """``Tomato___Late_blight`` -> ``Tomato - Late Blight``."""
    return f"{pretty_crop(class_name)} - {pretty_disease(class_name)}"


def pathogen_type(class_name: str) -> str:
    """Classify a label into fungal / bacterial / viral / pest / none."""
    if is_healthy(class_name):
        return "none"
    lowered = class_name.lower()
    for family, keywords in PATHOGEN_KEYWORDS.items():
        if any(keyword in lowered for keyword in keywords):
            return family
    return "unknown"


def crops(class_names: Sequence[str]) -> List[str]:
    """Sorted unique crop names present in a label set."""
    return sorted({pretty_crop(name) for name in class_names})


def build_index(class_names: Sequence[str]) -> Dict[str, int]:
    """Map class name -> index (order preserving)."""
    return {name: index for index, name in enumerate(class_names)}


def save_labels(path: str | Path, class_names: Sequence[str]) -> None:
    """Persist the label list plus derived metadata as JSON."""
    payload = {
        "classes": list(class_names),
        "num_classes": len(class_names),
        "metadata": {
            name: {
                "crop": pretty_crop(name),
                "disease": pretty_disease(name),
                "pretty": pretty_label(name),
                "healthy": is_healthy(name),
                "pathogen_type": pathogen_type(name),
            }
            for name in class_names
        },
    }
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_labels(path: str | Path) -> List[str]:
    """Read back a ``labels.json`` written by :func:`save_labels`."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(payload["classes"])
