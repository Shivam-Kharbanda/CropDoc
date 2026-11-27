"""Domain-level data access.

Aggregation for the dashboard is done in Python over a bounded fetch rather
than with a MongoDB aggregation pipeline.  That keeps a single, testable code
path shared by both storage backends; at this project's data scale (thousands
of scans per user) the difference is immaterial, and ``DASHBOARD_SCAN_LIMIT``
bounds the memory used.
"""

from __future__ import annotations

import re
import uuid
from collections import Counter
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from .mongo import Database

#: Upper bound on the number of scans pulled into memory for dashboard stats.
DASHBOARD_SCAN_LIMIT = 5000


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


def _as_datetime(value: Any) -> Optional[datetime]:
    """Documents may carry datetimes (Mongo) or ISO strings (JSON round-trip)."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------------------
class UserRepository:
    def __init__(self, database: Database) -> None:
        self.collection = database.users

    async def create(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        farm_location: Optional[str] = None,
        preferred_crops: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        document = {
            "id": new_id(),
            "email": email.lower().strip(),
            "password_hash": password_hash,
            "full_name": full_name.strip(),
            "farm_location": farm_location,
            "preferred_crops": preferred_crops or [],
            "created_at": utc_now(),
            "last_login_at": None,
            "is_active": True,
            # Embedded in every JWT; bumping it revokes all previously issued tokens.
            "token_version": 0,
        }
        await self.collection.insert_one(document)
        return document

    async def get_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one({"email": email.lower().strip()})

    async def get_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one({"id": user_id})

    async def touch_login(self, user_id: str) -> None:
        await self.collection.update_one({"id": user_id}, {"last_login_at": utc_now()})

    async def update_profile(self, user_id: str, changes: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Apply only the fields present in ``changes``; an empty location clears it."""
        filtered: Dict[str, Any] = {}
        if changes.get("full_name"):
            filtered["full_name"] = changes["full_name"].strip()
        if "farm_location" in changes:
            filtered["farm_location"] = (changes["farm_location"] or "").strip() or None
        if changes.get("preferred_crops") is not None:
            filtered["preferred_crops"] = changes["preferred_crops"]
        if filtered:
            await self.collection.update_one({"id": user_id}, filtered)
        return await self.get_by_id(user_id)

    async def set_password(self, user_id: str, password_hash: str, token_version: int) -> None:
        await self.collection.update_one(
            {"id": user_id},
            {
                "password_hash": password_hash,
                "token_version": token_version,
                "password_changed_at": utc_now(),
            },
        )

    async def count(self) -> int:
        return await self.collection.count({})


