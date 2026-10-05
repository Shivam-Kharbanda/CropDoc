"""Weather-driven disease-spread prediction.

This is the "predict disease spread using weather data" objective from the
synopsis.  It is an *epidemiological* model, not a machine-learned one: every
plant disease has a documented envelope of temperature, humidity and leaf
wetness in which its spores germinate and infect.  Those envelopes live in the
``favourable_conditions`` block of the treatment knowledge base, and this module
scores the observed and forecast weather against them.

Four moisture responses are modelled, because lumping them together is the
classic mistake:

``positive``        Most fungi and bacteria (late blight, scab, leaf spots).
                    Risk rises with humidity, rain and long leaf-wetness.
``humid_no_water``  Powdery mildews. They need humid air but free water
                    *suppresses* them, so rain lowers the risk.
``negative``        Mites and other dry-weather pests. Hot and dry is dangerous;
                    rain and humidity knock populations down.
``vector``          Insect-vectored viruses and Huanglongbing. Risk tracks the
                    vector's activity - warm and dry - not leaf wetness.

Reference for the wetness logic: the Smith Period / Hutton Criteria used for
potato late-blight warnings (two consecutive days with T_min > 10 C and >= 11 h
at RH >= 90 %).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

#: Risk bands over the 0-100 index.
RISK_BANDS = [
    ("Low", 0.0, 25.0, "green"),
    ("Moderate", 25.0, 50.0, "yellow"),
    ("High", 50.0, 75.0, "orange"),
    ("Very High", 75.0, 100.01, "red"),
]

#: Component weights per moisture response. They sum to 1.0 in each row.
COMPONENT_WEIGHTS = {
    "positive": {"temperature": 0.35, "moisture": 0.40, "wetness": 0.15, "wind": 0.10},
    "humid_no_water": {"temperature": 0.40, "moisture": 0.40, "wetness": 0.05, "wind": 0.15},
    "negative": {"temperature": 0.45, "moisture": 0.40, "wetness": 0.05, "wind": 0.10},
    "vector": {"temperature": 0.45, "moisture": 0.35, "wetness": 0.05, "wind": 0.15},
}

#: Multiplier applied to the weather score, by how much disease is already present.
SEVERITY_PRESSURE = {"Healthy": 0.55, "Mild": 0.80, "Moderate": 1.0, "Severe": 1.15}

#: Inoculum pressure by how fast the pathogen is known to move.
SPREAD_RATE_FACTOR = {
    "none": 0.0,
    "low": 0.75,
    "moderate": 0.9,
    "high": 1.05,
    "very_high": 1.2,
    "unknown": 1.0,
}


@dataclass
class RiskComponents:
    temperature: float
    moisture: float
    wetness: float
    wind: float

    def to_dict(self) -> Dict[str, float]:
        return {
            "temperature": round(self.temperature, 3),
            "moisture": round(self.moisture, 3),
            "wetness": round(self.wetness, 3),
            "wind": round(self.wind, 3),
        }


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
def classify_risk(score: float) -> Dict[str, Any]:
    for name, low, high, colour in RISK_BANDS:
        if low <= score < high:
            return {"level": name, "colour": colour, "band": [low, min(high, 100.0)]}
    return {"level": "Very High", "colour": "red", "band": [75.0, 100.0]}


def moisture_response(conditions: Dict[str, Any], pathogen_type: str) -> str:
    """Decide which of the four weather responses applies to this disease."""
    if pathogen_type == "pest":
        return "negative"
    if pathogen_type in {"viral", "bacterial"} and not conditions.get("rain_driven", True):
        return "vector"
    if pathogen_type == "viral":
        return "vector"
    wetness_needed = conditions.get("leaf_wetness_hours", 0) or 0
    if wetness_needed == 0 and not conditions.get("rain_driven", False):
        return "humid_no_water"
    return "positive"


def _trapezoid(value: Optional[float], low: float, opt_low: float, opt_high: float, high: float) -> float:
    """Classic trapezoidal membership: 1.0 inside the optimum, tapering to 0 at the extremes."""
    if value is None:
        return 0.5  # unknown -> neutral rather than falsely confident
    if value <= low or value >= high:
        return 0.0
    if opt_low <= value <= opt_high:
        return 1.0
    if value < opt_low:
        return (value - low) / max(opt_low - low, 1e-6)
    return (high - value) / max(high - opt_high, 1e-6)


def temperature_score(temperature: Optional[float], conditions: Dict[str, Any]) -> float:
    return _trapezoid(
        temperature,
        conditions.get("temp_min_c", 5),
        conditions.get("temp_opt_min_c", 18),
        conditions.get("temp_opt_max_c", 28),
        conditions.get("temp_max_c", 38),
    )


def moisture_score(
    humidity: Optional[float],
    rain_mm: float,
    conditions: Dict[str, Any],
    response: str,
) -> float:
    """Humidity/rain favourability, direction depending on the disease type."""
    if humidity is None:
        return 0.5
    threshold = float(conditions.get("humidity_min_pct", 80) or 80)

    if response == "negative":
        # Mites: dry air is dangerous. 30 % RH -> 1.0, 80 % RH -> 0.0
        dryness = max(0.0, min(1.0, (80.0 - humidity) / 50.0))
        rain_penalty = min(rain_mm / 5.0, 1.0)  # rain washes mites off
        return max(0.0, dryness * (1.0 - 0.7 * rain_penalty))

    if response == "vector":
        # Whitefly/psyllid activity: warm and moderately dry, suppressed by heavy rain.
        comfort = 1.0 - abs(humidity - 60.0) / 60.0
        rain_penalty = min(rain_mm / 10.0, 1.0)
        return max(0.0, min(1.0, comfort) * (1.0 - 0.5 * rain_penalty))

    if response == "humid_no_water":
        # Powdery mildew: high RH good, but free water suppresses germination.
        humid = max(0.0, min(1.0, (humidity - (threshold - 25.0)) / 25.0))
        rain_penalty = min(rain_mm / 6.0, 1.0)
        return max(0.0, humid * (1.0 - 0.6 * rain_penalty))

    # positive: most fungi and bacteria
    humid = max(0.0, min(1.0, (humidity - (threshold - 20.0)) / 20.0))
    rain_boost = min(rain_mm / 8.0, 1.0)
    return max(0.0, min(1.0, humid + 0.35 * rain_boost * (1.0 - humid)))


def estimate_leaf_wetness_hours(humidity: Optional[float], rain_mm: float, hours: float = 24.0) -> float:
    """Approximate leaf-wetness duration from RH and rainfall.

    A proper estimate needs a leaf-wetness sensor; the accepted field proxy is
    that leaves stay wet while RH >= 90 %, plus a couple of hours of drying
    after rain. Anything above ~85 % RH keeps dew on the leaf overnight.
    """
    if humidity is None:
        return 0.0
    if humidity >= 90:
        fraction = 0.70
    elif humidity >= 85:
        fraction = 0.45
    elif humidity >= 80:
        fraction = 0.28
    elif humidity >= 70:
        fraction = 0.12
    else:
        fraction = 0.02
    wetness = hours * fraction
    if rain_mm > 0:
        wetness += min(rain_mm * 1.5, 6.0)  # drying time after a shower
    return min(wetness, hours)


def wetness_score(humidity: Optional[float], rain_mm: float, conditions: Dict[str, Any], response: str) -> float:
    """How well the estimated wetness duration meets the pathogen's requirement."""
    required = float(conditions.get("leaf_wetness_hours", 0) or 0)
    if response in {"negative", "vector"} or required <= 0:
        # Not a wetness-driven organism - contribute neutrally.
        return 0.5
    estimated = estimate_leaf_wetness_hours(humidity, rain_mm)
    return max(0.0, min(1.0, estimated / required))


