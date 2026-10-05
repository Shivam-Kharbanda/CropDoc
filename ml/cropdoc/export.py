"""Export a trained checkpoint to deployment formats.

    python -m cropdoc.export --checkpoint runs/efficientnet_b0/best.pt --format torchscript onnx

TorchScript keeps the backend free of the ``cropdoc.models`` import; ONNX allows
running the same model from Node/C++/mobile runtimes if the project is extended.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import torch

from .labels import save_labels
from .models import load_model_from_checkpoint
from .utils import load_checkpoint, resolve_device, setup_logging


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export a checkpoint for serving.")
    parser.add_argument("--checkpoint", type=str, required=True)
    parser.add_argument("--output-dir", type=str, default=None, help="Defaults to <checkpoint dir>/export.")
    parser.add_argument(
        "--format",
        nargs="+",
        default=["torchscript"],
        choices=["torchscript", "onnx"],
    )
    parser.add_argument("--opset", type=int, default=17, help="ONNX opset version.")
    parser.add_argument("--device", type=str, default="cpu")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    checkpoint_path = Path(args.checkpoint)
    output_dir = Path(args.output_dir or checkpoint_path.parent / "export")
    output_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logging(output_dir)

    device = resolve_device(args.device)
    checkpoint = load_checkpoint(checkpoint_path, map_location=device)
    model, class_names = load_model_from_checkpoint(checkpoint, map_location=device)
    model.eval()

    image_size = int(checkpoint.get("image_size", 224))
    example = torch.randn(1, 3, image_size, image_size, device=device)

    save_labels(output_dir / "labels.json", class_names)
    (output_dir / "preprocessing.json").write_text(
        json.dumps(
            {
                "image_size": image_size,
                "resize": int(round(image_size * 1.14)),
                "center_crop": image_size,
                "normalization": checkpoint.get("normalization", {}),
                "channel_order": "RGB",
                "layout": "NCHW",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    if "torchscript" in args.format:
        target = output_dir / "model.torchscript.pt"
        with torch.no_grad():
            traced = torch.jit.trace(model, example)
            traced = torch.jit.freeze(traced)
        traced.save(str(target))
        logger.info("TorchScript -> %s", target)

    if "onnx" in args.format:
        target = output_dir / "model.onnx"
        torch.onnx.export(
            model,
            example,
            str(target),
            input_names=["input"],
            output_names=["logits"],
            dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
            opset_version=args.opset,
        )
        logger.info("ONNX -> %s", target)

    logger.info("Export complete: %s", output_dir.resolve())
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
