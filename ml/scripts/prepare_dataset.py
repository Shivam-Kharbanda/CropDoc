"""Turn a raw ImageFolder download into the ``train/ val/ test/`` layout the
trainer expects, with a *stratified* split so every class keeps its proportion.

    # PlantVillage (already uses the canonical class names)
    python scripts/prepare_dataset.py \
        --source data/plantvillage_raw/plantvillage dataset/color \
        --output data/PlantVillage

    # PlantDoc (folder names must be mapped onto the PlantVillage taxonomy)
    python scripts/prepare_dataset.py \
        --source data/plantdoc_raw/train --output data/PlantDoc --map-plantdoc

Use ``--link`` to hard-link instead of copying (instant, zero extra disk).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cropdoc.data import IMAGE_EXTENSIONS, stratified_split  # noqa: E402

#: PlantDoc uses free-text folder names ("Tomato leaf late blight"); map them
#: onto the canonical PlantVillage labels so both datasets share a class space.
PLANTDOC_TO_PLANTVILLAGE: Dict[str, str] = {
    "Apple Scab Leaf": "Apple___Apple_scab",
    "Apple leaf": "Apple___healthy",
    "Apple rust leaf": "Apple___Cedar_apple_rust",
    "Bell_pepper leaf": "Pepper,_bell___healthy",
    "Bell_pepper leaf spot": "Pepper,_bell___Bacterial_spot",
    "Blueberry leaf": "Blueberry___healthy",
    "Cherry leaf": "Cherry_(including_sour)___healthy",
    "Corn Gray leaf spot": "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
    "Corn leaf blight": "Corn_(maize)___Northern_Leaf_Blight",
    "Corn rust leaf": "Corn_(maize)___Common_rust_",
    "Peach leaf": "Peach___healthy",
    "Potato leaf": "Potato___healthy",
    "Potato leaf early blight": "Potato___Early_blight",
    "Potato leaf late blight": "Potato___Late_blight",
    "Raspberry leaf": "Raspberry___healthy",
    "Soyabean leaf": "Soybean___healthy",
    "Soybean leaf": "Soybean___healthy",
    "Squash Powdery mildew leaf": "Squash___Powdery_mildew",
    "Strawberry leaf": "Strawberry___healthy",
    "Tomato Early blight leaf": "Tomato___Early_blight",
    "Tomato Septoria leaf spot": "Tomato___Septoria_leaf_spot",
    "Tomato leaf": "Tomato___healthy",
    "Tomato leaf bacterial spot": "Tomato___Bacterial_spot",
    "Tomato leaf late blight": "Tomato___Late_blight",
    "Tomato leaf mosaic virus": "Tomato___Tomato_mosaic_virus",
    "Tomato leaf yellow virus": "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "Tomato mold leaf": "Tomato___Leaf_Mold",
    "Tomato two spotted spider mites leaf": "Tomato___Spider_mites Two-spotted_spider_mite",
    "grape leaf": "Grape___healthy",
    "grape leaf black rot": "Grape___Black_rot",
}


def collect(source: Path, map_plantdoc: bool) -> Tuple[List[Tuple[str, int]], List[str], List[str]]:
    """Gather (path, label_index) pairs, returning the class vocabulary too."""
    class_dirs = sorted(child for child in source.iterdir() if child.is_dir())
    if not class_dirs:
        raise SystemExit(f"No class sub-directories found under {source}")

    unmapped: List[str] = []
    resolved: Dict[Path, str] = {}
    for class_dir in class_dirs:
        name = class_dir.name
        if map_plantdoc:
            mapped = PLANTDOC_TO_PLANTVILLAGE.get(name)
            if mapped is None:
                unmapped.append(name)
                continue
            name = mapped
        resolved[class_dir] = name

    class_names = sorted(set(resolved.values()))
    index_of = {name: index for index, name in enumerate(class_names)}

    samples: List[Tuple[str, int]] = []
    for class_dir, name in resolved.items():
        for file_path in sorted(class_dir.rglob("*")):
            if file_path.is_file() and file_path.suffix in IMAGE_EXTENSIONS:
                samples.append((str(file_path), index_of[name]))

    return samples, class_names, unmapped


def place(source_file: Path, target_file: Path, link: bool) -> None:
    target_file.parent.mkdir(parents=True, exist_ok=True)
    if target_file.exists():
        return
    if link:
        try:
            os.link(source_file, target_file)
            return
        except OSError:
            pass  # cross-device or unsupported FS - fall back to copying
    shutil.copy2(source_file, target_file)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a stratified train/val/test ImageFolder split.")
    parser.add_argument("--source", type=str, required=True, help="Directory containing one folder per class.")
    parser.add_argument("--output", type=str, required=True)
    parser.add_argument("--val-split", type=float, default=0.15)
    parser.add_argument("--test-split", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--link", action="store_true", help="Hard-link instead of copying.")
    parser.add_argument("--map-plantdoc", action="store_true", help="Rename PlantDoc folders to PlantVillage labels.")
    args = parser.parse_args()

    source = Path(args.source).expanduser()
    output = Path(args.output).expanduser()
    if not source.is_dir():
        raise SystemExit(f"Source directory not found: {source}")

    samples, class_names, unmapped = collect(source, args.map_plantdoc)
    if not samples:
        raise SystemExit("No images found.")
    if unmapped:
        print(f"WARNING: {len(unmapped)} folder(s) had no PlantVillage mapping and were skipped:")
        for name in unmapped:
            print("   -", name)

    print(f"Found {len(samples)} images across {len(class_names)} classes.")
    splits = stratified_split(samples, args.val_split, args.test_split, seed=args.seed)

    counts: Dict[str, Counter] = {}
    for split_name, split_samples in splits.items():
        counter: Counter = Counter()
        for file_path, label in split_samples:
            class_name = class_names[label]
            source_file = Path(file_path)
            target_file = output / split_name / class_name / source_file.name
            place(source_file, target_file, args.link)
            counter[class_name] += 1
        counts[split_name] = counter
        print(f"  {split_name:<5}: {sum(counter.values()):6d} images")

    manifest = {
        "source": str(source),
        "classes": class_names,
        "num_classes": len(class_names),
        "counts": {split: dict(counter) for split, counter in counts.items()},
        "val_split": args.val_split,
        "test_split": args.test_split,
        "seed": args.seed,
    }
    (output / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nDataset ready at {output.resolve()}")
    print(f"Manifest: {(output / 'dataset_manifest.json').resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