def wind_score(wind_ms: Optional[float], conditions: Dict[str, Any]) -> float:
    """Wind disperses spores and insects, but a gale grounds flying vectors."""
    if wind_ms is None:
        return 0.4
    if not conditions.get("wind_dispersed", False):
        return 0.3
    if wind_ms <= 1.0:
        return 0.25
    if wind_ms <= 6.0:
        return min(1.0, 0.25 + (wind_ms - 1.0) / 5.0 * 0.75)
    return max(0.3, 1.0 - (wind_ms - 6.0) / 10.0)


# --------------------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------------------
def score_conditions(
    temperature: Optional[float],
    humidity: Optional[float],
    rain_mm: float,
    wind_ms: Optional[float],
    conditions: Dict[str, Any],
    pathogen_type: str,
) -> tuple[float, RiskComponents, str]:
    """Score one weather observation, returning ``(0-100, components, response)``."""
    response = moisture_response(conditions, pathogen_type)
    weights = COMPONENT_WEIGHTS[response]

    components = RiskComponents(
        temperature=temperature_score(temperature, conditions),
        moisture=moisture_score(humidity, rain_mm, conditions, response),
        wetness=wetness_score(humidity, rain_mm, conditions, response),
        wind=wind_score(wind_ms, conditions),
    )

    raw = (
        components.temperature * weights["temperature"]
        + components.moisture * weights["moisture"]
        + components.wetness * weights["wetness"]
        + components.wind * weights["wind"]
    )

    # Temperature is a hard gate: outside the pathogen's viable range nothing
    # infects, however wet it is. A small residue (rather than a flat zero) is
    # kept because a field microclimate can run warmer than the weather station
    # that produced the reading.
    if components.temperature == 0.0:
        raw *= 0.05

    return round(min(raw, 1.0) * 100.0, 1), components, response


