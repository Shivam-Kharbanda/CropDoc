"""Spray calculator, "is it worth spraying?" check and harvest-safety lock.

Turns the per-litre doses in the knowledge base into what a farmer actually
measures - grams per knapsack tank and the total for the field - prices the
programme, compares that with the crop it is likely to save, and refuses any
spray date that would break a product's pre-harvest interval (PHI).

Every number here is an estimate from stated assumptions; the response lists
those assumptions so the farmer (and the examiner) can see how it was reached.
"""

from __future__ import annotations

import math
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

#: Area units farmers in Punjab use. 1 killa = 1 acre; 8 kanal = 1 acre.
AREA_TO_ACRES = {"acre": 1.0, "hectare": 2.47105, "kanal": 0.125}

#: Share of the maximum yield loss expected at each severity if left untreated.
SEVERITY_LOSS_FACTOR = {"Healthy": 0.0, "Mild": 0.3, "Moderate": 0.6, "Severe": 1.0}
#: Fraction of the expected loss a correctly timed programme prevents.
EFFICACY = {"curable": 0.7, "vector_only": 0.3}
#: Used when no live weather risk is available.
DEFAULT_WEATHER_FACTOR = 0.75

WORTH_IT_RATIO = 2.0
BREAK_EVEN_RATIO = 1.0

_NUMBER = r"(\d+(?:\.\d+)?)"
_PART = re.compile(
    rf"^\s*{_NUMBER}(?:\s*[-–]\s*{_NUMBER})?\s*(g|ml)\b\s*([A-Za-z][\w ]*?)?\s*$",
    re.IGNORECASE,
)
_PER_LITRE = re.compile(r"\s*(?:/\s*L\b|per\s+litre\b)\s*([a-z ()]*)$", re.IGNORECASE)


def parse_dose(dose: Optional[str]) -> Optional[Dict[str, Any]]:
    """``"2.5 g/L"`` -> ``{"amount": 2.5, "unit": "g", ...}``; None when not per-litre.

    Handles ranges (``2-3 ml/L`` uses the midpoint and keeps the range) and
    mixtures sharing one per-litre basis (``10 g CuSO4 + 10 g lime/L``).
    Anything else (``As per label``, ``g/kg seed``, ``kg/ha``) returns None so
    the UI tells the farmer to follow the label instead of inventing a number.
    """
    if not dose or not isinstance(dose, str):
        return None
    # Only the first alternative counts: "2 g/L foliar; 50 kg/ha soil", "0.5 ml/L or 5 ml per tree".
    first = re.split(r";|\bor\b", dose)[0].strip()
    if re.search(r"paste|wound|drench|dip", first, re.IGNORECASE):
        return None  # applied by hand, not sprayed from a tank
    parts = first.split("+")
    # Either every part carries its own basis ("5 g/L + 2 ml/L wetting agent")
    # or the parts share one at the end ("10 g CuSO4 + 10 g lime/L").
    if len(parts) > 1 and all(_PER_LITRE.search(part) for part in parts):
        pieces = []
        for part in parts:
            basis = _PER_LITRE.search(part)
            pieces.append((part[: basis.start()], basis.group(1).strip() or None))
    else:
        basis = _PER_LITRE.search(first)
        if not basis:
            return None
        pieces = [(raw, None) for raw in first[: basis.start()].split("+")]

    components = []
    for raw, trailing in pieces:
        match = _PART.match(raw)
        if not match:
            return None
        low, high, unit, what = match.groups()
        low_f = float(low)
        high_f = float(high) if high else low_f
        if high_f < low_f or high_f <= 0:
            return None
        components.append(
            {
                "amount": round((low_f + high_f) / 2, 4),
                "min": low_f,
                "max": high_f,
                "unit": unit.lower(),
                "what": (what or "").strip() or trailing,
            }
        )
    if not components:
        return None
    return {"components": components, "text": dose}


def parse_max_yield_loss(text: Optional[str]) -> Optional[float]:
    """Largest percentage in a free-text yield-loss note (``"10-30 %"`` -> 30)."""
    if not text or not isinstance(text, str):
        return None
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text)]
    numbers = [n for n in numbers if 0 <= n <= 100]
    return max(numbers) if numbers else None


