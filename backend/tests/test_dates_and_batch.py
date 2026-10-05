"""Calendar-day bucketing (dashboard, forecast), batch bookkeeping and plan cautions."""

from __future__ import annotations

import asyncio
from datetime import datetime, time, timedelta, timezone

import pytest

from app.db.mongo import database
from app.db.repositories import PredictionRepository, new_id
from app.services.weather import WeatherService, summarise_daily


def _scan_at(user_id: str, created_at: datetime) -> None:
    asyncio.run(
        PredictionRepository(database).save(
            {
                "id": new_id(),
                "user_id": user_id,
                "created_at": created_at,
                "class_name": "Tomato___healthy",
                "label": "Tomato - Healthy",
                "crop": "Tomato",
                "disease": "Healthy",
                "pathogen_type": "none",
                "confidence": 0.97,
                "is_healthy": True,
            }
        )
    )


class TestDashboardDays:
    def test_scan_lands_on_the_viewers_local_day(self, client, registered_user):
        now = datetime.now(timezone.utc)
        if now.hour >= 18:
            pytest.skip("After 18:00 UTC the Indian calendar day is already tomorrow.")
        # 20:00 UTC yesterday is 01:30 today in India (UTC+5:30).
        yesterday_20_utc = datetime.combine(now.date() - timedelta(days=1), time(20, 0), tzinfo=timezone.utc)
        _scan_at(registered_user["user_id"], yesterday_20_utc)

        headers = registered_user["headers"]
        utc = client.get("/api/dashboard", headers=headers, params={"days": 7}).json()
        ist = client.get(
            "/api/dashboard", headers=headers, params={"days": 7, "utc_offset_minutes": 330}
        ).json()

        assert utc["timeline"][-2]["total"] == 1 and utc["timeline"][-1]["total"] == 0
        assert ist["timeline"][-1]["total"] == 1 and ist["timeline"][-2]["total"] == 0
        assert ist["scans_in_window"] == sum(day["total"] for day in ist["timeline"])

    def test_offset_is_bounded(self, client, registered_user):
        response = client.get(
            "/api/dashboard", headers=registered_user["headers"], params={"utc_offset_minutes": 5000}
        )
        assert response.status_code == 422


class TestForecastDays:
    def test_slots_group_by_location_calendar_day(self):
        # 2026-10-01 20:00 UTC is 2026-10-02 01:30 in India.
        timestamp = int(datetime(2026, 10, 1, 20, 0, tzinfo=timezone.utc).timestamp())
        slot = {"dt": timestamp, "main": {"temp": 24.0, "humidity": 80}, "wind": {"speed": 2.0}}

        india = WeatherService._normalise_slot(slot, utc_offset_seconds=19800)
        utc = WeatherService._normalise_slot(slot)
        assert india["local_date"] == "2026-10-02"
        assert utc["local_date"] == "2026-10-01"
        assert summarise_daily([india])[0]["date"] == "2026-10-02"

    def test_slots_without_local_date_fall_back_to_utc(self):
        timestamp = int(datetime(2026, 10, 1, 20, 0, tzinfo=timezone.utc).timestamp())
        assert summarise_daily([{"timestamp": timestamp, "temperature_c": 20.0}])[0]["date"] == "2026-10-01"


class TestRecommendationCaution:
    def test_low_confidence_adds_caution(self, client):
        url = "/api/treatments/Tomato___Late_blight/recommendation"
        assert "caution" in client.get(url, params={"confidence": 0.3}).json()
        assert "caution" not in client.get(url, params={"confidence": 0.95}).json()
        assert client.get(url, params={"confidence": 1.5}).status_code == 422


class TestBatchBookkeeping:
    def test_failed_items_report_their_position(self, client, leaf_image_bytes, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        payload = client.post(
            "/api/predict/batch",
            files=[
                ("files", ("first.jpg", leaf_image_bytes, "image/jpeg")),
                ("files", ("broken.jpg", b"not an image", "image/jpeg")),
                ("files", ("third.jpg", leaf_image_bytes, "image/jpeg")),
            ],
        ).json()
        assert payload["succeeded"] == 2 and payload["failed"] == 1
        assert payload["errors"][0]["index"] == 1
        assert [result["filename"] for result in payload["results"]] == ["first.jpg", "third.jpg"]

    def test_too_many_files_rejected(self, client, leaf_image_bytes):
        files = [("files", (f"{i}.jpg", leaf_image_bytes, "image/jpeg")) for i in range(11)]
        assert client.post("/api/predict/batch", files=files).status_code == 413