def assess_spread_risk(
    knowledge_entry: Dict[str, Any],
    current_weather: Dict[str, Any],
    daily_forecast: Optional[List[Dict[str, Any]]] = None,
    severity_level: str = "Moderate",
) -> Dict[str, Any]:
    """Full spread assessment: today's risk plus a 5-day outlook.

    ``knowledge_entry`` is a record from the treatment knowledge base;
    ``current_weather``/``daily_forecast`` come from :mod:`.weather`.
    """
    pathogen_type = knowledge_entry.get("pathogen_type", "unknown")
    conditions = knowledge_entry.get("favourable_conditions")

    if pathogen_type == "none" or not conditions:
        return {
            "applicable": False,
            "reason": (
                "The leaf is healthy, so there is no active infection to spread. "
                "The forecast below still tells you when conditions would favour infection."
                if pathogen_type == "none"
                else "No weather-response profile is available for this disease."
            ),
            "risk_score": 0.0,
            "risk_level": "Low",
            "colour": "green",
            "components": None,
            "outlook": [],
            "advice": [],
        }

    rain_now = float(current_weather.get("rain_1h_mm") or current_weather.get("rain_3h_mm") or 0.0)
    score, components, response = score_conditions(
        current_weather.get("temperature_c"),
        current_weather.get("humidity_pct"),
        rain_now,
        current_weather.get("wind_speed_ms"),
        conditions,
        pathogen_type,
    )

    # Existing disease pressure and the pathogen's intrinsic speed modulate the
    # weather score - the same weather is far more dangerous on an already
    # infected, fast-moving disease.
    pressure = SEVERITY_PRESSURE.get(severity_level, 1.0)
    spread_factor = SPREAD_RATE_FACTOR.get(knowledge_entry.get("spread_rate", "unknown"), 1.0)
    adjusted = min(100.0, score * pressure * spread_factor)

    outlook: List[Dict[str, Any]] = []
    for day in daily_forecast or []:
        day_score, day_components, _ = score_conditions(
            day.get("temp_avg_c"),
            day.get("humidity_max_pct") or day.get("humidity_avg_pct"),
            float(day.get("rain_total_mm") or 0.0),
            day.get("wind_avg_ms"),
            conditions,
            pathogen_type,
        )
        day_adjusted = min(100.0, day_score * pressure * spread_factor)
        band = classify_risk(day_adjusted)
        outlook.append(
            {
                "date": day.get("date"),
                "risk_score": round(day_adjusted, 1),
                "risk_level": band["level"],
                "colour": band["colour"],
                "temp_avg_c": day.get("temp_avg_c"),
                "humidity_max_pct": day.get("humidity_max_pct"),
                "rain_total_mm": day.get("rain_total_mm"),
                "condition": day.get("condition"),
                "components": day_components.to_dict(),
            }
        )

    band = classify_risk(adjusted)
    peak = max(outlook, key=lambda d: d["risk_score"], default=None)
    spray_window = _best_spray_window(daily_forecast or [], response)

    return {
        "applicable": True,
        "pathogen_type": pathogen_type,
        "moisture_response": response,
        "response_explanation": _RESPONSE_EXPLANATIONS[response],
        "risk_score": round(adjusted, 1),
        "risk_level": band["level"],
        "colour": band["colour"],
        "raw_weather_score": score,
        "severity_multiplier": pressure,
        "spread_rate_factor": spread_factor,
        "components": components.to_dict(),
        "favourable_conditions": conditions,
        "outlook": outlook,
        "peak_risk_day": peak,
        "recommended_spray_window": spray_window,
        "advice": _advice(band["level"], response, peak, spray_window, knowledge_entry),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


_RESPONSE_EXPLANATIONS = {
    "positive": (
        "This pathogen needs moisture: warm, humid weather with rain or long dew periods "
        "drives infection, and dry spells slow it down."
    ),
    "humid_no_water": (
        "Powdery mildews need humid air but NOT free water - rain actually washes the spores "
        "off. Risk peaks in warm, humid, rain-free weather."
    ),
    "negative": (
        "This is a dry-weather pest. Hot, dry, dusty conditions cause population explosions, "
        "while rain and high humidity suppress it."
    ),
    "vector": (
        "This disease is carried by an insect. The risk shown tracks weather suitable for the "
        "VECTOR's activity rather than for the pathogen itself."
    ),
}


def _best_spray_window(daily_forecast: List[Dict[str, Any]], response: str) -> Optional[Dict[str, Any]]:
    """Pick the driest, calmest upcoming day - rain within hours of spraying wastes the product."""
    candidates = []
    for day in daily_forecast:
        rain = float(day.get("rain_total_mm") or 0.0)
        wind = float(day.get("wind_avg_ms") or 0.0)
        pop = float(day.get("max_pop") or 0.0)
        # Lower is better: rain washes off the spray, wind causes drift.
        penalty = rain * 2.0 + pop * 5.0 + max(0.0, wind - 4.0) * 2.0
        candidates.append((penalty, day))

    if not candidates:
        return None
    penalty, best = min(candidates, key=lambda item: item[0])
    return {
        "date": best.get("date"),
        "rain_total_mm": best.get("rain_total_mm"),
        "wind_avg_ms": best.get("wind_avg_ms"),
        "precipitation_probability": best.get("max_pop"),
        "suitability": "good" if penalty < 3 else "fair" if penalty < 10 else "poor",
        "note": (
            "Driest and calmest day in the forecast - best window to spray. "
            "Aim for early morning or late evening."
            if penalty < 10
            else "No clearly dry day in the next 5 days. If you must spray, pick the longest "
                 "gap between showers and use a sticker/spreader adjuvant."
        ),
    }


def _advice(
    risk_level: str,
    response: str,
    peak: Optional[Dict[str, Any]],
    spray_window: Optional[Dict[str, Any]],
    entry: Dict[str, Any],
) -> List[str]:
    """Plain-language, actionable guidance derived from the risk assessment."""
    messages: List[str] = []

    if risk_level == "Low":
        messages.append("Weather is currently unfavourable for this disease to spread. Keep scouting weekly.")
    elif risk_level == "Moderate":
        messages.append("Conditions are becoming favourable. Scout every 3-4 days and be ready to spray.")
    elif risk_level == "High":
        messages.append("Weather strongly favours spread. Apply a protectant now, before conditions peak.")
    else:
        messages.append(
            "Weather is close to ideal for this pathogen. Treat immediately and inspect the whole field - "
            "this is how an outbreak starts."
        )

    if response == "positive":
        messages.append("Irrigate at the base in the morning so the canopy dries before nightfall.")
    elif response == "humid_no_water":
        messages.append("Open up the canopy to reduce humidity; overhead watering can actually wash spores off.")
    elif response == "negative":
        messages.append("Keep the crop well irrigated and dust down - drought stress makes the infestation worse.")
    elif response == "vector":
        messages.append("Focus on vector control: sticky traps, reflective mulch and insect netting.")

    if peak and peak["risk_score"] >= 50:
        messages.append(
            f"Highest risk in the forecast is {peak['date']} ({peak['risk_level']}, {peak['risk_score']:.0f}/100). "
            "Complete any protectant spray before that date."
        )

    if spray_window and spray_window.get("date"):
        messages.append(f"Best spray window: {spray_window['date']} - {spray_window['note']}")

    if entry.get("spread_rate") in {"very_high", "high"}:
        messages.append(
            f"{entry.get('disease', 'This disease')} spreads {entry.get('spread_rate', '').replace('_', ' ')} - "
            "do not postpone treatment waiting for better weather."
        )

    return messages
