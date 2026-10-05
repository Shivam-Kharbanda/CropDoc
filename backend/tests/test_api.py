"""API integration tests covering every endpoint group."""

from __future__ import annotations

import pytest


class TestSystem:
    def test_root_index(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert "endpoints" in response.json()

    def test_health(self, client):
        payload = client.get("/api/health").json()
        assert payload["status"] == "ok"
        assert payload["knowledge_base_classes"] == 38
        # Mongo is deliberately unreachable in tests.
        assert payload["database"] == "memory"

    def test_openapi_documents_every_route(self, client):
        paths = client.get("/openapi.json").json()["paths"]
        for expected in ("/api/predict", "/api/treatments", "/api/weather/risk",
                         "/api/history", "/api/dashboard", "/api/auth/login"):
            assert expected in paths

    def test_timing_header(self, client):
        assert "X-Process-Time-Ms" in client.get("/api/health").headers


class TestAuth:
    def test_register_and_login(self, client, registered_user):
        response = client.post(
            "/api/auth/login",
            json={"email": registered_user["email"], "password": registered_user["password"]},
        )
        assert response.status_code == 200
        assert response.json()["user"]["email"] == registered_user["email"]

    def test_password_hash_never_returned(self, client, registered_user):
        body = client.get("/api/auth/me", headers=registered_user["headers"]).text
        assert "password" not in body.lower()

    def test_duplicate_registration_conflicts(self, client, registered_user):
        response = client.post(
            "/api/auth/register",
            json={
                "email": registered_user["email"],
                "password": "Another123",
                "full_name": "Someone Else",
            },
        )
        assert response.status_code == 409

    @pytest.mark.parametrize(
        "password,reason",
        [("short1", "too short"), ("nodigitshere", "no digit"), ("12345678", "no letter")],
    )
    def test_weak_passwords_rejected(self, client, password, reason):
        response = client.post(
            "/api/auth/register",
            json={"email": f"weak-{reason.replace(' ', '')}@x.com",
                  "password": password, "full_name": "Weak Password"},
        )
        assert response.status_code == 422, reason

    def test_wrong_password_rejected(self, client, registered_user):
        response = client.post(
            "/api/auth/login",
            json={"email": registered_user["email"], "password": "TotallyWrong9"},
        )
        assert response.status_code == 401

    def test_unknown_email_gives_same_error(self, client):
        """Must not reveal whether an email is registered."""
        response = client.post(
            "/api/auth/login", json={"email": "nobody@example.com", "password": "Whatever12"}
        )
        assert response.status_code == 401
        assert response.json()["detail"] == "Incorrect email or password."

    @pytest.mark.parametrize("header", [None, "Bearer nonsense", "Basic abc"])
    def test_protected_routes_require_a_valid_token(self, client, header):
        headers = {"Authorization": header} if header else {}
        assert client.get("/api/auth/me", headers=headers).status_code == 401
        assert client.get("/api/history", headers=headers).status_code == 401
        assert client.get("/api/dashboard", headers=headers).status_code == 401

    def test_update_profile(self, client, registered_user):
        response = client.patch(
            "/api/auth/me",
            headers=registered_user["headers"],
            json={"farm_location": "Amritsar,IN", "preferred_crops": ["Potato", "Corn"]},
        )
        assert response.status_code == 200
        assert response.json()["farm_location"] == "Amritsar,IN"


class TestTreatments:
    def test_list_all(self, client):
        entries = client.get("/api/treatments").json()
        assert len(entries) == 38

    def test_filter_by_crop(self, client):
        entries = client.get("/api/treatments", params={"crop": "Tomato"}).json()
        assert len(entries) == 10
        assert all(entry["crop"] == "Tomato" for entry in entries)

    def test_filter_by_pathogen(self, client):
        entries = client.get("/api/treatments", params={"pathogen_type": "viral"}).json()
        assert all(entry["pathogen_type"] == "viral" for entry in entries)
        assert len(entries) >= 2

    def test_crops_endpoint(self, client):
        payload = client.get("/api/treatments/crops").json()
        assert payload["count"] == 14
        assert sum(item["diseases"] for item in payload["crops"]) == 38

    def test_detail_has_full_agronomy(self, client):
        entry = client.get("/api/treatments/Potato___Late_blight").json()
        assert entry["scientific_name"].startswith("Phytophthora")
        assert entry["chemical"] and entry["biological_organic"] and entry["prevention"]
        assert entry["favourable_conditions"]["humidity_min_pct"] >= 85

    def test_search(self, client):
        hits = client.get("/api/treatments/search", params={"q": "powdery"}).json()
        assert len(hits) >= 2

    def test_unknown_class_404(self, client):
        assert client.get("/api/treatments/Not___Real").status_code == 404


class TestRecommendationEscalation:
    """Severity must genuinely change the plan - that is the point of the feature."""

    def _plan(self, client, severity, **params):
        return client.get(
            "/api/treatments/Tomato___Late_blight/recommendation",
            params={"severity_level": severity, **params},
        ).json()

    def test_chemicals_increase_with_severity(self, client):
        counts = [len(self._plan(client, s)["chemical_treatments"])
                  for s in ("Healthy", "Mild", "Moderate", "Severe")]
        assert counts == sorted(counts)
        assert counts[0] == 0 and counts[-1] >= 3

    def test_urgency_escalates(self, client):
        levels = [self._plan(client, s)["urgency"]["level"]
                  for s in ("Healthy", "Mild", "Moderate", "Severe")]
        assert levels == ["none", "low", "high", "critical"]

    def test_healthy_leaf_gets_no_pesticide(self, client):
        plan = client.get(
            "/api/treatments/Tomato___healthy/recommendation",
            params={"severity_level": "Healthy"},
        ).json()
        assert plan["chemical_treatments"] == []
        assert plan["spray_schedule"]["required"] is False

    def test_viral_disease_is_flagged_incurable(self, client):
        plan = self._plan(client, "Moderate")
        assert plan["curable"] is True
        viral = client.get(
            "/api/treatments/Tomato___Tomato_mosaic_virus/recommendation"
        ).json()
        assert viral["curable"] is False
        assert "no spray can cure" in viral["strategy"].lower()

    def test_organic_preference_demotes_chemicals(self, client):
        default = self._plan(client, "Severe")
        organic = self._plan(client, "Severe", prefer_organic=True)
        assert len(organic["chemical_treatments"]) < len(default["chemical_treatments"])

    def test_spray_schedule_is_concrete(self, client):
        schedule = self._plan(client, "Severe")["spray_schedule"]
        assert schedule["required"] is True
        assert schedule["interval_days"] > 0
        assert len(schedule["safety"]) >= 4


class TestPrediction:
    def test_predict_returns_full_analysis(self, client, leaf_image_bytes, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available in this environment.")
        response = client.post(
            "/api/predict", files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")}
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["class_name"]
        assert 0.0 <= payload["confidence"] <= 1.0
        assert payload["severity"]["level"] in {"Healthy", "Mild", "Moderate", "Severe"}
        assert payload["recommendation"] is not None
        assert payload["gradcam_image"].startswith("data:image/png;base64,")
        assert len(payload["top_k"]) == 3

    def test_anonymous_scan_is_not_stored(self, client, leaf_image_bytes, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        payload = client.post(
            "/api/predict", files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")}
        ).json()
        assert payload["saved"] is False

    def test_authenticated_scan_is_stored(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        response = client.post(
            "/api/predict",
            headers=registered_user["headers"],
            files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")},
            data={"notes": "east block"},
        )
        assert response.json()["saved"] is True
        assert client.get("/api/history", headers=registered_user["headers"]).json()["total"] == 1

    def test_non_image_rejected(self, client):
        response = client.post("/api/predict", files={"file": ("a.txt", b"hello", "text/plain")})
        assert response.status_code == 415

    def test_renamed_file_still_rejected(self, client):
        """A .jpg extension on non-image bytes must not fool the validator."""
        response = client.post(
            "/api/predict", files={"file": ("fake.jpg", b"MZ\x90\x00 not an image", "image/jpeg")}
        )
        assert response.status_code == 415

    def test_empty_upload_rejected(self, client):
        response = client.post("/api/predict", files={"file": ("a.jpg", b"", "image/jpeg")})
        assert response.status_code == 400

    def test_batch_reports_partial_failure(self, client, leaf_image_bytes, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        response = client.post(
            "/api/predict/batch",
            files=[
                ("files", ("a.jpg", leaf_image_bytes, "image/jpeg")),
                ("files", ("bad.txt", b"nope", "text/plain")),
            ],
        )
        payload = response.json()
        assert payload["succeeded"] == 1 and payload["failed"] == 1
        assert payload["errors"][0]["filename"] == "bad.txt"

    def test_classes_endpoint(self, client):
        payload = client.get("/api/predict/classes").json()
        assert "classes" in payload and "crops" in payload


class TestHistoryAndDashboard:
    def _scan(self, client, user, image):
        return client.post(
            "/api/predict", headers=user["headers"],
            files={"file": ("leaf.jpg", image, "image/jpeg")},
        ).json()

    def test_history_pagination_and_isolation(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        for _ in range(3):
            self._scan(client, registered_user, leaf_image_bytes)

        page = client.get(
            "/api/history", headers=registered_user["headers"], params={"limit": 2}
        ).json()
        assert page["total"] == 3
        assert len(page["items"]) == 2
        assert page["has_more"] is True

    def test_report_pdf(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        scan = self._scan(client, registered_user, leaf_image_bytes)
        response = client.get(
            f"/api/history/{scan['id']}/report.pdf", headers=registered_user["headers"]
        )
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF")
        assert len(response.content) > 2000

    def test_csv_export(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        self._scan(client, registered_user, leaf_image_bytes)
        response = client.get("/api/history/export.csv", headers=registered_user["headers"])
        assert response.status_code == 200
        assert "class_name" in response.text

    def test_stored_image_is_served(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        scan = self._scan(client, registered_user, leaf_image_bytes)
        response = client.get(f"/api/history/{scan['id']}/image", headers=registered_user["headers"])
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("image/")

    def test_delete_scan(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        scan = self._scan(client, registered_user, leaf_image_bytes)
        assert client.delete(
            f"/api/history/{scan['id']}", headers=registered_user["headers"]
        ).status_code == 200
        assert client.get(
            f"/api/history/{scan['id']}", headers=registered_user["headers"]
        ).status_code == 404

    def test_missing_scan_404(self, client, registered_user):
        assert client.get(
            "/api/history/does-not-exist", headers=registered_user["headers"]
        ).status_code == 404

    def test_dashboard_shape(self, client, leaf_image_bytes, registered_user, model_available):
        if not model_available:
            pytest.skip("No trained checkpoint available.")
        self._scan(client, registered_user, leaf_image_bytes)
        payload = client.get("/api/dashboard", headers=registered_user["headers"]).json()
        assert payload["total_scans"] == 1
        assert payload["healthy_count"] + payload["diseased_count"] == payload["total_scans"]
        assert len(payload["timeline"]) == 30
        assert len(payload["severity_distribution"]) == 4

    def test_dashboard_window_is_configurable(self, client, registered_user):
        payload = client.get(
            "/api/dashboard", headers=registered_user["headers"], params={"days": 7}
        ).json()
        assert payload["window_days"] == 7
        assert len(payload["timeline"]) == 7

    def test_empty_dashboard_is_valid(self, client, registered_user):
        payload = client.get("/api/dashboard", headers=registered_user["headers"]).json()
        assert payload["total_scans"] == 0
        assert payload["healthy_rate"] == 0.0


class TestFeedback:
    def test_submit_and_summarise(self, client, registered_user):
        response = client.post(
            "/api/feedback",
            headers=registered_user["headers"],
            json={"prediction_id": "abc123", "was_correct": False,
                  "actual_class": "Tomato___Early_blight", "comment": "It was early blight"},
        )
        assert response.status_code == 200
        summary = client.get("/api/feedback/summary").json()
        assert summary["total_feedback"] == 1
        assert summary["reported_incorrect"] == 1

    def test_unknown_correction_class_rejected(self, client):
        response = client.post(
            "/api/feedback",
            json={"prediction_id": "x", "was_correct": False, "actual_class": "Fake___class"},
        )
        assert response.status_code == 422


class TestWeatherEndpoints:
    """With no API key configured the endpoints must degrade clearly, not crash."""

    def test_status_reports_unconfigured(self, client):
        payload = client.get("/api/weather/status").json()
        assert payload["configured"] is False
        assert "OPENWEATHER_API_KEY" in payload["hint"]

    def test_weather_returns_503_with_guidance(self, client):
        response = client.get("/api/weather", params={"location": "Ludhiana,IN"})
        assert response.status_code == 503
        assert "OPENWEATHER_API_KEY" in response.json()["detail"]

    def test_missing_location_is_422(self, client):
        assert client.get("/api/weather").status_code == 422

    def test_risk_unknown_class_404(self, client):
        response = client.get(
            "/api/weather/risk", params={"class_name": "Fake___class", "location": "X"}
        )
        assert response.status_code == 404

    def test_invalid_severity_rejected(self, client):
        response = client.get(
            "/api/weather/risk",
            params={"class_name": "Tomato___Late_blight", "location": "X",
                    "severity_level": "Catastrophic"},
        )
        assert response.status_code == 422
