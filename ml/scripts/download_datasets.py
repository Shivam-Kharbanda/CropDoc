"""Fetch the two datasets named in the synopsis.

PlantVillage and PlantDoc are distributed through Kaggle / GitHub and both
require accepting their terms, so this script *drives* the official tools rather
than scraping anything:

* **PlantVillage** - Kaggle dataset ``abdallahalidev/plantvillage-dataset``
  (54 305 lab images, 38 classes).  Needs the Kaggle CLI and an API token at
  ``~/.kaggle/kaggle.json``.
* **PlantDoc** - GitHub repo ``pratikkayal/PlantDoc-Dataset`` (2 598 real field
  photographs, 27 classes).  Cloned with git.

    python scripts/download_datasets.py --dataset plantvillage --output data
    python scripts/download_datasets.py --dataset plantdoc     --output data
    python scripts/download_datasets.py --dataset all          --output data

After downloading, run ``scripts/prepare_dataset.py`` to create the
train/val/test folder layout the trainer expects.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

KAGGLE_PLANTVILLAGE = "abdallahalidev/plantvillage-dataset"
PLANTDOC_REPO = "https://github.com/pratikkayal/PlantDoc-Dataset.git"


def _run(command: list[str]) -> int:
    print("$", " ".join(command))
    return subprocess.call(command)


def _require(executable: str, hint: str) -> None:
    if shutil.which(executable) is None:
        raise SystemExit(f"'{executable}' not found on PATH. {hint}")


def download_plantvillage(output: Path) -> None:
    _require(
        "kaggle",
        "Install it with `pip install kaggle` and place your API token at ~/.kaggle/kaggle.json "
        "(Kaggle -> Account -> Create New API Token).",
    )
    target = output / "plantvillage_raw"
    target.mkdir(parents=True, exist_ok=True)

    code = _run(["kaggle", "datasets", "download", "-d", KAGGLE_PLANTVILLAGE, "-p", str(target), "--unzip"])
    if code != 0:
        raise SystemExit(
            "Kaggle download failed. Check that your token is valid and that you have accepted "
            f"the dataset terms at https://www.kaggle.com/datasets/{KAGGLE_PLANTVILLAGE}"
        )

    print(f"\nPlantVillage downloaded to {target.resolve()}")
    print("The archive contains color/ grayscale/ segmented/ variants - use 'color'.")
    print(f"Next:  python scripts/prepare_dataset.py --source {target}/plantvillage dataset/color "
          f"--output {output}/PlantVillage")


def download_plantdoc(output: Path) -> None:
    _require("git", "Install git first.")
    target = output / "plantdoc_raw"
    if target.exists():
        print(f"{target} already exists - skipping clone.")
    else:
        code = _run(["git", "clone", "--depth", "1", PLANTDOC_REPO, str(target)])
        if code != 0:
            raise SystemExit("PlantDoc clone failed.")

    print(f"\nPlantDoc downloaded to {target.resolve()}")
    print("PlantDoc class folders use a different naming scheme than PlantVillage;")
    print("prepare_dataset.py --map-plantdoc renames them into the PlantVillage taxonomy.")
    print(f"Next:  python scripts/prepare_dataset.py --source {target}/train "
          f"--output {output}/PlantDoc --map-plantdoc")


def main() -> int:
    parser = argparse.ArgumentParser(description="Download PlantVillage / PlantDoc.")
    parser.add_argument("--dataset", choices=["plantvillage", "plantdoc", "all"], default="all")
    parser.add_argument("--output", type=str, default="data")
    args = parser.parse_args()

    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    if args.dataset in {"plantvillage", "all"}:
        download_plantvillage(output)
    if args.dataset in {"plantdoc", "all"}:
        download_plantdoc(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