def _display_quantity(value: float, unit: str) -> Tuple[float, str]:
    """Grams/millilitres, switching to kg/L from 1000 upwards."""
    if value >= 1000:
        return round(value / 1000, 2), "kg" if unit == "g" else "L"
    return round(value, 1), unit


def _product_quantities(product: Dict[str, Any], water_litres: float, tank_litres: float) -> Dict[str, Any]:
    parsed = parse_dose(product.get("dose"))
    result: Dict[str, Any] = {
        "name": product.get("name"),
        "active_ingredient": product.get("active_ingredient"),
        "dose": product.get("dose"),
        "phi_days": product.get("phi_days"),
        "interval_days": product.get("interval_days"),
        "measurable": parsed is not None,
    }
    if parsed is None:
        result["note"] = "Dose is not given per litre of water - measure exactly as the product label says."
        return result
    components = []
    for component in parsed["components"]:
        per_tank = component["amount"] * tank_litres
        total = component["amount"] * water_litres
        total_value, total_unit = _display_quantity(total, component["unit"])
        components.append(
            {
                "what": component["what"],
                "unit": component["unit"],
                "per_litre": component["amount"],
                "per_litre_range": [component["min"], component["max"]],
                "per_tank": round(per_tank, 1),
                "total_base": round(total, 2),
                "total": total_value,
                "total_unit": total_unit,
                # Prices are quoted per kg (powders) or per litre (liquids).
                "price_unit": "kg" if component["unit"] == "g" else "L",
            }
        )
    result["components"] = components
    return result


def _round_cost(quantities: Dict[str, Any], price: Optional[float]) -> Optional[float]:
    """Cost of one round of this product at ``price`` per kg (powder) or per litre (liquid).

    For mixtures in one unit (Bordeaux: copper sulphate + lime) the price is taken
    per kg of the combined ingredients; when an adjuvant in another unit is added
    (a wetting agent), only the main ingredient is priced.
    """
    if price is None or not quantities.get("measurable"):
        return None
    components = quantities["components"]
    main_unit = components[0]["unit"]
    same_unit = [c for c in components if c["unit"] == main_unit]
    priced = same_unit if len(same_unit) == len(components) else components[:1]
    return round(sum(c["total_base"] for c in priced) / 1000.0 * price, 2)


