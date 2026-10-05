"""Tests for the weather-driven disease-spread model.

These assert *agronomic* behaviour, not just that the code runs: late blight
must spike in cool wet weather, powdery mildew must be suppressed by rain, and
spider mites must peak when it is hot and dry.  Getting those directions wrong
would make the advice actively harmful, so they are pinned down here.
"""

from __future__ import annotations

import pytest

from app.services.knowledge import get_knowledge_base
from app.services.risk import (
    assess_spread_risk,
    classify_risk,
    estimate_leaf_wetness_hours,
    moisture_response,
    score_conditions,
    temperature_score,
)

KB = get_knowledge_base()

LATE_BLIGHT = "Tomato___Late_blight"
POWDERY_MILDEW = "Squash___Powdery_mildew"
SPIDER_MITES = "Tomato___Spider_mites Two-spotted_spider_mite"
TYLCV = "Tomato___Tomato_Yellow_Leaf_Curl_Virus"
HEALTHY = "Tomato___healthy"


def weather(temp, humidity, rain=0.0, wind=2.0):
    return {
        "temperature_c": temp,
        "humidity_pct": humidity,
        "rain_1h_mm": rain,
        "wind_speed_ms": wind,
    }


def score_for(class_name, temp, humidity, rain=0.0, wind=2.0, severity="Moderate"):
    entry = KB.get(class_name)
    return assess_spread_risk(entry, weather(temp, humidity, rain, wind), [], severity)


class TestRiskBands:
    @pytest.mark.parametrize(
        "score,level",
        [(0, "Low"), (24.9, "Low"), (25, "Moderate"), (49.9, "Moderate"),
         (50, "High"), (74.9, "High"), (75, "Very High"), (100, "Very High")],
    )
    def test_bands(self, score, level):
        assert classify_risk(score)["level"] == level


class TestMoistureResponse:
    @pytest.mark.parametrize(
        "class_name,expected",
        [
            (LATE_BLIGHT, "positive"),
            ("Tomato___Septoria_leaf_spot", "positive"),
            (POWDERY_MILDEW, "humid_no_water"),
            ("Cherry_(including_sour)___Powdery_mildew", "humid_no_water"),
            (SPIDER_MITES, "negative"),
            (TYLCV, "vector"),
        ],
    )
    def test_classification(self, class_name, expected):
        entry = KB.get(class_name)
        assert moisture_response(entry["favourable_conditions"], entry["pathogen_type"]) == expected


class TestTemperatureGate:
    def test_optimum_scores_one(self):
        conditions = KB.get(LATE_BLIGHT)["favourable_conditions"]
        assert temperature_score(18, conditions) == 1.0

    def test_outside_range_scores_zero(self):
        conditions = KB.get(LATE_BLIGHT)["favourable_conditions"]
        assert temperature_score(45, conditions) == 0.0
        assert temperature_score(-5, conditions) == 0.0

    def test_freezing_weather_suppresses_late_blight(self):
        """No matter how wet, nothing infects at -5 C."""
        assert score_for(LATE_BLIGHT, -5, 100, rain=20).get("risk_score", 0) < 10

    def test_missing_temperature_is_neutral_not_confident(self):
        conditions = KB.get(LATE_BLIGHT)["favourable_conditions"]
        assert temperature_score(None, conditions) == 0.5


class TestLateBlight:
    def test_cool_and_wet_is_dangerous(self):
        result = score_for(LATE_BLIGHT, 16, 95, rain=6)
        assert result["risk_level"] in {"High", "Very High"}
        assert result["risk_score"] > 55

    def test_hot_and_dry_is_safe(self):
        result = score_for(LATE_BLIGHT, 36, 25, rain=0)
        assert result["risk_level"] == "Low"

    def test_rain_increases_risk(self):
        dry = score_for(LATE_BLIGHT, 18, 80, rain=0)["risk_score"]
        wet = score_for(LATE_BLIGHT, 18, 80, rain=10)["risk_score"]
        assert wet > dry


class TestPowderyMildew:
    def test_warm_humid_and_dry_is_dangerous(self):
        result = score_for(POWDERY_MILDEW, 25, 75, rain=0)
        assert result["risk_score"] > 45

    def test_rain_suppresses_it(self):
        """Free water washes the spores off - the opposite of most fungi."""
        dry = score_for(POWDERY_MILDEW, 25, 75, rain=0)["risk_score"]
        wet = score_for(POWDERY_MILDEW, 25, 75, rain=12)["risk_score"]
        assert wet < dry


class TestSpiderMites:
    def test_hot_and_dry_is_dangerous(self):
        result = score_for(SPIDER_MITES, 32, 30, rain=0)
        assert result["risk_score"] > 55

    def test_cool_and_humid_is_safe(self):
        result = score_for(SPIDER_MITES, 18, 95, rain=5)
        assert result["risk_score"] < 35

    def test_direction_is_inverted_versus_fungi(self):
        hot_dry = weather(32, 30, 0)
        cool_wet = weather(16, 95, 6)
        mites = KB.get(SPIDER_MITES)
        blight = KB.get(LATE_BLIGHT)

        mites_dry = assess_spread_risk(mites, hot_dry, [], "Moderate")["risk_score"]
        mites_wet = assess_spread_risk(mites, cool_wet, [], "Moderate")["risk_score"]
        blight_dry = assess_spread_risk(blight, hot_dry, [], "Moderate")["risk_score"]
        blight_wet = assess_spread_risk(blight, cool_wet, [], "Moderate")["risk_score"]

        assert mites_dry > mites_wet
        assert blight_wet > blight_dry


