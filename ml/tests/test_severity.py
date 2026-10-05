"""Severity estimator tests, asserted against known lesion areas."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from cropdoc.severity import (
    SEVERITY_ORDER,
    analyse_severity,
    analyse_severity_from_bytes,
    classify_severity,
    segment_leaf,
    severity_overlay,
)

from .conftest import draw_leaf


class TestSeverityBands:
    @pytest.mark.parametrize(
        "percentage,expected",
        [(0.0, "Healthy"), (1.9, "Healthy"), (2.0, "Mild"), (9.9, "Mild"),
         (10.0, "Moderate"), (29.9, "Moderate"), (30.0, "Severe"), (100.0, "Severe")],
    )
    def test_band_boundaries(self, percentage, expected):
        level, _ = classify_severity(percentage)
        assert level == expected

    def test_bands_are_ordered_and_contiguous(self):
        from cropdoc.severity import SEVERITY_BANDS

        for (_, _, high), (_, low, _) in zip(SEVERITY_BANDS, SEVERITY_BANDS[1:]):
            assert high == low, "severity bands must not leave a gap"


class TestAccuracy:
    @pytest.mark.parametrize("fraction", [0.0, 0.05, 0.15, 0.30, 0.50, 0.70])
    def test_estimate_tracks_true_lesion_area(self, fraction):
        image, actual, _ = draw_leaf(lesion_fraction=fraction, seed=int(fraction * 100))
        result = analyse_severity(image)
        # 3 pp tolerance absorbs the morphological clean-up of lesion borders.
        assert abs(result.percentage - actual) < 3.0, (
            f"estimated {result.percentage:.2f}% vs actual {actual:.2f}%"
        )

    def test_healthy_leaf_reads_zero(self, healthy_leaf):
        result = analyse_severity(healthy_leaf)
        assert result.percentage < 2.0
        assert result.level == "Healthy"

    @pytest.mark.parametrize("shade", [(35, 90, 45), (50, 130, 60), (70, 165, 85), (40, 110, 95)])
    def test_healthy_leaves_of_any_shade_read_zero(self, shade):
        """A darker cultivar must not be mistaken for a diseased one."""
        image, _, _ = draw_leaf(lesion_fraction=0.0, leaf_bgr=shade, seed=3)
        assert analyse_severity(image).level == "Healthy"

    @pytest.mark.parametrize("gain", [0.6, 0.8, 1.0, 1.25, 1.5])
    def test_estimate_is_invariant_to_exposure(self, gain):
        """Same leaf, different lighting -> same severity reading."""
        image, actual, _ = draw_leaf(lesion_fraction=0.15, seed=7)
        exposed = np.clip(image.astype(np.float32) * gain, 0, 255).astype(np.uint8)
        result = analyse_severity(exposed)
        assert abs(result.percentage - actual) < 3.5

    @pytest.mark.parametrize(
        "background", [(120, 120, 120), (58, 66, 82), (40, 45, 55), (240, 240, 240), (90, 140, 175)]
    )
    def test_background_is_excluded(self, background):
        """Brown soil must not be counted as diseased leaf tissue."""
        image, _, _ = draw_leaf(lesion_fraction=0.0, background=background, seed=4)
        assert analyse_severity(image).percentage < 2.0


class TestEdgeCases:
    def test_entirely_necrotic_leaf_is_severe(self):
        image, _, _ = draw_leaf(lesion_fraction=0.0, leaf_bgr=(30, 45, 70), seed=5)
        assert analyse_severity(image).level == "Severe"

    def test_entirely_chlorotic_leaf_is_severe(self):
        image, _, _ = draw_leaf(lesion_fraction=0.0, leaf_bgr=(40, 150, 175), seed=6)
        assert analyse_severity(image).level == "Severe"

    def test_healthy_prediction_damps_the_estimate(self):
        """A confident 'healthy' verdict caps the CV reading."""
        image, _, _ = draw_leaf(lesion_fraction=0.25, seed=8)
        raw = analyse_severity(image, predicted_healthy=False)
        damped = analyse_severity(image, predicted_healthy=True)
        assert damped.percentage < raw.percentage
        assert damped.level in {"Healthy", "Mild"}

    def test_lobed_leaf_area_is_not_over_counted(self):
        """Convex hull must not swallow the notches of a lobed leaf."""
        image, _, leaf_area = draw_leaf(lesion_fraction=0.0, lobed=True, seed=9)
        segmented = int((segment_leaf(image) > 0).sum())
        assert abs(segmented - leaf_area) / leaf_area < 0.10

    def test_empty_image_raises(self):
        with pytest.raises(ValueError):
            analyse_severity(np.array([]))

    def test_undecodable_bytes_return_none(self):
        assert analyse_severity_from_bytes(b"not an image") is None


class TestOutputs:
    def test_result_dict_shape(self, diseased_leaf):
        image, _ = diseased_leaf
        payload = analyse_severity(image).to_dict()
        for key in ("level", "percentage", "leaf_area_px", "lesion_area_px",
                    "lesion_count", "confidence", "advice", "index", "diagnostics"):
            assert key in payload
        assert payload["level"] in SEVERITY_ORDER
        assert 0 <= payload["percentage"] <= 100
        assert payload["index"] == SEVERITY_ORDER.index(payload["level"])

    def test_confidence_is_bounded(self, diseased_leaf):
        image, _ = diseased_leaf
        assert 0.0 < analyse_severity(image).confidence <= 1.0

    def test_overlay_matches_input_shape(self, diseased_leaf):
        image, _ = diseased_leaf
        overlay = severity_overlay(image)
        assert overlay.ndim == 3 and overlay.shape[2] == 3
        assert overlay.shape[:2] == image.shape[:2]

    def test_from_bytes_matches_direct_call(self, diseased_leaf):
        image, _ = diseased_leaf
        ok, buffer = cv2.imencode(".png", image)
        assert ok
        from_bytes = analyse_severity_from_bytes(buffer.tobytes())
        direct = analyse_severity(image)
        assert from_bytes is not None
        assert from_bytes.level == direct.level

    def test_large_image_is_downscaled_consistently(self):
        """Resolution must not change the reading."""
        small, actual, _ = draw_leaf(size=400, lesion_fraction=0.2, seed=11)
        large = cv2.resize(small, (1200, 1200), interpolation=cv2.INTER_CUBIC)
        assert abs(analyse_severity(small).percentage - analyse_severity(large).percentage) < 4.0
