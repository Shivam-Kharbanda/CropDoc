"""Conformal prediction sets and the OOD flag (NumPy only - no torch needed)."""

from __future__ import annotations

import numpy as np
import pytest

from cropdoc.trust import (
    Calibration,
    assess,
    calibrate,
    conformal_quantile,
    energy_score,
    evaluate_sets,
    find_calibration,
    normalised_entropy,
    prediction_set_lac,
    prediction_set_mass,
    softmax,
)

CLASSES = ["A___x", "A___healthy", "B___y", "B___healthy"]


def _synthetic(n: int, seed: int = 0, sharpness: float = 4.0):
    rng = np.random.default_rng(seed)
    labels = rng.integers(0, len(CLASSES), size=n)
    logits = rng.normal(0, 1, size=(n, len(CLASSES)))
    logits[np.arange(n), labels] += sharpness
    return logits, labels


def test_softmax_rows_sum_to_one():
    p = softmax(np.array([[1.0, 2.0, 3.0], [1000.0, 0.0, 0.0]]))
    assert np.allclose(p.sum(axis=1), 1.0)
    assert np.isfinite(p).all()


def test_entropy_bounds():
    assert normalised_entropy(np.array([1.0, 0, 0, 0])) == pytest.approx(0.0, abs=1e-6)
    assert normalised_entropy(np.full(4, 0.25)) == pytest.approx(1.0)
    assert normalised_entropy(np.array([1.0])) == 0.0


def test_energy_is_lower_for_confident_logits():
    assert energy_score(np.array([10.0, 0, 0])) < energy_score(np.array([0.1, 0, 0]))


def test_quantile_validates_input():
    with pytest.raises(ValueError):
        conformal_quantile([], 0.1)
    with pytest.raises(ValueError):
        conformal_quantile([0.5], 0.0)


def test_too_few_points_includes_everything():
    # n=5 cannot certify 99 % coverage: the set must then contain every class.
    assert conformal_quantile([0.9] * 5, 0.01) == 1.0


def test_coverage_guarantee_holds_on_fresh_data():
    logits, labels = _synthetic(3000, seed=1, sharpness=2.0)
    cal = calibrate(logits[:1500], labels[:1500], CLASSES, alpha=0.1)
    report = evaluate_sets(softmax(logits[1500:]), labels[1500:], cal.qhat)
    assert report["empirical_coverage"] >= 0.88  # 0.90 minus sampling noise
    assert 0 < report["average_set_size"] <= len(CLASSES)


def test_lac_set_is_sorted_and_may_be_empty():
    p = np.array([0.1, 0.6, 0.3, 0.0])
    assert prediction_set_lac(p, qhat=0.75) == [1, 2]
    assert prediction_set_lac(p, qhat=0.1) == []


def test_mass_set_is_never_empty():
    assert len(prediction_set_mass(np.full(4, 0.25), 0.9)) == 4
    assert len(prediction_set_mass(np.array([0.97, 0.01, 0.01, 0.01]), 0.9)) == 1
    assert len(prediction_set_mass(np.array([0.5, 0.45, 0.05, 0.0]), 0.9)) == 2


@pytest.mark.parametrize(
    "logits, verdict",
    [
        (np.array([9.0, 0.0, 0.0, 0.0]), "confident"),
        (np.array([3.0, 2.9, -4.0, -4.0]), "ambiguous"),
    ],
)
def test_verdicts(logits, verdict):
    cal = Calibration(alpha=0.1, qhat=0.7, energy_threshold=None, num_calibration=100, class_names=CLASSES)
    result = assess(logits, softmax(logits), CLASSES, cal, leaf_likeness=0.8)
    assert result["verdict"] == verdict
    assert result["calibrated"] is True
    assert result["prediction_set"][0]["class_name"] == "A___x"


def test_empty_set_is_uncertain_while_energy_and_non_leaf_are_unknown():
    flat = np.array([0.1, 0.0, 0.05, 0.0])
    tight = Calibration(alpha=0.1, qhat=0.2, energy_threshold=None, num_calibration=100, class_names=CLASSES)
    below = assess(flat, softmax(flat), CLASSES, tight)
    assert below["verdict"] == "uncertain" and below["set_size"] == 1 and below["needs_review"] is True

    sharp = np.array([9.0, 0.0, 0.0, 0.0])
    strict_energy = Calibration(alpha=0.1, qhat=0.7, energy_threshold=-20.0, num_calibration=100, class_names=CLASSES)
    flagged = assess(sharp, softmax(sharp), CLASSES, strict_energy)
    assert flagged["verdict"] == "unknown" and flagged["ood"] is True

    loose = Calibration(alpha=0.1, qhat=0.7, energy_threshold=None, num_calibration=100, class_names=CLASSES)
    assert assess(sharp, softmax(sharp), CLASSES, loose, leaf_likeness=0.01)["verdict"] == "unknown"


def test_uncalibrated_fallback_is_labelled():
    logits = np.array([5.0, 0.0, 0.0, 0.0])
    result = assess(logits, softmax(logits), CLASSES, None)
    assert result["calibrated"] is False
    assert result["set_size"] >= 1
    assert result["energy_threshold"] is None


def test_needs_review_tracks_uncertainty():
    sure = np.array([12.0, 0.0, 0.0, 0.0])
    unsure = np.array([1.0, 0.9, 0.8, 0.7])
    cal = Calibration(alpha=0.1, qhat=0.95, energy_threshold=None, num_calibration=10, class_names=CLASSES)
    assert assess(sure, softmax(sure), CLASSES, cal)["needs_review"] is False
    assert assess(unsure, softmax(unsure), CLASSES, cal)["needs_review"] is True


def test_calibration_round_trip_and_class_check(tmp_path):
    logits, labels = _synthetic(200)
    cal = calibrate(logits, labels, CLASSES)
    checkpoint = tmp_path / "best.pt"
    cal.save(tmp_path / "calibration.json")
    loaded = find_calibration(checkpoint, CLASSES)
    assert loaded is not None and loaded.qhat == pytest.approx(cal.qhat)
    with pytest.raises(ValueError):
        find_calibration(checkpoint, list(reversed(CLASSES)))
    assert find_calibration(tmp_path / "other" / "best.pt", CLASSES) is None


def test_corrupt_calibration_values_rejected(tmp_path):
    (tmp_path / "calibration.json").write_text('{"alpha": 2, "qhat": 0.5}', encoding="utf-8")
    with pytest.raises(ValueError):
        find_calibration(tmp_path / "best.pt", CLASSES)


def test_auto_alpha_matches_model_accuracy():
    from cropdoc.trust import choose_alpha

    assert choose_alpha(0.008, 8000) == 0.01   # 99 %-accurate model -> 99 % guarantee
    assert choose_alpha(0.03, 8000) == 0.05
    assert choose_alpha(0.30, 8000) == 0.10    # weak model: loosest setting
    assert choose_alpha(0.0, 50) == 0.02       # 50 points cannot certify 99 %


def test_accurate_model_rarely_gets_empty_sets():
    """A 90 % guarantee on a 99 %-accurate model would empty ~9 % of sets; auto alpha must not."""
    logits, labels = _synthetic(6000, seed=3, sharpness=7.0)
    cal = calibrate(logits[:3000], labels[:3000], CLASSES)  # alpha=None -> auto
    assert cal.alpha == 0.01
    report = evaluate_sets(softmax(logits[3000:]), labels[3000:], cal.qhat)
    assert report["empty_rate"] <= 0.02
    assert report["empirical_coverage"] >= 0.98
