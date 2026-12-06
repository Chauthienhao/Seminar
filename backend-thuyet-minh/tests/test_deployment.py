"""Deployment contract tests use an isolated SQLite database, never the museum DB."""
import importlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from core.config import settings
from core.database import Base, get_db
from core.security import hash_password
from domain.entities import User


@pytest.fixture
def deployed_app(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>museum-test</title>", encoding="utf-8")
    (dist / "assets").mkdir()
    (dist / "assets" / "app.js").write_text("console.log('museum')", encoding="utf-8")
    monkeypatch.setattr(settings, "SERVE_FRONTEND", True)
    monkeypatch.setattr(settings, "FRONTEND_DIST_DIR", dist)
    monkeypatch.setattr(settings, "ENV", "production")
    monkeypatch.setattr(settings, "TRUSTED_HOSTS", "testserver,127.0.0.1,museum.example.ts.net")
    monkeypatch.setattr(settings, "CORS_ORIGINS", "")
    monkeypatch.setattr(settings, "DEMO_INSTANCE_ID", "isolated-test-run")
    module = importlib.reload(importlib.import_module("main"))
    engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        db.add(User(id="test-admin", username="demo-test-admin", role="SUPER_ADMIN",
                    password_hash=hash_password("Isolated-test-password-729!")))
        db.commit()

    def override_db():
        with sessions() as db:
            yield db

    module.app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(module, "engine", engine)
    yield module.app
    module.app.dependency_overrides.clear()
    engine.dispose()


def test_spa_deep_links_reserved_paths_and_production_headers(deployed_app):
    with TestClient(deployed_app) as browser:
        for path in ("/", "/admin", "/admin/artifacts", "/q/MUSEUM-01", "/q/hv_101.01", "/diem/hv_101.01"):
            response = browser.get(path, headers={"Accept": "text/html"})
            assert response.status_code == 200, (path, response.text)
            assert "museum-test" in response.text
            assert response.headers["cache-control"] == "no-cache"
        assert browser.get("/assets/app.js").status_code == 200
        for path in ("/api/unknown", "/uploads/missing.png", "/assets/missing.js", "/.env", "/docs", "/openapi.json"):
            assert browser.get(path, headers={"Accept": "text/html"}).status_code == 404
        assert browser.get("/api/health", headers={"Host": "attacker.example"}).status_code == 400
        response = browser.get("/api/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-demo-instance"] == "isolated-test-run"
        assert browser.get("/api/rooms", headers={"Origin": "https://attacker.example"}).headers.get("access-control-allow-origin") is None


def test_two_devices_login_crud_share_database_and_unauthorized_access(deployed_app):
    with TestClient(deployed_app) as admin, TestClient(deployed_app) as visitor:
        assert visitor.get("/api/admin/me").status_code == 401
        assert visitor.post("/api/admin/rooms", json={"code": "FORBIDDEN", "name_vi": "No", "name_en": "No"}).status_code == 401
        assert visitor.get("/api/admin/me", headers={"Authorization": "Bearer fake"}).status_code == 401
        assert admin.post("/api/admin/login", json={"username": "demo-test-admin", "password": "wrong"}).status_code == 401
        login = admin.post("/api/admin/login", json={"username": "demo-test-admin", "password": "Isolated-test-password-729!"})
        assert login.status_code == 200
        admin.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        assert admin.get("/api/admin/me").status_code == 200

        room = admin.post("/api/admin/rooms", json={"code": "TEST-ROOM", "name_vi": "Phong test", "name_en": "Test room"})
        assert room.status_code == 201, room.text
        room_id = room.json()["id"]
        assert any(item["id"] == room_id for item in visitor.get("/api/rooms").json())
        assert admin.put(f"/api/admin/rooms/{room_id}", json={"name_vi": "Updated room"}).status_code == 200
        assert next(item for item in visitor.get("/api/rooms").json() if item["id"] == room_id)["name_vi"] == "Updated room"

        poi = admin.post("/api/admin/pois", json={"code": "TEST-POI", "room_id": room_id, "name_vi": "Diem test", "name_en": "Test POI"})
        assert poi.status_code == 201, poi.text
        poi_id = poi.json()["id"]
        artifact = admin.post("/api/admin/artifacts", json={"code": "TEST-ARTIFACT", "poi_id": poi_id,
            "image_url": "/uploads/rooms/test.png", "translations": [{"language_code": "vi", "title": "Hien vat test", "transcript": "Xin chao bao tang"}]})
        assert artifact.status_code == 201, artifact.text
        artifact_id = artifact.json()["id"]
        detail = visitor.get(f"/api/artifacts/{artifact_id}").json()
        assert detail["translation"]["audio_url"].startswith("/api/tts/synthesize?")
        assert detail["image_url"] == "/uploads/rooms/test.png"
        assert admin.put(f"/api/admin/artifacts/{artifact_id}", json={"period": "Updated period"}).status_code == 200
        assert visitor.get(f"/api/artifacts/{artifact_id}").json()["period"] == "Updated period"
        assert visitor.get("/api/pois/lookup/TEST-POI").json()["artifacts"][0]["id"] == artifact_id

        tour = admin.post("/api/admin/tours", json={"title_vi": "Tour test", "title_en": "Test tour", "poi_ids_in_order": [poi_id]})
        assert tour.status_code == 201, tour.text
        tour_id = tour.json()["id"]
        assert visitor.get(f"/api/tours/{tour_id}").status_code == 200
        assert admin.put(f"/api/admin/tours/{tour_id}", json={"title_vi": "Updated tour"}).status_code == 200
        assert visitor.get(f"/api/tours/{tour_id}").json()["title"] == "Updated tour"
        assert admin.delete(f"/api/admin/tours/{tour_id}").status_code == 204
        assert visitor.get(f"/api/tours/{tour_id}").status_code == 404
        assert admin.delete(f"/api/admin/artifacts/{artifact_id}").status_code == 204
        assert visitor.get(f"/api/artifacts/{artifact_id}").status_code == 404
        assert admin.delete(f"/api/admin/pois/{poi_id}").status_code == 204
        assert admin.delete(f"/api/admin/rooms/{room_id}").status_code == 204
        assert visitor.get("/api/rooms").json() == []

        # Logout currently clears the browser's JWT; subsequent requests carry none.
        admin.headers.pop("Authorization")
        assert admin.get("/api/admin/me").status_code == 401
