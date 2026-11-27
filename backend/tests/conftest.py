"""Test fixtures: a TestClient with an isolated in-memory database."""

from __future__ import annotations

import os
from typing import Dict

import cv2
import numpy as np
import pytest

# Force a self-contained configuration before the app imports its settings.
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-used-in-production-0000")
os.environ.setdefault("ALLOW_MEMORY_FALLBACK", "true")
os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:1")  # unreachable on purpose
os.environ.setdefault("MONGODB_TIMEOUT_MS", "200")
os.environ.setdefault("OPENWEATHER_API_KEY", "")
os.environ.setdefault("STORE_UPLOADS", "true")
# The SPA catch-all is exercised separately on a throwaway app (test_api.TestFrontendServing).
os.environ.setdefault("SERVE_FRONTEND", "false")

from fastapi.testclient import TestClient  # noqa: E402

from app.db.mongo import MemoryCollection, database  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_database():
    """Every test starts from an empty store."""
    yield
    database.users = MemoryCollection("users")
    database.predictions = MemoryCollection("predictions")
    database.feedback = MemoryCollection("feedback")
    database.plots = MemoryCollection("plots")


@pytest.fixture
def leaf_image_bytes() -> bytes:
    """A synthetic diseased leaf, encoded as JPEG."""
    size = 320
    image = np.full((size, size, 3), (120, 120, 120), np.uint8)
    mask = np.zeros((size, size), np.uint8)
    cv2.ellipse(mask, (size // 2, size // 2), (105, 140), 0, 0, 360, 255, -1)
    image[mask > 0] = (50, 130, 60)

    rng = np.random.default_rng(0)
    for _ in range(9):
        y, x = rng.integers(90, 230, size=2)
        cv2.circle(image, (int(x), int(y)), int(rng.integers(8, 18)), (30, 45, 65), -1)
    image[mask == 0] = (120, 120, 120)

    ok, buffer = cv2.imencode(".jpg", image)
    assert ok
    return buffer.tobytes()


@pytest.fixture
def registered_user(client) -> Dict[str, str]:
    """Register a farmer and return credentials plus an auth header."""
    payload = {
        "email": "test.farmer@example.com",
        "password": "Harvest2026",
        "full_name": "Test Farmer",
        "farm_location": "Ludhiana,IN",
        "preferred_crops": ["Tomato"],
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    return {
        "email": payload["email"],
        "password": payload["password"],
        "token": token,
        "user_id": response.json()["user"]["id"],
        "headers": {"Authorization": f"Bearer {token}"},
    }


@pytest.fixture
def model_available(client) -> bool:
    return client.get("/api/health").json()["model_loaded"]
