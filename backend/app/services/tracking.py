"""Treatment tracking: is the farmer's spray actually working?

A field (plot) collects repeat scans of the same crop plus a log of the
sprays applied. Comparing the damaged-leaf percentage before and after the
last spray answers the question a single photo never can.

Agronomic note built into the verdicts: existing lesions do not heal, so after
an effective spray the damaged area usually *stops growing* rather than
shrinking. "Stable after treatment" is therefore reported as containment, and
only a clear rise is treated as failure.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

#: Below this damaged-leaf percentage a leaf counts as healthy (same band as the severity model).
HEALTHY_PCT = 2.0
#: A change must exceed max(ABS, REL * baseline) percentage points to count as real.
MIN_CHANGE_ABS_PP = 2.0
MIN_CHANGE_REL = 0.25
#: Days a spray needs before its effect is visible / when to rescan.
MIN_DAYS_TO_JUDGE = 4
RESCAN_AFTER_DAYS = 7


def _as_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def _as_date(value: Any) -> Optional[date]:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _fmt(day: date) -> str:
    """Human date for messages, e.g. 4 Dec 2026."""
    return f"{day.day} {day.strftime('%b %Y')}"


def _exclusion_reason(scan: Dict[str, Any]) -> Optional[str]:
    if not isinstance(scan.get("severity_percentage"), (int, float)):
        return "No severity measurement"
    if scan.get("low_confidence"):
        return "Low-confidence diagnosis"
    if scan.get("trust_verdict") == "unknown":
        return "Model did not recognise the photo"
    return None


def _point(scan: Dict[str, Any], local_tz: timezone) -> Dict[str, Any]:
    created = _as_datetime(scan.get("created_at"))
    return {
        "id": scan.get("id"),
        "created_at": created.isoformat() if created else None,
        "local_date": created.astimezone(local_tz).date().isoformat() if created else None,
        "severity_percentage": scan.get("severity_percentage"),
        "severity_level": scan.get("severity_level"),
        "class_name": scan.get("class_name"),
        "label": scan.get("label"),
        "disease": scan.get("disease"),
        "is_healthy": bool(scan.get("is_healthy")),
        "excluded_reason": _exclusion_reason(scan),
    }


def analyse_trend(
    scans: Sequence[Dict[str, Any]],
    treatments: Sequence[Dict[str, Any]],
    today: Optional[date] = None,
    utc_offset_minutes: int = 0,
) -> Dict[str, Any]:
    """Compare the field's damage before and after the latest spray.

    ``scans`` are stored prediction records of one field; ``treatments`` are
    the field's spray log entries (``date`` as ISO ``YYYY-MM-DD``).
    """
    local_tz = timezone(timedelta(minutes=utc_offset_minutes))
    today = today or datetime.now(local_tz).date()

    points = sorted(
        (_point(scan, local_tz) for scan in scans if _as_datetime(scan.get("created_at"))),
        key=lambda p: p["created_at"],
    )
    usable = [p for p in points if p["excluded_reason"] is None]

    sprays = sorted(
        (t for t in treatments if _as_date(t.get("date"))),
        key=lambda t: (_as_date(t["date"]), str(t.get("created_at") or "")),
    )
    last_spray = sprays[-1] if sprays else None
    spray_day = _as_date(last_spray["date"]) if last_spray else None
    days_since_spray = (today - spray_day).days if spray_day else None

    diseases_seen: List[str] = []
    for p in usable:
        if not p["is_healthy"] and p["label"] and p["label"] not in diseases_seen:
            diseases_seen.append(p["label"])

    base: Dict[str, Any] = {
        "points": points,
        "usable_points": len(usable),
        "treatments": list(sprays),
        "last_treatment": last_spray,
        "days_since_treatment": days_since_spray,
        "diseases_seen": diseases_seen,
        "diagnosis_changed": len(diseases_seen) > 1,
        "baseline": None,
        "latest": None,
        "change_pp": None,
        "next_rescan_date": None,
        "advice": [],
    }

    if not usable:
        return {
            **base,
            "status": "no_data",
            "headline": "No usable scans yet",
            "detail": (
                "Scan a leaf from this field to start tracking it."
                if not points
                else "None of this field's scans has a reliable severity reading yet - retake a clear photo."
            ),
        }

    if spray_day:
        before = [p for p in usable if p["local_date"] <= spray_day.isoformat()]
        after = [p for p in usable if p["local_date"] > spray_day.isoformat()]
        baseline = before[-1] if before else None
    else:
        before, after = usable, []
        baseline = usable[0]
    latest = usable[-1]
    base["latest"] = latest
    base["baseline"] = baseline

    if spray_day and not after:
        rescan = max(spray_day + timedelta(days=RESCAN_AFTER_DAYS), today)
        return {
            **base,
            "status": "awaiting_rescan",
            "headline": "Rescan to see whether the spray worked",
            "detail": (
                f"Last spray: {last_spray.get('product') or 'treatment'} on {_fmt(spray_day)}. "
                f"Photograph the same plants on or after {_fmt(rescan)}."
            ),
            "next_rescan_date": rescan.isoformat(),
            "advice": [
                "Photograph the same plants (and if possible the same leaves) each time so the readings are comparable.",
            ]
            + ([] if baseline else ["No scan was taken before this spray, so there is no 'before' reading - the next scans will be compared with each other."]),
        }

    if spray_day and baseline is None:
        # Sprayed before any scan: judge the post-spray scans against each other.
        baseline = after[0]
        base["baseline"] = baseline

    if baseline["id"] == latest["id"]:
        return {
            **base,
            "status": "single_scan",
            "headline": "One reading so far",
            "detail": f"Rescan in about {RESCAN_AFTER_DAYS} days to see the trend.",
            "next_rescan_date": (today + timedelta(days=RESCAN_AFTER_DAYS)).isoformat(),
            "advice": ["Log each spray here so the next scan can be compared with the one before it."],
        }

    start = float(baseline["severity_percentage"])
    end = float(latest["severity_percentage"])
    change = round(end - start, 2)
    threshold = max(MIN_CHANGE_ABS_PP, MIN_CHANGE_REL * start)
    base["change_pp"] = change

    judged_days = None
    if spray_day:
        latest_day = date.fromisoformat(latest["local_date"])
        judged_days = (latest_day - spray_day).days
    if spray_day and judged_days is not None and judged_days < MIN_DAYS_TO_JUDGE:
        rescan = spray_day + timedelta(days=RESCAN_AFTER_DAYS)
        early_advice = [f"Rescan on or after {_fmt(max(rescan, today))}."]
        if change >= threshold:
            early_advice.insert(
                0,
                "Damage is still rising. Tissue infected before the spray keeps showing symptoms for a few "
                "days, so this is not yet proof of failure - but do not skip the next round.",
            )
        return {
            **base,
            "status": "too_early",
            "headline": "Too early to judge the spray",
            "detail": (
                f"The latest scan was only {judged_days} day(s) after spraying; most products need "
                f"{MIN_DAYS_TO_JUDGE}-{RESCAN_AFTER_DAYS} days to show an effect."
            ),
            "next_rescan_date": max(rescan, today).isoformat(),
            "advice": early_advice,
        }

    advice: List[str] = []
    if base["diagnosis_changed"]:
        advice.append(
            "Different diseases were detected in this field (" + ", ".join(diseases_seen) + "). "
            "Confirm the diagnosis before the next spray - a product for the wrong disease will not work."
        )

    treated = spray_day is not None
    if (latest["is_healthy"] or end < HEALTHY_PCT) and start >= HEALTHY_PCT:
        status, headline = "recovered", "Recovered"
        detail = f"Damage fell from {start:.1f}% to {end:.1f}% - the leaves now read as healthy."
        advice.append("Stop curative sprays; keep preventive practices and scout weekly.")
    elif change <= -threshold:
        status, headline = "improving", "Improving"
        detail = f"Damaged leaf area fell from {start:.1f}% to {end:.1f}% ({change:+.1f} points)."
        advice.append(
            "The treatment is working - finish the planned spray rounds rather than stopping early."
            if treated
            else "Damage is falling. Keep monitoring."
        )
    elif change >= threshold:
        status = "worsening"
        detail = f"Damaged leaf area rose from {start:.1f}% to {end:.1f}% ({change:+.1f} points)."
        if treated:
            headline = "Treatment is not working"
            advice.extend(
                [
                    "Switch to a product with a DIFFERENT active ingredient - the pathogen may be resistant to the last one.",
                    "Check spray coverage (both leaf surfaces) and whether rain washed it off within 6 hours.",
                    "Confirm the diagnosis with your nearest Krishi Vigyan Kendra if the next scan is worse again.",
                ]
            )
        else:
            headline = "Spreading - no treatment logged"
            advice.append("Start the recommended treatment now and log it here so its effect can be checked.")
    else:
        status = "stable"
        if treated:
            headline = "Contained"
            detail = (
                f"Damage is holding at about {end:.1f}% ({change:+.1f} points). Old spots stay visible "
                "even when a spray works - what matters is that they are not spreading."
            )
            advice.append("Continue the spray schedule and check that NEW leaves stay clean.")
        else:
            headline = "Stable"
            detail = f"Damage is holding at about {end:.1f}% ({change:+.1f} points)."
            advice.append("Keep scouting - weather can quickly change this.")

    advice.append("Photograph the same plants each time; different leaves give different readings.")
    latest_day = date.fromisoformat(latest["local_date"])
    rescan = max(latest_day + timedelta(days=RESCAN_AFTER_DAYS), today)
    return {
        **base,
        "status": status,
        "headline": headline,
        "detail": detail,
        "advice": advice,
        "next_rescan_date": None if status == "recovered" else rescan.isoformat(),
    }