def build_spray_plan(
    recommendation: Dict[str, Any],
    knowledge_entry: Optional[Dict[str, Any]],
    *,
    area: float,
    area_unit: str = "acre",
    tank_litres: float = 15.0,
    water_l_per_acre: float = 200.0,
    prices: Optional[Dict[str, float]] = None,
    crop_value_per_acre: Optional[float] = None,
    application_cost_per_acre: float = 0.0,
    harvest_date: Optional[date] = None,
    start_date: Optional[date] = None,
    risk_score: Optional[float] = None,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """The complete calculator response for one diagnosis."""
    today = today or date.today()
    start = start_date or today
    prices = {k: float(v) for k, v in (prices or {}).items() if v is not None and float(v) >= 0}

    acres = area * AREA_TO_ACRES[area_unit]
    water = acres * water_l_per_acre
    tanks = max(1, math.ceil(water / tank_litres - 1e-9))

    chemicals = list(recommendation.get("chemical_treatments") or [])
    organics = list(recommendation.get("organic_treatments") or [])
    schedule = recommendation.get("spray_schedule") or {}
    curable = recommendation.get("curable", True)
    healthy = bool(recommendation.get("is_healthy")) or recommendation.get("severity_level") == "Healthy"

    chem_q = [_product_quantities(p, water, tank_litres) for p in chemicals]
    org_q = [_product_quantities(p, water, tank_litres) for p in organics]
    for q in chem_q + org_q:
        q["round_cost"] = _round_cost(q, prices.get(q["name"]))

    # ---- harvest-safety lock --------------------------------------------------------
    days_to_harvest = (harvest_date - today).days if harvest_date else None
    for q in chem_q:
        phi = q.get("phi_days")
        if harvest_date and isinstance(phi, (int, float)):
            last_safe = harvest_date - timedelta(days=int(phi))
            q["last_safe_spray_date"] = last_safe.isoformat()
            q["harvest_safe"] = last_safe >= start
        else:
            q["last_safe_spray_date"] = None
            q["harvest_safe"] = None if harvest_date else True

    # ---- calendar: rotate products, skip any round that breaks a PHI -----------------
    rounds: List[Dict[str, Any]] = []
    required = bool(schedule.get("required")) and bool(chem_q) and not healthy
    blocked_rounds = 0
    if required:
        interval = int(schedule.get("interval_days") or 10)
        planned = int(schedule.get("planned_rounds") or 3)
        for index in range(planned):
            when = start + timedelta(days=index * interval)
            preferred = chem_q[index % len(chem_q)]
            choice = preferred
            swapped = False
            if harvest_date:
                safe = [
                    q for q in chem_q
                    if isinstance(q.get("phi_days"), (int, float)) and when + timedelta(days=int(q["phi_days"])) <= harvest_date
                ]
                if choice not in safe:
                    # Prefer another product that is still legal on this date.
                    choice = safe[0] if safe else None
                    swapped = choice is not None
            if choice is None:
                blocked_rounds += 1
                rounds.append(
                    {
                        "round": index + 1,
                        "date": when.isoformat(),
                        "product": None,
                        "blocked": True,
                        "note": "No listed chemical can be sprayed this close to harvest (pre-harvest interval).",
                    }
                )
                continue
            rounds.append(
                {
                    "round": index + 1,
                    "date": when.isoformat(),
                    "product": choice["name"],
                    "active_ingredient": choice.get("active_ingredient"),
                    "blocked": False,
                    "swapped_for_harvest": swapped,
                    "cost": choice.get("round_cost"),
                    "safe_to_harvest_from": (
                        (when + timedelta(days=int(choice["phi_days"]))).isoformat()
                        if isinstance(choice.get("phi_days"), (int, float))
                        else None
                    ),
                }
            )

    active_rounds = [r for r in rounds if not r["blocked"]]
    priced = [r for r in active_rounds if r.get("cost") is not None]
    missing_prices = sorted({r["product"] for r in active_rounds if r.get("cost") is None})
    application_total = round(application_cost_per_acre * acres * len(active_rounds), 2)
    product_total = round(sum(r["cost"] for r in priced), 2)
    total_cost = round(product_total + application_total, 2)

    harvest_warnings: List[str] = []
    if harvest_date:
        if days_to_harvest is not None and days_to_harvest < 0:
            harvest_warnings.append("The harvest date is in the past.")
        unsafe = [q["name"] for q in chem_q if q.get("harvest_safe") is False]
        if unsafe:
            harvest_warnings.append(
                "Too close to harvest for: " + ", ".join(unsafe) + ". Residues would exceed the safe limit."
            )
        if blocked_rounds:
            harvest_warnings.append(
                f"{blocked_rounds} planned round(s) dropped because no chemical clears its PHI before harvest - "
                "use the organic options or harvest first."
            )

    # ---- economics ------------------------------------------------------------------
    economics = _economics(
        recommendation,
        knowledge_entry,
        acres=acres,
        crop_value_per_acre=crop_value_per_acre,
        total_cost=total_cost,
        cost_complete=not missing_prices,
        has_rounds=bool(active_rounds),
        risk_score=risk_score,
        healthy=healthy,
        curable=curable,
    )

    if blocked_rounds and active_rounds and economics.get("verdict") not in {"need_inputs", "unknown"}:
        economics["detail"] += (
            f" Only {len(active_rounds)} of {len(rounds)} planned rounds fit before harvest, so protection "
            "may be weaker than estimated."
        )

    return {
        "class_name": recommendation.get("class_name"),
        "crop": recommendation.get("crop"),
        "disease": recommendation.get("disease"),
        "severity_level": recommendation.get("severity_level"),
        "area": area,
        "area_unit": area_unit,
        "area_acres": round(acres, 3),
        "tank_litres": tank_litres,
        "water_l_per_acre": water_l_per_acre,
        "water_litres": round(water, 1),
        "tanks": tanks,
        "spray_required": required,
        "chemical_products": chem_q,
        "organic_products": org_q,
        "rounds": rounds,
        "cost": {
            "products": product_total,
            "application": application_total,
            "total": total_cost,
            "complete": not missing_prices,
            "missing_prices": missing_prices,
            "currency": "INR",
        },
        "harvest": {
            "date": harvest_date.isoformat() if harvest_date else None,
            "days_to_harvest": days_to_harvest,
            "warnings": harvest_warnings,
        },
        "economics": economics,
        "safety_note": (
            "Quantities are calculated from the doses in the knowledge base. Always check the product "
            "label - if it differs, the label wins."
        ),
    }


def _economics(
    recommendation: Dict[str, Any],
    entry: Optional[Dict[str, Any]],
    *,
    acres: float,
    crop_value_per_acre: Optional[float],
    total_cost: float,
    cost_complete: bool,
    has_rounds: bool,
    risk_score: Optional[float],
    healthy: bool,
    curable: bool,
) -> Dict[str, Any]:
    severity = recommendation.get("severity_level") or "Moderate"
    max_loss = parse_max_yield_loss((entry or {}).get("yield_loss_pct"))
    weather_factor = (
        0.5 + 0.5 * max(0.0, min(100.0, float(risk_score))) / 100.0 if risk_score is not None else DEFAULT_WEATHER_FACTOR
    )
    efficacy = EFFICACY["curable"] if curable else EFFICACY["vector_only"]
    assumptions = [
        f"Untreated loss at {severity} severity = {int(SEVERITY_LOSS_FACTOR.get(severity, 0.6) * 100)}% of the worst-case loss"
        + (f" ({max_loss:g}%)" if max_loss is not None else ""),
        (
            f"Weather factor {weather_factor:.2f} from the live spread-risk score"
            if risk_score is not None
            else f"Weather factor {weather_factor:.2f} (no live weather - add a location for a better estimate)"
        ),
        f"A correctly timed programme prevents about {int(efficacy * 100)}% of that loss"
        + ("" if curable else " (viral disease: sprays only slow the insect vector)"),
    ]
    base = {"assumptions": assumptions, "weather_factor": round(weather_factor, 3), "efficacy": efficacy}

    if healthy:
        return {**base, "verdict": "no_spray", "headline": "No spray needed",
                "detail": "The leaf is healthy - spending on chemicals now only adds cost and residue."}
    if not has_rounds:
        return {**base, "verdict": "no_chemical",
                "headline": "No chemical round fits",
                "detail": "Use the organic options or harvest first."}
    if crop_value_per_acre is None or crop_value_per_acre <= 0:
        return {**base, "verdict": "need_inputs", "headline": "Add your expected crop value",
                "detail": "Enter what one acre of this crop is worth to you to see whether spraying pays off."}
    if max_loss is None:
        return {**base, "verdict": "unknown", "headline": "Cannot estimate",
                "detail": "The knowledge base has no yield-loss figure for this disease."}

    loss_fraction = max_loss / 100.0 * SEVERITY_LOSS_FACTOR.get(severity, 0.6) * weather_factor
    expected_loss = crop_value_per_acre * acres * loss_fraction
    saved = expected_loss * efficacy
    result = {
        **base,
        "expected_loss_without_spray": round(expected_loss, 0),
        "value_saved": round(saved, 0),
        "programme_cost": total_cost,
        "cost_complete": cost_complete,
    }
    if not cost_complete or total_cost <= 0:
        return {**result, "verdict": "need_inputs", "ratio": None, "headline": "Add product prices",
                "detail": f"Spraying could save about INR {saved:,.0f}. Enter the price of each product to compare it with the cost."}

    ratio = saved / total_cost
    result["ratio"] = round(ratio, 2)
    result["net_benefit"] = round(saved - total_cost, 0)
    if ratio >= WORTH_IT_RATIO:
        verdict, headline = "spray", "Worth spraying"
        detail = f"Every INR 1 spent should save about INR {ratio:.1f} of crop."
    elif ratio >= BREAK_EVEN_RATIO:
        verdict, headline = "marginal", "Borderline"
        detail = (
            f"Saves only about INR {ratio:.1f} per INR 1. Consider the organic options, spot-treating the "
            "affected patch, or waiting for a rescan."
        )
    else:
        verdict, headline = "not_worth", "Spraying costs more than it saves"
        detail = (
            f"Expected saving (INR {saved:,.0f}) is below the cost (INR {total_cost:,.0f}). Remove affected "
            "leaves, use cheaper organic controls and rescan in a week."
        )
    if severity == "Mild" and risk_score is not None and risk_score < 25 and verdict == "spray":
        detail += " Weather risk is low, so an organic protectant first is a reasonable, cheaper start."
    return {**result, "verdict": verdict, "headline": headline, "detail": detail}
