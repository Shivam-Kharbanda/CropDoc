"""Training entry point.

Examples
--------
    # Train EfficientNet-B0 on PlantVillage
    python -m cropdoc.train --config configs/efficientnet_b0.yaml

    # Same recipe with the ResNet50 backbone, overriding a few knobs
    python -m cropdoc.train --config configs/resnet50.yaml --epochs 30 --batch-size 64

    # Quick smoke run on the generated demo dataset
    python -m cropdoc.train --config configs/demo.yaml
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

import numpy as np
import torch

from .config import Config
from .data import build_dataloaders, class_weights_for_loss
from .engine import (
    EarlyStopping,
    build_criterion,
    build_optimizer,
    build_scheduler,
    evaluate,
    train_one_epoch,
)
from .labels import save_labels
from .models import build_model
from .reporting import save_classification_report, save_confusion_matrix, save_training_curves
from .utils import (
    Timer,
    count_parameters,
    human_time,
    load_checkpoint,
    resolve_device,
    save_checkpoint,
    save_json,
    seed_everything,
    setup_logging,
)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train a crop-disease classifier (EfficientNet-B0 / ResNet50)."
    )
    parser.add_argument("--config", type=str, default=None, help="Path to a YAML config file.")
    parser.add_argument("--data-root", type=str, default=None, help="Override data.root.")
    parser.add_argument("--extra-root", type=str, action="append", default=None,
                        help="Additional dataset root merged in (repeatable, e.g. PlantDoc).")
    parser.add_argument("--arch", type=str, default=None, help="Override model.name.")
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--lr", type=float, default=None)
    parser.add_argument("--image-size", type=int, default=None)
    parser.add_argument("--num-workers", type=int, default=None)
    parser.add_argument("--output-dir", type=str, default=None)
    parser.add_argument("--device", type=str, default=None, help="auto | cuda | mps | cpu")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--no-pretrained", action="store_true", help="Train from scratch.")
    parser.add_argument("--no-amp", action="store_true", help="Disable mixed precision.")
    parser.add_argument("--resume", type=str, default=None, help="Checkpoint to resume from.")
    parser.add_argument("--skip-test", action="store_true", help="Skip the final test-set pass.")
    return parser.parse_args(argv)


def build_config(args: argparse.Namespace) -> Config:
    config = Config.load(args.config) if args.config else Config()
    config.apply_overrides(
        {
            "data.root": args.data_root,
            "data.batch_size": args.batch_size,
            "data.image_size": args.image_size,
            "data.num_workers": args.num_workers,
            "model.name": args.arch,
            "optim.epochs": args.epochs,
            "optim.lr": args.lr,
            "runtime.output_dir": args.output_dir,
            "runtime.device": args.device,
            "runtime.seed": args.seed,
        }
    )
    if args.extra_root:
        config.data.extra_roots = list(args.extra_root)
    if args.no_pretrained:
        config.model.pretrained = False
    if args.no_amp:
        config.optim.amp = False
    return config


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    config = build_config(args)

    output_dir = Path(config.runtime.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logging(output_dir)
    seed_everything(config.runtime.seed)

    device = resolve_device(config.runtime.device)
    logger.info("Device: %s", device)
    config.save(output_dir / "config.yaml")

    # ---------------------------------------------------------------- data
    logger.info("Loading dataset from %s", config.data.root)
    bundle = build_dataloaders(config.data, config.augmentation, seed=config.runtime.seed)
    logger.info("Classes (%d): %s", bundle.num_classes, ", ".join(bundle.class_names[:6]) + (" ..." if bundle.num_classes > 6 else ""))
    for split, dataset in bundle.datasets.items():
        logger.info("  %-5s : %6d images", split, len(dataset))
    save_labels(output_dir / "labels.json", bundle.class_names)
    save_json(output_dir / "dataset_summary.json", bundle.summary())

    # ---------------------------------------------------------------- model
    model = build_model(
        arch=config.model.name,
        num_classes=bundle.num_classes,
        pretrained=config.model.pretrained,
        dropout=config.model.dropout,
    ).to(device)
    if device.type == "cpu" and torch.backends.mkldnn.is_available():
        model.to(memory_format=torch.channels_last)
    logger.info("Model: %s | parameters: %s", config.model.name, count_parameters(model))

    # Param groups must be captured while everything is trainable; frozen
    # parameters simply produce no gradient and are skipped by the optimizer.
    groups = model.param_groups(head_lr=config.optim.lr, backbone_lr=config.optim.backbone_lr)
    warmup_epochs = max(config.model.freeze_backbone_epochs, 0)
    if warmup_epochs > 0:
        model.freeze_backbone()
        logger.info("Backbone frozen for the first %d epoch(s).", warmup_epochs)

    optimizer = build_optimizer(groups, config.optim)
    steps_per_epoch = max(len(bundle.train_loader), 1)
    scheduler, scheduler_mode = build_scheduler(optimizer, config.optim, steps_per_epoch)

    class_weights = None
    if not config.data.balance_classes:
        # Sampler and loss weighting solve the same problem - use exactly one.
        class_weights = class_weights_for_loss(
            bundle.datasets["train"].targets, bundle.num_classes
        ).to(device)
    criterion = build_criterion(config.optim, class_weights)

    use_amp = config.optim.amp and device.type == "cuda"
    scaler = torch.cuda.amp.GradScaler(enabled=use_amp) if use_amp else None

    writer = None
    if config.runtime.tensorboard:
        try:
            from torch.utils.tensorboard import SummaryWriter

            writer = SummaryWriter(log_dir=str(output_dir / "tensorboard"))
        except ImportError:
            logger.warning("tensorboard not installed - skipping TB logging.")

    # ---------------------------------------------------------------- resume
    start_epoch = 0
    if args.resume:
        checkpoint = load_checkpoint(args.resume, map_location=device)
        model.load_state_dict(checkpoint["model_state"])
        if "optimizer_state" in checkpoint:
            optimizer.load_state_dict(checkpoint["optimizer_state"])
        start_epoch = int(checkpoint.get("epoch", 0)) + 1
        logger.info("Resumed from %s at epoch %d", args.resume, start_epoch)

    # ---------------------------------------------------------------- train
    monitor = config.optim.monitor.replace("val_", "")
    stopper = EarlyStopping(patience=config.optim.early_stopping_patience, mode="max")
    history: list[dict] = []
    best_metrics: dict = {}

    with Timer("training") as total_timer:
        for epoch in range(start_epoch, config.optim.epochs):
            if warmup_epochs and epoch == warmup_epochs:
                model.unfreeze_backbone()
                logger.info("Backbone unfrozen at epoch %d - full fine-tuning starts.", epoch + 1)

            train_stats = train_one_epoch(
                model=model,
                loader=bundle.train_loader,
                criterion=criterion,
                optimizer=optimizer,
                device=device,
                cfg=config.optim,
                scaler=scaler,
                scheduler=scheduler,
                scheduler_mode=scheduler_mode,
                epoch=epoch,
                log_every=config.runtime.log_every,
            )

            if bundle.val_loader is not None:
                val_metrics, *_ = evaluate(
                    model, bundle.val_loader, criterion, device, bundle.class_names, "val"
                )
                monitored = getattr(val_metrics, monitor, val_metrics.f1_macro)
            else:  # no validation split - fall back to the training accuracy
                from .engine import MetricResult

                val_metrics = MetricResult(loss=train_stats["loss"], accuracy=train_stats["accuracy"])
                monitored = train_stats["accuracy"]

            if scheduler is not None and scheduler_mode == "epoch":
                scheduler.step()
            elif scheduler is not None and scheduler_mode == "metric":
                scheduler.step(monitored)

            current_lr = optimizer.param_groups[-1]["lr"]
            logger.info(
                "Epoch %2d/%d | train loss %.4f acc %.4f | val loss %.4f acc %.4f f1 %.4f | lr %.2e",
                epoch + 1,
                config.optim.epochs,
                train_stats["loss"],
                train_stats["accuracy"],
                val_metrics.loss,
                val_metrics.accuracy,
                val_metrics.f1_macro,
                current_lr,
            )

            record = {
                "epoch": epoch + 1,
                "lr": current_lr,
                "train_loss": train_stats["loss"],
                "train_accuracy": train_stats["accuracy"],
                **val_metrics.scalars("val_"),
            }
            history.append(record)

            if writer is not None:
                for key, value in record.items():
                    if key != "epoch":
                        writer.add_scalar(key.replace("_", "/", 1), value, epoch)

            if stopper.step(monitored):
                best_metrics = {**record, "monitored": monitor, "monitored_value": monitored}
                save_checkpoint(
                    output_dir / "best.pt",
                    model,
                    bundle.class_names,
                    config.to_dict(),
                    epoch,
                    best_metrics,
                    optimizer,
                )
                logger.info("  -> new best %s = %.4f (checkpoint saved)", monitor, monitored)

            if config.runtime.save_last:
                save_checkpoint(
                    output_dir / "last.pt",
                    model,
                    bundle.class_names,
                    config.to_dict(),
                    epoch,
                    record,
                    optimizer,
                )

            save_json(output_dir / "history.json", {"history": history})
            if stopper.should_stop:
                break

    logger.info("Training finished in %s", human_time(total_timer.seconds))
    save_training_curves(history, output_dir / "training_curves.png")

    # ---------------------------------------------------------------- test
    results = {
        "best": best_metrics,
        "history": history,
        "train_seconds": total_timer.seconds,
        "class_names": bundle.class_names,
        "config": config.to_dict(),
    }

    if bundle.test_loader is not None and not args.skip_test:
        best_path = output_dir / "best.pt"
        if best_path.exists():
            checkpoint = load_checkpoint(best_path, map_location=device)
            model.load_state_dict(checkpoint["model_state"])
            logger.info("Loaded best checkpoint for the test pass.")

        test_metrics, y_true, y_pred, _ = evaluate(
            model, bundle.test_loader, criterion, device, bundle.class_names, "test"
        )
        logger.info(
            "TEST | acc %.4f | top3 %.4f | macro-F1 %.4f | macro-P %.4f | macro-R %.4f",
            test_metrics.accuracy,
            test_metrics.top3_accuracy,
            test_metrics.f1_macro,
            test_metrics.precision_macro,
            test_metrics.recall_macro,
        )
        results["test"] = {
            **test_metrics.scalars(),
            "per_class_f1": test_metrics.per_class_f1,
        }
        if test_metrics.confusion_matrix is not None:
            np.savetxt(output_dir / "confusion_matrix.csv", test_metrics.confusion_matrix, fmt="%d", delimiter=",")
            save_confusion_matrix(
                test_metrics.confusion_matrix, bundle.class_names, output_dir / "confusion_matrix.png"
            )
        save_classification_report(y_true, y_pred, bundle.class_names, output_dir / "classification_report.txt")

    save_json(output_dir / "metrics.json", results)
    if writer is not None:
        writer.close()

    logger.info("Artifacts written to %s", output_dir.resolve())
    print(json.dumps({k: v for k, v in results.get("test", {}).items() if k != "per_class_f1"}, indent=2))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
