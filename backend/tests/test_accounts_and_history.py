"""Account security, history filtering, scan deletion and feedback behaviour.

These tests seed scans straight through the repository, so they run whether or
not a trained model checkpoint is available.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Dict

from app.db.mongo import database
from app.db.repositories import FeedbackRepository, PredictionRepository, UserRepository, new_id
from app.services.storage import resolve_stored_image, store_image


def seed_scan(user_id: str, **overrides: Any) -> Dict[str, Any]:
    record = {
        "id": new_id(),
        "user_id": user_id,
        "class_name": "Tomato___Late_blight",
        "label": "Tomato - Late Blight",
        "crop": "Tomato",
        "disease": "Late Blight",
        "pathogen_type": "fungal",
        "confidence": 0.91,
        "is_healthy": False,
        "low_confidence": False,
        "severity_level": "Moderate",
        "severity_percentage": 14.2,
        "lesion_count": 6,
        **overrides,
    }
    return asyncio.run(PredictionRepository(database).save(record))


class TestHistorySearch:
    def test_total_respects_search(self, client, registered_user):
        user_id = registered_user["user_id"]
        for _ in range(3):
            seed_scan(user_id)
        seed_scan(user_id, class_name="Potato___Early_blight", label="Potato - Early Blight", crop="Potato")

        page = client.get(
            "/api/history", headers=registered_user["headers"], params={"search": "potato", "limit": 2}
        ).json()
        assert page["total"] == 1
        assert len(page["items"]) == 1
        assert page["has_more"] is False

    def test_search_is_case_insensitive_and_literal(self, client, registered_user):
        seed_scan(registered_user["user_id"])
        headers = registered_user["headers"]
        assert client.get("/api/history", headers=headers, params={"search": "LATE blight"}).json()["total"] == 1
        # Regex metacharacters are matched literally instead of crashing or matching everything.
        for text in ("(", ".*", "[a-z]+"):
            response = client.get("/api/history", headers=headers, params={"search": text})
            assert response.status_code == 200
            assert response.json()["total"] == 0

    def test_severity_filter_and_total_agree(self, client, registered_user):
        seed_scan(registered_user["user_id"], severity_level="Severe")
        seed_scan(registered_user["user_id"], severity_level="Mild")
        page = client.get(
            "/api/history", headers=registered_user["headers"], params={"severity": "Severe"}
        ).json()
        assert page["total"] == 1 and page["items"][0]["severity_level"] == "Severe"

    def test_history_is_private_to_its_owner(self, client, registered_user):
        scan = seed_scan("someone-else")
        assert client.get(f"/api/history/{scan['id']}", headers=registered_user["headers"]).status_code == 404
        assert client.get("/api/history", headers=registered_user["headers"]).json()["total"] == 0


class TestScanDeletion:
    def test_delete_removes_stored_photo(self, client, registered_user, leaf_image_bytes):
        prediction_id = new_id()
        image_path = store_image(leaf_image_bytes, prediction_id, "image/jpeg")
        assert image_path and resolve_stored_image(image_path) is not None
        seed_scan(registered_user["user_id"], id=prediction_id, image_path=image_path)

        response = client.delete(f"/api/history/{prediction_id}", headers=registered_user["headers"])
        assert response.status_code == 200
        assert resolve_stored_image(image_path) is None

    def test_cannot_delete_someone_elses_scan(self, client, registered_user):
        scan = seed_scan("someone-else")
        assert client.delete(f"/api/history/{scan['id']}", headers=registered_user["headers"]).status_code == 404
        assert asyncio.run(PredictionRepository(database).get(scan["id"])) is not None

    def test_delete_removes_own_feedback(self, client, registered_user):
        scan = seed_scan(registered_user["user_id"])
        headers = registered_user["headers"]
        client.post("/api/feedback", headers=headers, json={"prediction_id": scan["id"], "was_correct": True})
        assert client.get("/api/feedback/summary").json()["total_feedback"] == 1
        client.delete(f"/api/history/{scan['id']}", headers=headers)
        assert client.get("/api/feedback/summary").json()["total_feedback"] == 0


class TestReports:
    def test_pdf_without_severity_percentage(self, client, registered_user):
        scan = seed_scan(registered_user["user_id"], severity_level=None, severity_percentage=None)
        response = client.get(f"/api/history/{scan['id']}/report.pdf", headers=registered_user["headers"])
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF")

    def test_pdf_withholds_treatment_when_the_website_does(self, client, registered_user, monkeypatch):
        import app.routers.history as history_router

        captured = []
        monkeypatch.setattr(
            history_router,
            "build_prediction_pdf",
            lambda record, recommendation, **_: captured.append(recommendation) or b"%PDF-stub",
        )
        headers = registered_user["headers"]
        for flags in ({"trust_verdict": "unknown"}, {"low_confidence": True}, {"leaf_likeness": 0.05}):
            scan = seed_scan(registered_user["user_id"], **flags)
            assert client.get(f"/api/history/{scan['id']}/report.pdf", headers=headers).status_code == 200
        scan = seed_scan(registered_user["user_id"], trust_verdict="confident", leaf_likeness=0.8)
        client.get(f"/api/history/{scan['id']}/report.pdf", headers=headers)
        assert captured[:3] == [None, None, None]
        assert captured[3]["chemical_treatments"]

    def test_pdf_explains_uncertain_verdicts(self):
        from app.services.reports import _certainty_notes

        ambiguous = _certainty_notes(
            {"trust_verdict": "ambiguous", "prediction_set": ["Tomato___Late_blight", "Tomato___Early_blight"]}
        )
        assert "Tomato - Late Blight, Tomato - Early Blight" in ambiguous[0]
        assert "leaf-image check" in _certainty_notes({"trust_verdict": "unknown", "leaf_likeness": 0.01})[0]
        assert _certainty_notes({"trust_verdict": "confident"}) == []

    def test_scan_detail_exposes_leaf_likeness(self, client, registered_user):
        # The website's "not a leaf" check on stored scans depends on it.
        scan = seed_scan(registered_user["user_id"], leaf_likeness=0.05)
        body = client.get(f"/api/history/{scan['id']}", headers=registered_user["headers"]).json()
        assert body["leaf_likeness"] == 0.05

    def test_csv_neutralises_formulas(self, client, registered_user):
        seed_scan(registered_user["user_id"], notes="=HYPERLINK(\"http://evil\")")
        text = client.get("/api/history/export.csv", headers=registered_user["headers"]).text
        assert "'=HYPERLINK" in text
        assert "spread_risk_level" in text.splitlines()[0]


class TestProfile:
    def test_farm_location_can_be_cleared(self, client, registered_user):
        response = client.patch("/api/auth/me", headers=registered_user["headers"], json={"farm_location": None})
        assert response.status_code == 200
        assert response.json()["farm_location"] is None

    def test_omitted_fields_are_left_alone(self, client, registered_user):
        response = client.patch(
            "/api/auth/me", headers=registered_user["headers"], json={"full_name": "Renamed Farmer"}
        )
        assert response.json()["full_name"] == "Renamed Farmer"
        assert response.json()["farm_location"] == "Ludhiana,IN"

    def test_blank_name_rejected(self, client, registered_user):
        response = client.patch("/api/auth/me", headers=registered_user["headers"], json={"full_name": "   "})
        assert response.status_code == 422

    def test_crops_are_tidied(self, client, registered_user):
        response = client.patch(
            "/api/auth/me",
            headers=registered_user["headers"],
            json={"preferred_crops": [" Tomato ", "Tomato", "", "Potato"]},
        )
        assert response.json()["preferred_crops"] == ["Tomato", "Potato"]


class TestChangePassword:
    def _change(self, client, user, current, new):
        return client.post(
            "/api/auth/change-password",
            headers=user["headers"],
            json={"current_password": current, "new_password": new},
        )

    def test_wrong_current_password_is_400_not_401(self, client, registered_user):
        response = self._change(client, registered_user, "WrongPass1", "BrandNew2027")
        assert response.status_code == 400

    def test_weak_new_password_rejected(self, client, registered_user):
        assert self._change(client, registered_user, registered_user["password"], "nodigits").status_code == 422

    def test_same_password_rejected(self, client, registered_user):
        password = registered_user["password"]
        assert self._change(client, registered_user, password, password).status_code == 400

    def test_change_revokes_old_tokens(self, client, registered_user):
        response = self._change(client, registered_user, registered_user["password"], "BrandNew2027")
        assert response.status_code == 200
        fresh = {"Authorization": f"Bearer {response.json()['access_token']}"}

        assert client.get("/api/auth/me", headers=registered_user["headers"]).status_code == 401
        assert client.get("/api/auth/me", headers=fresh).status_code == 200

        old_login = client.post(
            "/api/auth/login", json={"email": registered_user["email"], "password": registered_user["password"]}
        )
        assert old_login.status_code == 401
        new_login = client.post("/api/auth/login", json={"email": registered_user["email"], "password": "BrandNew2027"})
        assert new_login.status_code == 200


class TestSessionValidity:
    def test_disabled_account_token_rejected(self, client, registered_user):
        asyncio.run(UserRepository(database).collection.update_one({"id": registered_user["user_id"]}, {"is_active": False}))
        assert client.get("/api/auth/me", headers=registered_user["headers"]).status_code == 401

    def test_deleted_account_token_rejected(self, client, registered_user):
        asyncio.run(UserRepository(database).collection.delete_one({"id": registered_user["user_id"]}))
        assert client.get("/api/history", headers=registered_user["headers"]).status_code == 401


class TestFeedbackPerScan:
    def test_reanswering_updates_instead_of_duplicating(self, client, registered_user):
        scan = seed_scan(registered_user["user_id"])
        headers = registered_user["headers"]
        client.post("/api/feedback", headers=headers, json={"prediction_id": scan["id"], "was_correct": True})
        client.post(
            "/api/feedback",
            headers=headers,
            json={"prediction_id": scan["id"], "was_correct": False,
                  "actual_class": "Tomato___Early_blight", "comment": "Concentric rings"},
        )
        summary = client.get("/api/feedback/summary").json()
        assert summary["total_feedback"] == 1
        assert summary["reported_incorrect"] == 1

        detail = client.get(f"/api/history/{scan['id']}", headers=headers).json()
        assert detail["feedback"] == {
            "was_correct": False, "actual_class": "Tomato___Early_blight", "comment": "Concentric rings",
        }

    def test_confirmation_drops_contradictory_correction(self, registered_user):
        document = asyncio.run(
            FeedbackRepository(database).save("p1", registered_user["user_id"], True, actual_class="Tomato___healthy")
        )
        assert document["actual_class"] is None

    def test_scan_detail_without_feedback(self, client, registered_user):
        scan = seed_scan(registered_user["user_id"], spread_risk_score=61.5, spread_risk_level="High")
        detail = client.get(f"/api/history/{scan['id']}", headers=registered_user["headers"]).json()
        assert detail["feedback"] is None
        assert detail["spread_risk_level"] == "High"


class TestDisplayNames:
    def test_classes_use_knowledge_base_names(self, client):
        payload = client.get("/api/predict/classes").json()
        for item in payload["classes"]:
            assert item["label"] == f"{item['crop']} - {item['disease']}"
            assert "Haunglongbing" not in item["label"]
            assert item["pathogen_type"] in {"fungal", "bacterial", "viral", "pest", "none", "unknown"}
        assert payload["crops"] == sorted({item["crop"] for item in payload["classes"]})

    def test_prediction_uses_knowledge_base_names(self, client, leaf_image_bytes, model_available):
        if not model_available:
            import pytest

            pytest.skip("No trained checkpoint available.")
        from app.services.knowledge import get_knowledge_base

        payload = client.post(
            "/api/predict", files={"file": ("leaf.jpg", leaf_image_bytes, "image/jpeg")}
        ).json()
        entry = get_knowledge_base().get(payload["class_name"])
        assert payload["crop"] == entry["crop"] and payload["disease"] == entry["disease"]
        assert payload["pathogen_type"] == entry["pathogen_type"]
        for candidate in payload["top_k"]:
            assert candidate["label"] == f"{candidate['crop']} - {candidate['disease']}"


def test_upload_dir_is_absolute():
    from app.core.config import settings

    assert Path(settings.upload_dir).is_absolute()
    assert Path(settings.model_checkpoint).is_absolute()
