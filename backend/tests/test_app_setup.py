"""Settings parsing and serving the built frontend from the API process."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import BACKEND_DIR, Settings
from app.main import mount_frontend


class TestSettings:
    def test_comma_separated_lists_from_env(self, monkeypatch):
        """The format documented in .env.example must actually parse."""
        monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, http://example.org")
        monkeypatch.setenv("ALLOWED_IMAGE_TYPES", "image/jpeg,image/png")
        settings = Settings()
        assert settings.cors_origins == ["http://localhost:5173", "http://example.org"]
        assert settings.allowed_image_types == ["image/jpeg", "image/png"]

    def test_relative_paths_are_anchored_to_backend(self, monkeypatch):
        monkeypatch.setenv("UPLOAD_DIR", "./some-uploads")
        monkeypatch.setenv("MODEL_CHECKPOINT_FALLBACKS", "../ml/runs/a/best.pt,/abs/b.pt")
        settings = Settings()
        assert Path(settings.upload_dir) == (BACKEND_DIR / "some-uploads").resolve()
        assert Path(settings.model_checkpoint_fallbacks[0]) == (BACKEND_DIR.parent / "ml/runs/a/best.pt").resolve()
        assert Path(settings.model_checkpoint_fallbacks[1]).is_absolute()


class TestFrontendServing:
    def _app(self, tmp_path: Path):
        dist = tmp_path / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<html>spa</html>", encoding="utf-8")
        (dist / "assets" / "app.js").write_text("console.log('app')", encoding="utf-8")
        (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
        (tmp_path / "secret.txt").write_text("top secret", encoding="utf-8")

        application = FastAPI()

        @application.get("/api/ping")
        async def ping() -> dict:
            return {"ok": True}

        assert mount_frontend(application, dist) is True
        return TestClient(application)

    def test_spa_routes_and_assets(self, tmp_path):
        client = self._app(tmp_path)
        assert client.get("/").text == "<html>spa</html>"
        assert client.get("/history/abc123").text == "<html>spa</html>"
        assert client.get("/assets/app.js").text == "console.log('app')"
        assert client.get("/favicon.svg").text == "<svg/>"

    def test_api_routes_win_and_unknown_api_paths_404(self, tmp_path):
        client = self._app(tmp_path)
        assert client.get("/api/ping").json() == {"ok": True}
        response = client.get("/api/does-not-exist")
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/json")

    def test_no_path_traversal(self, tmp_path):
        client = self._app(tmp_path)
        for path in ("/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"):
            assert "top secret" not in client.get(path).text

    def test_missing_build_is_skipped(self, tmp_path):
        assert mount_frontend(FastAPI(), tmp_path / "nothing-here") is False
