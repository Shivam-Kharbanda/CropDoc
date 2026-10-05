"""Optuna hyper-parameter search.

Structure follows the reference repository's ``hopt.py``
(Daraan/CropAndWeedDetection): a declarative ``HP_SPACE`` of typed parameters, a
generic ``suggest_hparam`` dispatcher, enqueued "corner" trials, and a pruner
that kills unpromising runs early.  It is re-implemented here for a plain
PyTorch classification loop (the reference used PyTorch-Lightning callbacks).

    python -m cropdoc.hopt --config configs/efficientnet_b0.yaml --trials 20 --trial-epochs 6
"""

from __future__ import annotations

import argparse
import copy
from collections import namedtuple
from pathlib import Path
from typing import Dict, List, Optional, Union

import torch

from .config import Config
from .data import build_dataloaders
from .engine import build_criterion, build_optimizer, build_scheduler, evaluate, train_one_epoch
from .models import build_model
from .utils import resolve_device, save_json, seed_everything, setup_logging

HParamFloat = namedtuple("HParamFloat", ["name", "low", "high", "step", "log"])
HParamInt = namedtuple("HParamInt", ["name", "low", "high", "step", "log"])
HParamCategorical = namedtuple("HParamCategorical", ["name", "choices"])

#: Search space. Ranges chosen around the defaults that work for fine-tuning
#: ImageNet backbones on leaf imagery.
HP_SPACE: Dict[str, Union[HParamFloat, HParamInt, HParamCategorical]] = {
    "lr": HParamFloat("lr", 5e-5, 3e-3, None, True),
    "backbone_lr_ratio": HParamFloat("backbone_lr_ratio", 0.02, 1.0, None, True),
    "weight_decay": HParamFloat("weight_decay", 1e-6, 1e-2, None, True),
    "dropout": HParamFloat("dropout", 0.0, 0.5, 0.05, False),
    "label_smoothing": HParamFloat("label_smoothing", 0.0, 0.2, 0.05, False),
    "freeze_backbone_epochs": HParamInt("freeze_backbone_epochs", 0, 3, 1, False),
    "optimizer": HParamCategorical("optimizer", ["adamw", "sgd"]),
    "scheduler": HParamCategorical("scheduler", ["cosine", "onecycle", "plateau"]),
}

#: Trials enqueued before the sampler takes over, mirroring the reference repo's
#: habit of probing the corners of the space first.
SEED_TRIALS: List[Dict[str, object]] = [
    {  # conservative fine-tuning baseline
        "lr": 3e-4,
        "backbone_lr_ratio": 0.1,
        "weight_decay": 1e-4,
        "dropout": 0.3,
        "label_smoothing": 0.1,
        "freeze_backbone_epochs": 2,
        "optimizer": "adamw",
        "scheduler": "cosine",
    },
    {  # aggressive: high LR, no freezing
        "lr": 2e-3,
        "backbone_lr_ratio": 1.0,
        "weight_decay": 1e-5,
        "dropout": 0.1,
        "label_smoothing": 0.0,
        "freeze_backbone_epochs": 0,
        "optimizer": "sgd",
        "scheduler": "onecycle",
    },
    {  # heavy regularisation
        "lr": 1e-4,
        "backbone_lr_ratio": 0.05,
        "weight_decay": 5e-3,
        "dropout": 0.5,
        "label_smoothing": 0.2,
        "freeze_backbone_epochs": 3,
        "optimizer": "adamw",
        "scheduler": "plateau",
    },
]