# --------------------------------------------------------------------------------------
# Predictions
# --------------------------------------------------------------------------------------
class PredictionRepository:
    def __init__(self, database: Database) -> None:
        self.collection = database.predictions

    async def save(self, record: Dict[str, Any]) -> Dict[str, Any]:
        record.setdefault("id", new_id())
        record.setdefault("created_at", utc_now())
        await self.collection.insert_one(record)
        return record

    async def get(self, prediction_id: str, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        query: Dict[str, Any] = {"id": prediction_id}
        if user_id is not None:
            query["user_id"] = user_id
        return await self.collection.find_one(query)

    async def list_for_user(
        self,
        user_id: str,
        skip: int = 0,
        limit: int = 20,
        crop: Optional[str] = None,
        severity: Optional[str] = None,
        healthy_only: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query = self._history_query(user_id, crop, severity, healthy_only, search)
        return await self.collection.find_many(
            query, sort=[("created_at", -1)], skip=skip, limit=limit
        )

    async def count_for_user(
        self,
        user_id: str,
        crop: Optional[str] = None,
        severity: Optional[str] = None,
        healthy_only: Optional[bool] = None,
        search: Optional[str] = None,
    ) -> int:
        return await self.collection.count(self._history_query(user_id, crop, severity, healthy_only, search))

    @staticmethod
    def _history_query(
        user_id: str,
        crop: Optional[str],
        severity: Optional[str],
        healthy_only: Optional[bool],
        search: Optional[str],
    ) -> Dict[str, Any]:
        """One filter definition for both the page and its total, so they always agree."""
        query: Dict[str, Any] = {"user_id": user_id}
        if crop:
            query["crop"] = crop
        if severity:
            query["severity_level"] = severity
        if healthy_only is not None:
            query["is_healthy"] = healthy_only
        if search and search.strip():
            # Escaped: the search box is literal text, never a user-supplied regex.
            query["label"] = {"$regex": re.escape(search.strip()), "$options": "i"}
        return query

    async def delete(self, prediction_id: str, user_id: str) -> bool:
        return await self.collection.delete_one({"id": prediction_id, "user_id": user_id})

    async def set_plot(self, prediction_id: str, user_id: str, plot_id: Optional[str]) -> bool:
        return await self.collection.update_one({"id": prediction_id, "user_id": user_id}, {"plot_id": plot_id})

    async def recent_reports(self, since: datetime, limit: int = DASHBOARD_SCAN_LIMIT) -> List[Dict[str, Any]]:
        """Recent geotagged disease scans from every farmer (outbreak detection)."""
        return await self.collection.find_many(
            {"created_at": {"$gte": since}, "is_healthy": False, "latitude": {"$ne": None}},
            sort=[("created_at", -1)],
            limit=limit,
        )

    async def review_candidates(self, user_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        return await self.collection.find_many(
            {"user_id": user_id, "needs_review": True}, sort=[("created_at", -1)], limit=limit
        )

    async def delete_all_for_user(self, user_id: str) -> int:
        return await self.collection.delete_many({"user_id": user_id})

    # -- dashboard ---------------------------------------------------------------------
    async def dashboard_stats(self, user_id: str, days: int = 30, utc_offset_minutes: int = 0) -> Dict[str, Any]:
        """Everything the dashboard screen needs, in one pass over the scans.

        ``utc_offset_minutes`` is the viewer's offset (330 for IST), so a scan made
        at 01:00 local time lands on that local day rather than the previous UTC day.
        """
        scans = await self.collection.find_many(
            {"user_id": user_id}, sort=[("created_at", -1)], limit=DASHBOARD_SCAN_LIMIT
        )

        local_tz = timezone(timedelta(minutes=utc_offset_minutes))
        first_day = datetime.now(local_tz).date() - timedelta(days=days - 1)
        window_start = datetime.combine(first_day, time.min, tzinfo=local_tz)
        recent = [s for s in scans if (_as_datetime(s.get("created_at")) or utc_now()) >= window_start]

        total = len(scans)
        healthy = sum(1 for s in scans if s.get("is_healthy"))
        diseased = total - healthy

        disease_counter: Counter = Counter()
        crop_counter: Counter = Counter()
        severity_counter: Counter = Counter()
        pathogen_counter: Counter = Counter()
        confidence_sum = 0.0
        confidence_n = 0
        severity_pct_sum = 0.0
        severity_pct_n = 0

        for scan in scans:
            if not scan.get("is_healthy"):
                disease_counter[scan.get("label", "Unknown")] += 1
                pathogen_counter[scan.get("pathogen_type", "unknown")] += 1
            crop_counter[scan.get("crop", "Unknown")] += 1
            if scan.get("severity_level"):
                severity_counter[scan["severity_level"]] += 1
            if isinstance(scan.get("confidence"), (int, float)):
                confidence_sum += float(scan["confidence"])
                confidence_n += 1
            if isinstance(scan.get("severity_percentage"), (int, float)):
                severity_pct_sum += float(scan["severity_percentage"])
                severity_pct_n += 1

        # Daily scan counts across the window (zero-filled so the chart is continuous).
        by_day: Dict[str, Dict[str, int]] = {
            (first_day + timedelta(days=offset)).isoformat(): {"total": 0, "healthy": 0, "diseased": 0}
            for offset in range(days)
        }
        for scan in recent:
            timestamp = _as_datetime(scan.get("created_at"))
            if timestamp is None:
                continue
            key = timestamp.astimezone(local_tz).date().isoformat()
            if key in by_day:
                by_day[key]["total"] += 1
                if scan.get("is_healthy"):
                    by_day[key]["healthy"] += 1
                else:
                    by_day[key]["diseased"] += 1

        timeline = [{"date": day, **counts} for day, counts in by_day.items()]

        return {
            "total_scans": total,
            "scans_in_window": len(recent),
            "window_days": days,
            "healthy_count": healthy,
            "diseased_count": diseased,
            "healthy_rate": round(healthy / total, 4) if total else 0.0,
            "average_confidence": round(confidence_sum / confidence_n, 4) if confidence_n else 0.0,
            "average_severity_percentage": (
                round(severity_pct_sum / severity_pct_n, 2) if severity_pct_n else 0.0
            ),
            "top_diseases": [
                {"label": label, "count": count} for label, count in disease_counter.most_common(8)
            ],
            "crops": [{"crop": crop, "count": count} for crop, count in crop_counter.most_common()],
            "severity_distribution": [
                {"level": level, "count": severity_counter.get(level, 0)}
                for level in ("Healthy", "Mild", "Moderate", "Severe")
            ],
            "pathogen_distribution": [
                {"pathogen_type": key, "count": value} for key, value in pathogen_counter.most_common()
            ],
            "timeline": timeline,
            "truncated": total >= DASHBOARD_SCAN_LIMIT,
        }


# --------------------------------------------------------------------------------------
# Feedback (farmer confirms / corrects a diagnosis - future retraining data)
# --------------------------------------------------------------------------------------
class FeedbackRepository:
    def __init__(self, database: Database) -> None:
        self.collection = database.feedback

    async def save(
        self,
        prediction_id: str,
        user_id: Optional[str],
        was_correct: bool,
        actual_class: Optional[str] = None,
        comment: Optional[str] = None,
    ) -> Dict[str, Any]:
        changes = {
            "was_correct": was_correct,
            "actual_class": None if was_correct else actual_class,
            "comment": comment,
        }
        if user_id:
            # One answer per farmer per scan, so re-answering cannot inflate the stats.
            existing = await self.collection.find_one({"prediction_id": prediction_id, "user_id": user_id})
            if existing:
                changes["updated_at"] = utc_now()
                await self.collection.update_one({"id": existing["id"]}, changes)
                return {**existing, **changes}

        document = {
            "id": new_id(),
            "prediction_id": prediction_id,
            "user_id": user_id,
            **changes,
            "created_at": utc_now(),
        }
        await self.collection.insert_one(document)
        return document

    async def for_prediction(self, prediction_id: str) -> List[Dict[str, Any]]:
        return await self.collection.find_many({"prediction_id": prediction_id})

    async def for_user_prediction(self, prediction_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one({"prediction_id": prediction_id, "user_id": user_id})

    async def delete_for_user_prediction(self, prediction_id: str, user_id: str) -> int:
        return await self.collection.delete_many({"prediction_id": prediction_id, "user_id": user_id})

    async def accuracy_summary(self) -> Dict[str, Any]:
        """Field-reported accuracy - a genuinely useful metric for the report."""
        entries = await self.collection.find_many({}, limit=DASHBOARD_SCAN_LIMIT)
        total = len(entries)
        correct = sum(1 for entry in entries if entry.get("was_correct"))
        corrections: Counter = Counter(
            entry["actual_class"] for entry in entries
            if not entry.get("was_correct") and entry.get("actual_class")
        )
        return {
            "total_feedback": total,
            "reported_correct": correct,
            "reported_incorrect": total - correct,
            "field_accuracy": round(correct / total, 4) if total else None,
            "most_corrected_to": [
                {"class_name": name, "count": count} for name, count in corrections.most_common(5)
            ],
        }


# --------------------------------------------------------------------------------------
# Plots (fields) - repeat scans + spray log for treatment tracking
# --------------------------------------------------------------------------------------
#: Guard rails so one account cannot grow unbounded documents.
MAX_PLOTS_PER_USER = 50
MAX_TREATMENTS_PER_PLOT = 100
PLOT_SCAN_LIMIT = 500


class PlotRepository:
    def __init__(self, database: Database) -> None:
        self.collection = database.plots
        self.predictions = database.predictions

    async def list_for_user(self, user_id: str) -> List[Dict[str, Any]]:
        return await self.collection.find_many(
            {"user_id": user_id}, sort=[("created_at", -1)], limit=MAX_PLOTS_PER_USER
        )

    async def count_for_user(self, user_id: str) -> int:
        return await self.collection.count({"user_id": user_id})

    async def get(self, plot_id: str, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one({"id": plot_id, "user_id": user_id})

    async def name_taken(self, user_id: str, name: str, exclude_id: Optional[str] = None) -> bool:
        wanted = name.strip().casefold()
        for plot in await self.list_for_user(user_id):
            if plot["id"] != exclude_id and plot.get("name", "").strip().casefold() == wanted:
                return True
        return False

    async def create(self, user_id: str, name: str, crop: Optional[str], notes: Optional[str]) -> Dict[str, Any]:
        document = {
            "id": new_id(),
            "user_id": user_id,
            "name": name.strip(),
            "crop": crop,
            "notes": notes,
            "treatments": [],
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }
        await self.collection.insert_one(document)
        return document

    async def update(self, plot_id: str, user_id: str, changes: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if changes:
            changes = {**changes, "updated_at": utc_now()}
            await self.collection.update_one({"id": plot_id, "user_id": user_id}, changes)
        return await self.get(plot_id, user_id)

    async def delete(self, plot_id: str, user_id: str) -> bool:
        """Remove the field; its scans stay in history, just no longer filed under it."""
        deleted = await self.collection.delete_one({"id": plot_id, "user_id": user_id})
        if deleted:
            await self.predictions.update_many({"user_id": user_id, "plot_id": plot_id}, {"plot_id": None})
        return deleted

    async def scans(self, plot_id: str, user_id: str) -> List[Dict[str, Any]]:
        return await self.predictions.find_many(
            {"user_id": user_id, "plot_id": plot_id}, sort=[("created_at", 1)], limit=PLOT_SCAN_LIMIT
        )

    async def scan_count(self, plot_id: str, user_id: str) -> int:
        return await self.predictions.count({"user_id": user_id, "plot_id": plot_id})

    async def set_treatments(self, plot_id: str, user_id: str, treatments: List[Dict[str, Any]]) -> None:
        await self.collection.update_one(
            {"id": plot_id, "user_id": user_id}, {"treatments": treatments, "updated_at": utc_now()}
        )