class TestVectorBorne:
    def test_warm_moderate_humidity_favours_whitefly(self):
        assert score_for(TYLCV, 30, 55, rain=0)["risk_score"] > 40

    def test_heavy_rain_reduces_vector_activity(self):
        dry = score_for(TYLCV, 30, 55, rain=0)["risk_score"]
        storm = score_for(TYLCV, 30, 55, rain=25)["risk_score"]
        assert storm < dry

    def test_explanation_mentions_the_vector(self):
        result = score_for(TYLCV, 30, 55)
        assert "vector" in result["response_explanation"].lower()


class TestSeverityAndSpreadModulation:
    def test_existing_severity_raises_risk(self):
        mild = score_for(LATE_BLIGHT, 16, 95, rain=6, severity="Mild")["risk_score"]
        severe = score_for(LATE_BLIGHT, 16, 95, rain=6, severity="Severe")["risk_score"]
        assert severe > mild

    def test_healthy_leaf_is_not_applicable(self):
        result = score_for(HEALTHY, 16, 95, rain=6)
        assert result["applicable"] is False
        assert result["risk_score"] == 0.0

    def test_scores_stay_within_bounds(self):
        for temp in (-10, 5, 15, 25, 35, 45):
            for humidity in (10, 50, 90, 100):
                for rain in (0, 5, 30):
                    result = score_for(LATE_BLIGHT, temp, humidity, rain)
                    assert 0.0 <= result["risk_score"] <= 100.0


class TestLeafWetness:
    def test_saturated_air_keeps_leaves_wet_longest(self):
        assert estimate_leaf_wetness_hours(95, 0) > estimate_leaf_wetness_hours(75, 0)

    def test_rain_adds_drying_time(self):
        assert estimate_leaf_wetness_hours(80, 5) > estimate_leaf_wetness_hours(80, 0)

    def test_never_exceeds_the_window(self):
        assert estimate_leaf_wetness_hours(100, 100, hours=24) <= 24


class TestForecastOutlook:
    def _forecast(self):
        return [
            {"date": "2026-08-13", "temp_avg_c": 17, "humidity_max_pct": 95,
             "rain_total_mm": 8, "wind_avg_ms": 2, "max_pop": 0.9, "condition": "Rain"},
            {"date": "2026-08-14", "temp_avg_c": 30, "humidity_max_pct": 40,
             "rain_total_mm": 0, "wind_avg_ms": 3, "max_pop": 0.0, "condition": "Clear"},
            {"date": "2026-08-15", "temp_avg_c": 19, "humidity_max_pct": 88,
             "rain_total_mm": 2, "wind_avg_ms": 2, "max_pop": 0.4, "condition": "Clouds"},
        ]

    def test_outlook_has_one_entry_per_day(self):
        result = assess_spread_risk(KB.get(LATE_BLIGHT), weather(18, 85, 2), self._forecast(), "Moderate")
        assert len(result["outlook"]) == 3
        assert all("risk_score" in day and "risk_level" in day for day in result["outlook"])

    def test_peak_day_is_the_wettest_coolest_one(self):
        result = assess_spread_risk(KB.get(LATE_BLIGHT), weather(18, 85, 2), self._forecast(), "Moderate")
        assert result["peak_risk_day"]["date"] == "2026-08-13"

    def test_spray_window_avoids_rain(self):
        result = assess_spread_risk(KB.get(LATE_BLIGHT), weather(18, 85, 2), self._forecast(), "Moderate")
        assert result["recommended_spray_window"]["date"] == "2026-08-14"

    def test_advice_is_actionable(self):
        result = assess_spread_risk(KB.get(LATE_BLIGHT), weather(16, 95, 8), self._forecast(), "Severe")
        assert len(result["advice"]) >= 2
        assert any("spray" in message.lower() or "treat" in message.lower() for message in result["advice"])


class TestComponents:
    def test_components_are_reported_and_bounded(self):
        entry = KB.get(LATE_BLIGHT)
        _, components, _ = score_conditions(
            18, 90, 4, 3, entry["favourable_conditions"], entry["pathogen_type"]
        )
        for value in components.to_dict().values():
            assert 0.0 <= value <= 1.0

    def test_every_disease_has_a_usable_weather_profile(self):
        """No disease may crash the risk engine."""
        for class_name, entry in KB.diseases.items():
            result = assess_spread_risk(entry, weather(22, 80, 2), [], "Moderate")
            assert "applicable" in result
            if entry["pathogen_type"] != "none":
                assert result["applicable"] is True, class_name
                assert 0.0 <= result["risk_score"] <= 100.0