def suggest_hparam(trial, param):
    """Dispatch to the right ``trial.suggest_*`` call (reference-repo pattern)."""
    if isinstance(param, HParamInt):
        return trial.suggest_int(param.name, param.low, param.high, step=param.step or 1, log=param.log)
    if isinstance(param, HParamFloat):
        if param.step is not None and not param.log:
            return trial.suggest_float(param.name, param.low, param.high, step=param.step)
        return trial.suggest_float(param.name, param.low, param.high, log=param.log)
    if isinstance(param, HParamCategorical):
        return trial.suggest_categorical(param.name, param.choices)
    raise ValueError(f"Unsupported hyper-parameter descriptor: {param!r}")


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Optuna hyper-parameter search for cropdoc.")
    parser.add_argument("--config", type=str, default=None)
    parser.add_argument("--trials", type=int, default=20)
    parser.add_argument("--trial-epochs", type=int, default=6, help="Epochs per trial (keep small).")
    parser.add_argument("--study-name", type=str, default="cropdoc-hpo")
    parser.add_argument("--storage", type=str, default=None, help="e.g. sqlite:///runs/hpo.db")
    parser.add_argument("--output-dir", type=str, default="runs/hpo")
    parser.add_argument("--timeout", type=int, default=None, help="Seconds before the study stops.")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    try:
        import optuna
        from optuna.pruners import MedianPruner
        from optuna.samplers import TPESampler
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise SystemExit("optuna is required for hyper-parameter search: pip install optuna") from exc

    args = parse_args(argv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logging(output_dir)

    base_config = Config.load(args.config) if args.config else Config()
    device = resolve_device(base_config.runtime.device)
    logger.info("HPO device: %s | %d trials x %d epochs", device, args.trials, args.trial_epochs)

    # The dataset is loaded once per trial because batch size stays fixed; this
    # keeps the objective self-contained and safe for parallel workers.
    def objective(trial) -> float:
        config = copy.deepcopy(base_config)
        seed_everything(config.runtime.seed)

        config.optim.lr = suggest_hparam(trial, HP_SPACE["lr"])
        config.optim.backbone_lr = config.optim.lr * suggest_hparam(trial, HP_SPACE["backbone_lr_ratio"])
        config.optim.weight_decay = suggest_hparam(trial, HP_SPACE["weight_decay"])
        config.optim.label_smoothing = suggest_hparam(trial, HP_SPACE["label_smoothing"])
        config.optim.optimizer = suggest_hparam(trial, HP_SPACE["optimizer"])
        config.optim.scheduler = suggest_hparam(trial, HP_SPACE["scheduler"])
        config.model.dropout = suggest_hparam(trial, HP_SPACE["dropout"])
        config.model.freeze_backbone_epochs = suggest_hparam(trial, HP_SPACE["freeze_backbone_epochs"])
        config.optim.epochs = args.trial_epochs

        bundle = build_dataloaders(config.data, config.augmentation, seed=config.runtime.seed)
        model = build_model(
            arch=config.model.name,
            num_classes=bundle.num_classes,
            pretrained=config.model.pretrained,
            dropout=config.model.dropout,
        ).to(device)

        groups = model.param_groups(config.optim.lr, config.optim.backbone_lr)
        if config.model.freeze_backbone_epochs > 0:
            model.freeze_backbone()

        optimizer = build_optimizer(groups, config.optim)
        scheduler, scheduler_mode = build_scheduler(optimizer, config.optim, max(len(bundle.train_loader), 1))
        criterion = build_criterion(config.optim)
        scaler = torch.cuda.amp.GradScaler(enabled=config.optim.amp and device.type == "cuda")

        best_score = 0.0
        for epoch in range(config.optim.epochs):
            if config.model.freeze_backbone_epochs and epoch == config.model.freeze_backbone_epochs:
                model.unfreeze_backbone()

            train_one_epoch(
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
                log_every=1000,
            )

            loader = bundle.val_loader or bundle.train_loader
            metrics, *_ = evaluate(model, loader, criterion, device, bundle.class_names, "val")
            score = metrics.f1_macro
            best_score = max(best_score, score)

            if scheduler is not None and scheduler_mode == "epoch":
                scheduler.step()
            elif scheduler is not None and scheduler_mode == "metric":
                scheduler.step(score)

            # Report + prune: stop clearly-losing configurations early.
            trial.report(score, epoch)
            if trial.should_prune():
                raise optuna.TrialPruned()

        return best_score

    sampler = TPESampler(seed=base_config.runtime.seed, n_startup_trials=max(len(SEED_TRIALS), 5))
    pruner = MedianPruner(n_startup_trials=3, n_warmup_steps=2)
    study = optuna.create_study(
        study_name=args.study_name,
        storage=args.storage,
        direction="maximize",
        sampler=sampler,
        pruner=pruner,
        load_if_exists=True,
    )
    for parameters in SEED_TRIALS:
        study.enqueue_trial(parameters)

    study.optimize(objective, n_trials=args.trials, timeout=args.timeout, gc_after_trial=True)

    logger.info("Best macro-F1: %.4f", study.best_value)
    logger.info("Best params: %s", study.best_params)

    save_json(
        output_dir / "best_params.json",
        {
            "best_value": study.best_value,
            "best_params": study.best_params,
            "n_trials": len(study.trials),
            "trials": [
                {
                    "number": trial.number,
                    "value": trial.value,
                    "state": str(trial.state),
                    "params": trial.params,
                }
                for trial in study.trials
            ],
        },
    )

    # Write a ready-to-train config with the winning hyper-parameters applied.
    tuned = copy.deepcopy(base_config)
    params = study.best_params
    tuned.optim.lr = params.get("lr", tuned.optim.lr)
    tuned.optim.backbone_lr = tuned.optim.lr * params.get("backbone_lr_ratio", 0.1)
    tuned.optim.weight_decay = params.get("weight_decay", tuned.optim.weight_decay)
    tuned.optim.label_smoothing = params.get("label_smoothing", tuned.optim.label_smoothing)
    tuned.optim.optimizer = params.get("optimizer", tuned.optim.optimizer)
    tuned.optim.scheduler = params.get("scheduler", tuned.optim.scheduler)
    tuned.model.dropout = params.get("dropout", tuned.model.dropout)
    tuned.model.freeze_backbone_epochs = params.get("freeze_backbone_epochs", tuned.model.freeze_backbone_epochs)
    tuned.runtime.output_dir = str(Path(tuned.runtime.output_dir).parent / "tuned")
    tuned.save(output_dir / "tuned_config.yaml")
    logger.info("Tuned config written to %s", output_dir / "tuned_config.yaml")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
