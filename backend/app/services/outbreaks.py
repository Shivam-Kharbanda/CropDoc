"""Hyperlocal outbreak detection from everyone's scans.

One farmer's photo says what is on *their* leaf. Pooled, geotagged scans show
where a disease is spreading across farms - something no single-photo app can
know. This module:

* groups confident disease reports of the same disease that lie within
  ``EPS_KM`` of each other (single-linkage clustering on a spatial grid,
  equivalent to DBSCAN with ``min_samples = 1``);
* scores the pressure on a given farm from nearby reports, weighted by
  distance, recency and severity, and blends in the live weather risk.

Privacy: exact coordinates never leave the server. Cluster centres are snapped
to a ~2 km grid, a cluster's circle is never drawn smaller than 3 km, and
alerts give distances rounded to whole kilometres.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

EARTH_RADIUS_KM = 6371.0088
EPS_KM = 5.0
SNAP_DEGREES = 0.02
MIN_DISPLAY_RADIUS_KM = 3.0
#: An "outbreak" needs reports from this many different farms; below it the cluster is an isolated report.
OUTBREAK_MIN_FARMS = 2
SEVERITY_WEIGHT = {"Mild": 0.6, "Moderate": 1.0, "Severe": 1.4}
RECENCY_HALF_LIFE_DAYS = 5.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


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


def valid_coordinates(lat: Any, lon: Any) -> bool:
    return (
        isinstance(lat, (int, float))
        and isinstance(lon, (int, float))
        and not isinstance(lat, bool)
        and not isinstance(lon, bool)
        and math.isfinite(lat)
        and math.isfinite(lon)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
        and not (lat == 0 and lon == 0)  # "null island" = a missing GPS fix, not a farm
    )


def is_reportable(scan: Dict[str, Any]) -> bool:
    """Only trustworthy disease diagnoses may raise an alarm for other farmers."""
    if scan.get("is_healthy") or not scan.get("class_name"):
        return False
    if not valid_coordinates(scan.get("latitude"), scan.get("longitude")):
        return False
    if _as_datetime(scan.get("created_at")) is None:
        return False
    verdict = scan.get("trust_verdict")
    if verdict is None:  # scans made before the trust layer existed
        return not scan.get("low_confidence")
    return verdict == "confident" and not scan.get("low_confidence")


def _snap(value: float) -> float:
    return round(round(value / SNAP_DEGREES) * SNAP_DEGREES, 4)


def _components(points: Sequence[Tuple[float, float]], eps_km: float) -> List[List[int]]:
    """Connected components where neighbours are within ``eps_km`` (grid-accelerated)."""
    parent = list(range(len(points)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cell_deg = eps_km / 111.0
    # One longitude scale for all points (that of the most poleward one), so any pair within
    # eps_km is at most one cell apart. A per-point scale shifts cells with latitude and can
    # put true neighbours two cells apart, where they are never compared.
    lon_scale = max(0.05, min((math.cos(math.radians(lat)) for lat, _ in points), default=1.0))
    grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
    for index, (lat, lon) in enumerate(points):
        grid[(math.floor(lat / cell_deg), math.floor(lon * lon_scale / cell_deg))].append(index)

    for (gy, gx), members in grid.items():
        neighbours = [j for dy in (-1, 0, 1) for dx in (-1, 0, 1) for j in grid.get((gy + dy, gx + dx), ())]
        for i in members:
            for j in neighbours:
                if j > i and haversine_km(*points[i], *points[j]) <= eps_km:
                    ri, rj = find(i), find(j)
                    if ri != rj:
                        parent[rj] = ri

    groups: Dict[int, List[int]] = defaultdict(list)
    for index in range(len(points)):
        groups[find(index)].append(index)
    return list(groups.values())


def build_clusters(
    scans: Sequence[Dict[str, Any]],
    now: Optional[datetime] = None,
    eps_km: float = EPS_KM,
) -> List[Dict[str, Any]]:
    """Group reports of the same disease into hotspots, largest first."""
    now = now or datetime.now(timezone.utc)
    by_class: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for scan in scans:
        if is_reportable(scan):
            by_class[scan["class_name"]].append(scan)

    clusters: List[Dict[str, Any]] = []
    for class_name, reports in by_class.items():
        points = [(float(r["latitude"]), float(r["longitude"])) for r in reports]
        for members in _components(points, eps_km):
            group = [reports[i] for i in members]
            lat = sum(points[i][0] for i in members) / len(members)
            lon = sum(points[i][1] for i in members) / len(members)
            spread = max(haversine_km(lat, lon, *points[i]) for i in members)
            times = [_as_datetime(r["created_at"]) for r in group]
            farms = len({r.get("user_id") for r in group})
            week = sum(1 for t in times if t >= now - timedelta(days=7))
            previous = sum(1 for t in times if now - timedelta(days=14) <= t < now - timedelta(days=7))
            severities = defaultdict(int)
            for r in group:
                if r.get("severity_level"):
                    severities[r["severity_level"]] += 1
            first = group[0]
            clusters.append(
                {
                    "class_name": class_name,
                    "label": first.get("label") or class_name,
                    "crop": first.get("crop"),
                    "disease": first.get("disease"),
                    "pathogen_type": first.get("pathogen_type"),
                    "lat": _snap(lat),
                    "lon": _snap(lon),
                    "radius_km": round(max(MIN_DISPLAY_RADIUS_KM, spread + 1.0), 1),
                    "reports": len(group),
                    "farms": farms,
                    "status": "outbreak" if farms >= OUTBREAK_MIN_FARMS else "isolated",
                    "reports_last_7_days": week,
                    "reports_previous_7_days": previous,
                    "trend": "rising" if week > previous else "falling" if week < previous else "steady",
                    "severity": dict(severities),
                    "first_seen": min(times).isoformat(),
                    "last_seen": max(times).isoformat(),
                }
            )
    clusters.sort(key=lambda c: (c["status"] != "outbreak", -c["farms"], -c["reports"]))
    return clusters


def nearby_alerts(
    scans: Sequence[Dict[str, Any]],
    lat: float,
    lon: float,
    radius_km: float,
    now: Optional[datetime] = None,
    exclude_user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Diseases reported by *other* farms around a point, with an outbreak-pressure score (0-100)."""
    now = now or datetime.now(timezone.utc)
    grouped: Dict[str, List[Tuple[Dict[str, Any], float]]] = defaultdict(list)
    for scan in scans:
        if not is_reportable(scan):
            continue
        if exclude_user_id and scan.get("user_id") == exclude_user_id:
            continue
        distance = haversine_km(lat, lon, float(scan["latitude"]), float(scan["longitude"]))
        if distance <= radius_km:
            grouped[scan["class_name"]].append((scan, distance))

    alerts: List[Dict[str, Any]] = []
    for class_name, items in grouped.items():
        pressure_mass = 0.0
        for scan, distance in items:
            age_days = max(0.0, (now - _as_datetime(scan["created_at"])).total_seconds() / 86400)
            recency = 0.5 ** (age_days / RECENCY_HALF_LIFE_DAYS)
            proximity = math.exp(-distance / max(1.0, radius_km / 3.0))
            pressure_mass += SEVERITY_WEIGHT.get(scan.get("severity_level"), 1.0) * recency * proximity
        score = round(100.0 * (1.0 - math.exp(-pressure_mass / 4.0)), 1)
        first = items[0][0]
        times = [_as_datetime(s["created_at"]) for s, _ in items]
        nearest = min(d for _, d in items)
        alerts.append(
            {
                "class_name": class_name,
                "label": first.get("label") or class_name,
                "crop": first.get("crop"),
                "disease": first.get("disease"),
                "pathogen_type": first.get("pathogen_type"),
                "reports": len(items),
                "farms": len({s.get("user_id") for s, _ in items}),
                "nearest_km": max(1, round(nearest)),
                "last_seen": max(times).isoformat(),
                "reports_last_7_days": sum(1 for t in times if t >= now - timedelta(days=7)),
                "outbreak_score": score,
            }
        )
    alerts.sort(key=lambda a: -a["outbreak_score"])
    return alerts


def combine_with_weather(outbreak_score: float, weather_score: Optional[float]) -> float:
    """Nearby cases supply the spores; the weather decides whether they infect.

    Without weather data the outbreak score stands alone.
    """
    if weather_score is None:
        return round(outbreak_score, 1)
    return round(0.6 * outbreak_score + 0.4 * max(0.0, min(100.0, weather_score)), 1)
