"""Field tracking, outbreak detection, spray calculator and the active-learning loop."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.config import settings
from app.db.mongo import database
from app.services.outbreaks import build_clusters, combine_with_weather, haversine_km, nearby_alerts
from app.services.spray import build_spray_plan, parse_dose, parse_max_yield_loss
from app.services.tracking import analyse_trend
from app.services.knowledge import get_knowledge_base

NOW = datetime(2026, 11, 20, 6, 0, tzinfo=timezone.utc)
LUDHIANA = (30.901, 75.857)


def _scan(i, days_ago=0, pct=10.0, *, cls="Tomato___Late_blight", user="u1", lat=None, lon=None, **extra):
    record = {
        "id": f"s{i}",
        "user_id": user,
        "created_at": NOW - timedelta(days=days_ago),
        "class_name": cls,
        "label": get_knowledge_base().display_names(cls)["label"],
        "crop": get_knowledge_base().display_names(cls)["crop"],
        "disease": get_knowledge_base().display_names(cls)["disease"],
        "pathogen_type": "fungal",
        "confidence": 0.95,
        "is_healthy": cls.endswith("healthy"),
        "low_confidence": False,
        "severity_level": "Moderate",
        "severity_percentage": pct,
        "trust_verdict": "confident",
        "latitude": lat,
        "longitude": lon,
    }
    record.update(extra)
    return record


def _insert(record):
    asyncio.run(database.predictions.insert_one(record))


# ======================================================================================
# Treatment tracking
# ======================================================================================
class TestTrend:
    today = NOW.date()

    def test_no_scans(self):
        assert analyse_trend([], [], today=self.today)["status"] == "no_data"

    def test_unusable_scans_are_explained(self):
        trend = analyse_trend([_scan(1, pct=None), _scan(2, low_confidence=True)], [], today=self.today)
        assert trend["status"] == "no_data"
        assert {p["excluded_reason"] for p in trend["points"]} == {"No severity measurement", "Low-confidence diagnosis"}

    def test_single_scan(self):
        assert analyse_trend([_scan(1)], [], today=self.today)["status"] == "single_scan"

    def test_awaiting_rescan_after_spray(self):
        spray = {"date": (self.today - timedelta(days=1)).isoformat(), "product": "Mancozeb"}
        trend = analyse_trend([_scan(1, days_ago=2)], [spray], today=self.today)
        assert trend["status"] == "awaiting_rescan"
        assert trend["next_rescan_date"] == (self.today + timedelta(days=6)).isoformat()

    def test_improving_after_spray(self):
        spray = {"date": (self.today - timedelta(days=8)).isoformat(), "product": "Mancozeb"}
        trend = analyse_trend([_scan(1, 9, 20.0), _scan(2, 0, 8.0)], [spray], today=self.today)
        assert trend["status"] == "improving" and trend["change_pp"] == -12.0

    def test_worsening_after_spray_means_switch(self):
        spray = {"date": (self.today - timedelta(days=8)).isoformat(), "product": "Mancozeb"}
        trend = analyse_trend([_scan(1, 9, 10.0), _scan(2, 0, 25.0)], [spray], today=self.today)
        assert trend["status"] == "worsening"
        assert trend["headline"] == "Treatment is not working"
        assert any("DIFFERENT active ingredient" in a for a in trend["advice"])

    def test_stable_after_spray_is_containment(self):
        spray = {"date": (self.today - timedelta(days=8)).isoformat(), "product": "Mancozeb"}
        trend = analyse_trend([_scan(1, 9, 10.0), _scan(2, 0, 11.0)], [spray], today=self.today)
        assert trend["status"] == "stable" and trend["headline"] == "Contained"

    def test_too_early_to_judge(self):
        spray = {"date": (self.today - timedelta(days=2)).isoformat(), "product": "Mancozeb"}
        trend = analyse_trend([_scan(1, 3, 10.0), _scan(2, 0, 30.0)], [spray], today=self.today)
        assert trend["status"] == "too_early"
        assert "still rising" in trend["advice"][0]

    def test_recovered(self):
        trend = analyse_trend([_scan(1, 9, 12.0), _scan(2, 0, 0.5, cls="Tomato___healthy")], [], today=self.today)
        assert trend["status"] == "recovered" and trend["next_rescan_date"] is None

    def test_diagnosis_change_is_flagged(self):
        trend = analyse_trend([_scan(1, 9, 10.0), _scan(2, 0, 10.0, cls="Tomato___Early_blight")], [], today=self.today)
        assert trend["diagnosis_changed"] is True
        assert any("Confirm the diagnosis" in a for a in trend["advice"])

    def test_spray_logged_before_first_scan(self):
        spray = {"date": (self.today - timedelta(days=20)).isoformat(), "product": "Mancozeb"}
        trend = analyse_trend([_scan(1, 10, 20.0), _scan(2, 0, 10.0)], [spray], today=self.today)
        assert trend["status"] == "improving"
        assert trend["baseline"]["id"] == "s1"


# ======================================================================================
# Spray calculator
# ======================================================================================
class TestSprayMaths:
    def test_parse_dose_variants(self):
        assert parse_dose("2.5 g/L")["components"][0]["amount"] == 2.5
        assert parse_dose("2-3 ml/L")["components"][0]["amount"] == 2.5
        assert len(parse_dose("10 g CuSO4 + 10 g lime/L")["components"]) == 2
        assert parse_dose("5 g/L + 2 ml/L wetting agent")["components"][1]["what"] == "wetting agent"
        for unmeasurable in ("As per label", "25 g/kg seed", "2.5 kg/ha in FYM", "3 g/L as a paste", None, ""):
            assert parse_dose(unmeasurable) is None

    def test_parse_yield_loss(self):
        assert parse_max_yield_loss("10-30 % (mostly fruit quality)") == 30
        assert parse_max_yield_loss("Up to 100 % within 1-2 weeks") == 100
        assert parse_max_yield_loss("unknown") is None

    def _plan(self, severity="Moderate", **kw):
        kb = get_knowledge_base()
        rec = kb.recommend("Tomato___Late_blight", severity)
        return build_spray_plan(rec, kb.get("Tomato___Late_blight"), today=NOW.date(), **{"area": 1, **kw})

    def test_quantities_per_tank_and_field(self):
        plan = self._plan(area=2, area_unit="acre", tank_litres=15, water_l_per_acre=200)
        assert plan["water_litres"] == 400 and plan["tanks"] == 27
        first = plan["chemical_products"][0]["components"][0]
        assert first["per_tank"] == pytest.approx(first["per_litre"] * 15, rel=1e-3)

    def test_kanal_conversion(self):
        assert self._plan(area=8, area_unit="kanal")["area_acres"] == 1.0

    def test_harvest_lock_swaps_or_blocks_rounds(self):
        harvest = NOW.date() + timedelta(days=6)
        plan = self._plan(harvest_date=harvest)
        for r in plan["rounds"]:
            if not r["blocked"]:
                assert date.fromisoformat(r["safe_to_harvest_from"]) <= harvest
        assert any(r["blocked"] for r in plan["rounds"])
        assert plan["harvest"]["warnings"]

    def test_economics_verdicts(self):
        names = [p["name"] for p in self._plan()["chemical_products"]]
        cheap = {name: 400.0 for name in names}
        worth = self._plan(crop_value_per_acre=200000, prices=cheap)["economics"]
        assert worth["verdict"] == "spray" and worth["ratio"] >= 2
        costly = {name: 900000.0 for name in names}
        assert self._plan(crop_value_per_acre=5000, prices=costly)["economics"]["verdict"] == "not_worth"
        assert self._plan()["economics"]["verdict"] == "need_inputs"
        assert self._plan(crop_value_per_acre=100000)["economics"]["headline"] == "Add product prices"

    def test_healthy_needs_no_spray(self):
        kb = get_knowledge_base()
        rec = kb.recommend("Tomato___healthy", "Healthy")
        plan = build_spray_plan(rec, kb.get("Tomato___healthy"), area=1, today=NOW.date())
        assert plan["spray_required"] is False and plan["rounds"] == []
        assert plan["economics"]["verdict"] == "no_spray"


class TestSprayEndpoint:
    def test_plan_ok(self, client):
        response = client.post("/api/spray/plan", json={"class_name": "Tomato___Late_blight", "area": 1})
        assert response.status_code == 200, response.text
        assert response.json()["tanks"] == 14

    def test_rejects_bad_input(self, client):
        assert client.post("/api/spray/plan", json={"class_name": "Nope", "area": 1}).status_code == 404
        assert client.post("/api/spray/plan", json={"class_name": "Tomato___Late_blight", "area": 0}).status_code == 422
        past = (date.today() - timedelta(days=10)).isoformat()
        bad = {"class_name": "Tomato___Late_blight", "area": 1, "harvest_date": past}
        assert client.post("/api/spray/plan", json=bad).status_code == 422
        neg = {"class_name": "Tomato___Late_blight", "area": 1, "prices": {"x": -1}}
        assert client.post("/api/spray/plan", json=neg).status_code == 422


# ======================================================================================
# Outbreaks
# ======================================================================================
class TestOutbreakMaths:
    def test_haversine(self):
        assert haversine_km(30.0, 75.0, 30.0, 75.0) == 0
        assert 110 < haversine_km(30.0, 75.0, 31.0, 75.0) < 112

    def test_two_farms_nearby_form_an_outbreak(self):
        scans = [
            _scan(1, 1, lat=30.90, lon=75.85, user="a"),
            _scan(2, 2, lat=30.92, lon=75.86, user="b"),
            _scan(3, 1, lat=31.60, lon=74.87, user="c"),  # Amritsar: far away
        ]
        clusters = build_clusters(scans, now=NOW)
        assert [c["status"] for c in clusters] == ["outbreak", "isolated"]
        assert clusters[0]["farms"] == 2 and clusters[0]["radius_km"] >= 3

    def test_neighbours_at_different_latitudes_still_cluster(self):
        # 4.7 km apart diagonally near 75 E: a per-point longitude scale put them two grid cells apart.
        a, b = (31.033824, 75.119737), (31.020024, 75.166005)
        assert haversine_km(*a, *b) < 5
        scans = [_scan(1, 1, lat=a[0], lon=a[1], user="a"), _scan(2, 1, lat=b[0], lon=b[1], user="b")]
        clusters = build_clusters(scans, now=NOW)
        assert len(clusters) == 1 and clusters[0]["status"] == "outbreak"

    def test_untrusted_and_healthy_reports_are_ignored(self):
        scans = [
            _scan(1, lat=30.9, lon=75.85, user="a", low_confidence=True),
            _scan(2, lat=30.9, lon=75.85, user="b", trust_verdict="ambiguous"),
            _scan(3, lat=30.9, lon=75.85, user="c", cls="Tomato___healthy"),
            _scan(4, lat=0.0, lon=0.0, user="d"),
            _scan(5, lat=None, lon=None, user="e"),
        ]
        assert build_clusters(scans, now=NOW) == []

    def test_coordinates_are_snapped(self):
        cluster = build_clusters([_scan(1, lat=30.90123, lon=75.85678)], now=NOW)[0]
        assert cluster["lat"] == 30.9 and cluster["lon"] == 75.86

    def test_alerts_exclude_own_and_far_reports(self):
        scans = [
            _scan(1, 1, lat=30.95, lon=75.85, user="me"),
            _scan(2, 1, lat=30.95, lon=75.86, user="neighbour", severity_level="Severe"),
            _scan(3, 1, lat=31.60, lon=74.87, user="far"),
        ]
        alerts = nearby_alerts(scans, *LUDHIANA, radius_km=25, now=NOW, exclude_user_id="me")
        assert len(alerts) == 1 and alerts[0]["farms"] == 1 and alerts[0]["nearest_km"] >= 1
        assert 0 < alerts[0]["outbreak_score"] <= 100

    def test_weather_blend(self):
        assert combine_with_weather(50, None) == 50
        assert combine_with_weather(50, 100) == 70


class TestOutbreakEndpoints:
    def test_map_and_alerts(self, client, registered_user):
        recent = datetime.now(timezone.utc) - timedelta(days=1)
        _insert({**_scan(1, lat=30.95, lon=75.85, user="other1"), "created_at": recent})
        _insert({**_scan(2, lat=30.96, lon=75.86, user="other2"), "created_at": recent})
        _insert({**_scan(3, lat=30.95, lon=75.85, user=registered_user["user_id"]), "created_at": recent})

        body = client.get("/api/outbreaks/map", headers=registered_user["headers"]).json()
        assert body["outbreaks"] == 1 and len(body["mine"]) == 1
        assert "user_id" not in body["clusters"][0]
        assert client.get("/api/outbreaks/map").json()["mine"] == []

        alerts = client.get(
            "/api/outbreaks/alerts",
            params={"latitude": LUDHIANA[0], "longitude": LUDHIANA[1]},
            headers=registered_user["headers"],
        ).json()
        assert alerts["alerts"][0]["farms"] == 2  # own scan excluded
        assert alerts["weather_used"] is False and alerts["weather_note"]

    def test_alerts_need_a_location(self, client):
        assert client.get("/api/outbreaks/alerts").status_code == 422
        assert client.get("/api/outbreaks/alerts", params={"latitude": 30}).status_code == 422
        # No weather key: a place name cannot be geocoded.
        assert client.get("/api/outbreaks/alerts", params={"location": "Ludhiana"}).status_code == 422


# ======================================================================================
# Fields (plots)
# ======================================================================================
class TestPlots:
    def _create(self, client, user, **payload):
        return client.post("/api/plots", json={"name": "North block", "crop": "tomato", **payload}, headers=user["headers"])

    def test_crud_and_validation(self, client, registered_user):
        created = self._create(client, registered_user)
        assert created.status_code == 201 and created.json()["crop"] == "Tomato"
        assert self._create(client, registered_user, name="  north   BLOCK ").status_code == 409
        assert self._create(client, registered_user, name="B", crop="Mango").status_code == 422
        assert self._create(client, registered_user, name="   ").status_code == 422
        plot_id = created.json()["id"]

        renamed = client.patch(f"/api/plots/{plot_id}", json={"name": "Field 7"}, headers=registered_user["headers"])
        assert renamed.json()["name"] == "Field 7"
        listing = client.get("/api/plots", headers=registered_user["headers"]).json()
        assert listing["total"] == 1 and listing["items"][0]["status"] == "no_data"
        assert client.get("/api/plots").status_code == 401

    def test_treatment_log_and_trend(self, client, registered_user):
        plot_id = self._create(client, registered_user).json()["id"]
        h = registered_user["headers"]
        today = date.today()
        future = {"date": (today + timedelta(days=5)).isoformat(), "product": "Mancozeb"}
        assert client.post(f"/api/plots/{plot_id}/treatments", json=future, headers=h).status_code == 422
        spray = client.post(
            f"/api/plots/{plot_id}/treatments",
            json={"date": (today - timedelta(days=8)).isoformat(), "product": "Mancozeb 75 % WP"},
            headers=h,
        )
        assert spray.status_code == 201

        now = datetime.now(timezone.utc)
        uid = registered_user["user_id"]
        _insert({**_scan(10, pct=10.0, user=uid), "created_at": now - timedelta(days=9)})
        _insert({**_scan(11, pct=30.0, user=uid), "created_at": now})
        for sid in ("s10", "s11"):
            assert client.put(f"/api/history/{sid}/plot", json={"plot_id": plot_id}, headers=h).status_code == 200

        detail = client.get(f"/api/plots/{plot_id}", headers=h).json()
        assert detail["trend"]["status"] == "worsening"
        alternatives = detail["trend"]["alternatives"]
        assert alternatives and all("Mancozeb" != a["active_ingredient"] for a in alternatives)

        treatment_id = spray.json()["id"]
        assert client.delete(f"/api/plots/{plot_id}/treatments/{treatment_id}", headers=h).status_code == 200
        assert client.delete(f"/api/plots/{plot_id}/treatments/{treatment_id}", headers=h).status_code == 404

    def test_assignment_is_private_and_delete_unlinks(self, client, registered_user):
        h = registered_user["headers"]
        plot_id = self._create(client, registered_user).json()["id"]
        _insert(_scan(20, user=registered_user["user_id"]))
        _insert(_scan(21, user="someone-else"))
        assert client.put("/api/history/s21/plot", json={"plot_id": plot_id}, headers=h).status_code == 404
        assert client.put("/api/history/s20/plot", json={"plot_id": "missing"}, headers=h).status_code == 404
        assert client.put("/api/history/s20/plot", json={"plot_id": plot_id}, headers=h).status_code == 200

        assert client.delete(f"/api/plots/{plot_id}", headers=h).status_code == 200
        scan = client.get("/api/history/s20", headers=h).json()
        assert scan["plot_id"] is None
        assert client.get(f"/api/plots/{plot_id}", headers=h).status_code == 404

    def test_predict_rejects_foreign_plot(self, client, registered_user, leaf_image_bytes):
        response = client.post(
            "/api/predict",
            files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")},
            data={"plot_id": "not-mine"},
            headers=registered_user["headers"],
        )
        assert response.status_code == 404

    def test_predict_files_scan_and_reports_trust(self, client, registered_user, leaf_image_bytes, model_available):
        if not model_available:
            pytest.skip("No trained model checkpoint available.")
        h = registered_user["headers"]
        plot_id = self._create(client, registered_user).json()["id"]
        body = client.post(
            "/api/predict",
            files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")},
            data={"plot_id": plot_id, "latitude": "30.9", "longitude": "75.85"},
            headers=h,
        ).json()
        assert body["plot_id"] == plot_id and body["plot_name"] == "North block"
        trust = body["trust"]
        assert trust["verdict"] in {"confident", "ambiguous", "uncertain", "unknown"}
        assert all("label" in member for member in trust["prediction_set"])
        stored = client.get(f"/api/history/{body['id']}", headers=h).json()
        assert stored["plot_id"] == plot_id and stored["trust_verdict"] == trust["verdict"]

        guest = client.post(
            "/api/predict", files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")}, data={"plot_id": plot_id}
        ).json()
        assert guest["plot_id"] is None and guest["saved"] is False


# ======================================================================================
# Active learning
# ======================================================================================
class TestLearning:
    def test_review_queue_and_export_permissions(self, client, registered_user):
        h = registered_user["headers"]
        uid = registered_user["user_id"]
        _insert(_scan(30, user=uid, needs_review=True, uncertainty=0.2))
        _insert(_scan(31, user=uid, needs_review=True, uncertainty=0.8))
        _insert(_scan(32, user=uid, needs_review=False))
        queue = client.get("/api/learning/review-queue", headers=h).json()
        assert [item["id"] for item in queue["items"]] == ["s31", "s30"]

        client.post("/api/feedback", json={"prediction_id": "s31", "was_correct": False,
                                           "actual_class": "Tomato___Early_blight"}, headers=h)
        assert client.get("/api/learning/review-queue", headers=h).json()["total"] == 1

        summary = client.get("/api/learning/summary").json()
        assert summary["labelled_examples"] == 1 and summary["corrected"] == 1
        assert summary["top_confusions"][0]["actual"] == "Tomato - Early Blight"

        assert client.get("/api/learning/export.zip", headers=h).status_code == 403

    def test_admin_can_export(self, client, registered_user, monkeypatch):
        monkeypatch.setattr(settings, "admin_emails", [registered_user["email"].upper()])
        response = client.get("/api/learning/export.zip", headers=registered_user["headers"])
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/zip"
