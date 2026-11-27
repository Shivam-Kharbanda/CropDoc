"""Uncertainty layer: conformal prediction sets and out-of-distribution flags.

A softmax score is not a probability of being right. This module turns the
model's raw output into three honest signals:

* **Prediction set** (split conformal prediction, LAC score). Calibrated on the
  validation split, the set contains the true class for at least ``1 - alpha``
  of future images drawn from the same distribution - a guarantee, not a hope.
  One class in the set means the model is sure; several mean "one of these";
  an empty set means none of the known classes fits.
* **Out-of-distribution flag** (energy score). Images unlike anything seen in
  training get a high energy; the threshold is the validation 95th percentile.
* **Normalised entropy** (0-1), used to rank scans for farmer review
  (active learning: ask about the scans the model is least sure of).

Everything here is NumPy-only so it can be unit tested without torch.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np

CALIBRATION_FILENAME = "calibration.json"
DEFAULT_ALPHA = 0.10
#: Error rates tried by automatic selection, strictest first.
ALPHA_CANDIDATES = (0.01, 0.02, 0.05, 0.10)
#: Share of genuine validation photos allowed to be flagged as out-of-distribution.
DEFAULT_OOD_PERCENTILE = 99.0
#: Fallback when no calibration file exists: smallest set reaching this cumulative probability.
UNCALIBRATED_MASS = 0.90
#: Entropy above this (0-1 scale) marks a scan as worth a farmer's confirmation.
REVIEW_ENTROPY = 0.35


# --------------------------------------------------------------------------------------
# Maths
# --------------------------------------------------------------------------------------
def softmax(logits: np.ndarray) -> np.ndarray:
    logits = np.asarray(logits, dtype=np.float64)
    shifted = logits - logits.max(axis=-1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=-1, keepdims=True)


def energy_score(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Free energy ``-T * logsumexp(logits / T)``. Higher = less familiar input."""
    logits = np.asarray(logits, dtype=np.float64) / temperature
    peak = logits.max(axis=-1, keepdims=True)
    lse = peak[..., 0] + np.log(np.exp(logits - peak).sum(axis=-1))
    return -temperature * lse


def normalised_entropy(probabilities: np.ndarray) -> float:
    """Shannon entropy scaled to 0 (certain) .. 1 (uniform)."""
    p = np.clip(np.asarray(probabilities, dtype=np.float64), 1e-12, 1.0)
    if p.size <= 1:
        return 0.0
    return float(-(p * np.log(p)).sum() / math.log(p.size))


def conformal_quantile(true_class_probs: Sequence[float], alpha: float) -> float:
    """Split-conformal threshold ``qhat`` for the LAC score ``1 - p_true``.

    Uses the finite-sample corrected level ``ceil((n+1)(1-alpha)) / n``. With too
    few calibration points for the requested alpha the guarantee cannot be met,
    so the threshold becomes 1.0 (every class is included).
    """
    scores = 1.0 - np.asarray(true_class_probs, dtype=np.float64)
    n = scores.size
    if n == 0:
        raise ValueError("Conformal calibration needs at least one example.")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be between 0 and 1.")
    rank = math.ceil((n + 1) * (1.0 - alpha))
    if rank > n:
        return 1.0
    return float(np.sort(scores)[rank - 1])


def prediction_set_lac(probabilities: np.ndarray, qhat: float) -> List[int]:
    """Indices with ``1 - p <= qhat``, most probable first (may be empty)."""
    p = np.asarray(probabilities, dtype=np.float64)
    # A tiny tolerance so a probability sitting exactly on the threshold is kept.
    keep = np.where(1.0 - p <= qhat + 1e-12)[0]
    return [int(i) for i in keep[np.argsort(-p[keep])]]


def prediction_set_mass(probabilities: np.ndarray, mass: float = UNCALIBRATED_MASS) -> List[int]:
    """Smallest top-ranked set whose probabilities sum to at least ``mass`` (never empty)."""
    p = np.asarray(probabilities, dtype=np.float64)
    order = np.argsort(-p)
    cumulative = np.cumsum(p[order])
    cut = int(np.searchsorted(cumulative, mass - 1e-12)) + 1
    return [int(i) for i in order[: max(1, min(cut, p.size))]]


# --------------------------------------------------------------------------------------
# Calibration artefact
# --------------------------------------------------------------------------------------
@dataclass
class Calibration:
    """What ``python -m cropdoc.calibrate`` writes next to the checkpoint."""

    alpha: float
    qhat: float
    energy_threshold: Optional[float]
    num_calibration: int
    class_names: List[str]
    method: str = "split-conformal (LAC)"
    created_at: Optional[str] = None
    evaluation: Dict[str, float] = field(default_factory=dict)

    @property
    def coverage(self) -> float:
        return 1.0 - self.alpha

    def to_dict(self) -> Dict[str, object]:
        return {
            "method": self.method,
            "alpha": self.alpha,
            "coverage": self.coverage,
            "qhat": self.qhat,
            "probability_threshold": 1.0 - self.qhat,
            "energy_threshold": self.energy_threshold,
            "num_calibration": self.num_calibration,
            "class_names": self.class_names,
            "created_at": self.created_at,
            "evaluation": self.evaluation,
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "Calibration":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        alpha = float(payload["alpha"])
        qhat = float(payload["qhat"])
        if not 0.0 < alpha < 1.0 or not 0.0 <= qhat <= 1.0:
            raise ValueError("calibration.json holds out-of-range alpha/qhat values.")
        energy = payload.get("energy_threshold")
        return cls(
            alpha=alpha,
            qhat=qhat,
            energy_threshold=float(energy) if energy is not None else None,
            num_calibration=int(payload.get("num_calibration", 0)),
            class_names=list(payload.get("class_names") or []),
            method=str(payload.get("method", "split-conformal (LAC)")),
            created_at=payload.get("created_at"),
            evaluation=dict(payload.get("evaluation") or {}),
        )


def choose_alpha(top1_error: float, n: int) -> float:
    """Strictest error rate the model can honour.

    alpha must be at least the model's own top-1 error: asking a 99 %-accurate
    model for only 90 % coverage forces the procedure to "spend" the spare 9 %
    on empty sets, so about one genuine photo in ten would be reported as
    unrecognised. It also needs enough calibration points: ``n >= (1-alpha)/alpha``.
    """
    for alpha in ALPHA_CANDIDATES:
        if alpha >= top1_error and math.ceil((n + 1) * (1.0 - alpha)) <= n:
            return alpha
    return ALPHA_CANDIDATES[-1]


def calibrate(
    logits: np.ndarray,
    labels: Sequence[int],
    class_names: Sequence[str],
    alpha: Optional[float] = None,
    ood_percentile: float = DEFAULT_OOD_PERCENTILE,
) -> Calibration:
    """Fit the conformal threshold and the energy OOD threshold on held-out data.

    ``alpha=None`` picks it automatically from the model's accuracy (see :func:`choose_alpha`).
    """
    logits = np.asarray(logits, dtype=np.float64)
    labels = np.asarray(labels, dtype=np.int64)
    if logits.ndim != 2 or logits.shape[0] != labels.shape[0]:
        raise ValueError("logits must be (N, C) and match the number of labels.")
    probabilities = softmax(logits)
    true_probs = probabilities[np.arange(labels.size), labels]
    top1_error = float((probabilities.argmax(axis=1) != labels).mean()) if labels.size else 0.0
    if alpha is None:
        alpha = choose_alpha(top1_error, int(labels.size))
    qhat = conformal_quantile(true_probs, alpha)
    energy_threshold = float(np.percentile(energy_score(logits), ood_percentile))
    return Calibration(
        alpha=float(alpha),
        qhat=qhat,
        energy_threshold=energy_threshold,
        num_calibration=int(labels.size),
        class_names=list(class_names),
        evaluation={"top1_error": round(top1_error, 4), "ood_percentile": ood_percentile},
    )


def evaluate_sets(probabilities: np.ndarray, labels: Sequence[int], qhat: float) -> Dict[str, float]:
    """Empirical coverage and set sizes on a *separate* split (sanity check of the guarantee)."""
    probabilities = np.asarray(probabilities, dtype=np.float64)
    labels = np.asarray(labels, dtype=np.int64)
    sets = [prediction_set_lac(row, qhat) for row in probabilities]
    sizes = np.array([len(s) for s in sets], dtype=np.float64)
    covered = np.array([label in s for s, label in zip(sets, labels)], dtype=np.float64)
    return {
        "num_images": int(labels.size),
        "empirical_coverage": round(float(covered.mean()), 4) if labels.size else 0.0,
        "average_set_size": round(float(sizes.mean()), 3) if labels.size else 0.0,
        "singleton_rate": round(float((sizes == 1).mean()), 4) if labels.size else 0.0,
        "empty_rate": round(float((sizes == 0).mean()), 4) if labels.size else 0.0,
    }


# --------------------------------------------------------------------------------------
# Serving-time assessment
# --------------------------------------------------------------------------------------
def assess(
    logits: np.ndarray,
    probabilities: np.ndarray,
    class_names: Sequence[str],
    calibration: Optional[Calibration],
    leaf_likeness: Optional[float] = None,
    min_leaf_likeness: float = 0.12,
) -> Dict[str, object]:
    """Turn one image's model output into a trust verdict the UI can explain.

    ``verdict`` is one of:

    * ``confident`` - exactly one class in the prediction set, input looks familiar;
    * ``ambiguous`` - the true class is very likely one of several listed;
    * ``uncertain`` - no class clears the calibrated bar (empty conformal set): the top
      match is shown as the best guess, flagged for confirmation;
    * ``unknown``   - the photo is not a leaf or looks unlike the training data.
    """
    probabilities = np.asarray(probabilities, dtype=np.float64)
    calibrated = calibration is not None
    below_bar = False
    if calibrated:
        indices = prediction_set_lac(probabilities, calibration.qhat)
        coverage = calibration.coverage
        if not indices:
            # Adding the top match can only raise coverage, so the guarantee still holds.
            below_bar = True
            indices = [int(np.argmax(probabilities))]
    else:
        indices = prediction_set_mass(probabilities)
        coverage = UNCALIBRATED_MASS

    energy = float(energy_score(np.asarray(logits, dtype=np.float64)))
    ood_by_energy = bool(
        calibrated and calibration.energy_threshold is not None and energy > calibration.energy_threshold
    )
    not_a_leaf = leaf_likeness is not None and leaf_likeness < min_leaf_likeness
    entropy = normalised_entropy(probabilities)

    if ood_by_energy or not_a_leaf:
        verdict = "unknown"
    elif below_bar:
        verdict = "uncertain"
    elif len(indices) == 1:
        verdict = "confident"
    else:
        verdict = "ambiguous"

    if verdict == "unknown":
        if not_a_leaf:
            reason = "The photo does not look like a leaf."
        elif ood_by_energy:
            reason = "This photo looks unlike anything the model was trained on - it may be a crop or disease it does not know."
    elif verdict == "uncertain":
        reason = (
            "This is the model's best guess, but it is less sure than it is on almost all normal photos. "
            "Check the symptoms before spending money on sprays."
        )
    elif verdict == "ambiguous":
        reason = f"The model cannot separate {len(indices)} possibilities from this photo."
    else:
        reason = "Only one diagnosis passes the statistical check."

    return {
        "calibrated": calibrated,
        "coverage": round(coverage, 4),
        "method": calibration.method if calibrated else "top-probability mass (uncalibrated)",
        "verdict": verdict,
        "reason": reason,
        "prediction_set": [
            {"class_name": class_names[i], "probability": round(float(probabilities[i]), 4)} for i in indices
        ],
        "set_size": len(indices),
        "ood": bool(ood_by_energy),
        "energy": round(energy, 4),
        "energy_threshold": calibration.energy_threshold if calibrated else None,
        "entropy": round(entropy, 4),
        "needs_review": verdict != "confident" or entropy >= REVIEW_ENTROPY,
        "num_calibration": calibration.num_calibration if calibrated else 0,
    }


def find_calibration(checkpoint_path: str | Path, class_names: Sequence[str]) -> Optional[Calibration]:
    """Load ``calibration.json`` beside the checkpoint if it matches the model's classes."""
    path = Path(checkpoint_path).with_name(CALIBRATION_FILENAME)
    if not path.is_file():
        return None
    calibration = Calibration.load(path)
    if calibration.class_names and list(calibration.class_names) != list(class_names):
        raise ValueError(
            f"{path} was made for a different model (class list differs). "
            "Re-run: python -m cropdoc.calibrate --checkpoint <best.pt>"
        )
    return calibration
