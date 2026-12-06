"""Public deployment regressions. No live database or Internet is required."""
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient

from api import dependencies
from api.routers import admin, tts
from core.config import Settings
from core.database import get_db
from core.exceptions import InvalidCredentialsError
from core.rate_limit import RequestLimiter
from core.security import create_access_token, hash_password, verify_password
from domain.schemas import LoginRequest
from services.audio_service import AudioService


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(admin.router, prefix="/api")
    app.include_router(tts.router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: object()
    with TestClient(app) as client:
        yield client


def test_database_password_special_characters_are_not_reinterpreted():
    config = Settings()
    config.DB_PASSWORD = "literal:@/secret%?#"
    assert config.database_url.password == config.DB_PASSWORD
    assert config.database_url.database == config.DB_NAME


def test_production_rejects_weak_secret_and_non_loopback_tts():
    config = Settings()
    config.ENV = "production"
    config.SECRET_KEY = "change-me"
    with pytest.raises(ValueError, match="SECRET_KEY"):
        config.validate_production()
    config.SECRET_KEY = "a" * 64
    config.DB_PASSWORD = "test-only"
    config.CORS_ORIGINS = ""
    config.PUBLIC_BASE_URL = ""
    config.TTS_SERVICE_URL = "https://external.invalid"
    with pytest.raises(ValueError, match="loopback"):
        config.validate_production()


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/admin/me"),
    ("GET", "/api/admin/artifacts"),
    ("POST", "/api/admin/rooms"),
    ("PUT", "/api/admin/pois/unknown"),
    ("DELETE", "/api/admin/tours/unknown"),
    ("POST", "/api/admin/uploads/image"),
])
def test_protected_cms_routes_reject_missing_token(client, method, path):
    response = client.request(method, path)
    assert response.status_code == 401


def test_revoked_database_role_overrides_valid_token_claim(monkeypatch):
    user = SimpleNamespace(id="user-id", role="REVOKED")
    monkeypatch.setattr(dependencies, "UserRepository", lambda db: SimpleNamespace(get_by_id=lambda user_id: user))
    token = create_access_token("user-id", {"role": "SUPER_ADMIN"})
    with pytest.raises(HTTPException) as error:
        dependencies.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), object())
    assert error.value.status_code == 403


def test_login_throttle_prevents_repeated_password_attempts(client, monkeypatch):
    def reject(payload):
        raise InvalidCredentialsError("Invalid credentials")
    monkeypatch.setattr(admin, "_login_limiter", RequestLimiter(2, 60))
    monkeypatch.setattr(admin, "AuthService", lambda db: SimpleNamespace(login=reject))
    credentials = {"username": "test", "password": "incorrect"}
    assert client.post("/api/admin/login", json=credentials).status_code == 401
    assert client.post("/api/admin/login", json=credentials).status_code == 401
    response = client.post("/api/admin/login", json=credentials)
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_bcrypt_does_not_silently_truncate_passwords():
    hashed = hash_password("correct horse battery staple")
    assert verify_password("correct horse battery staple", hashed)
    assert not verify_password("incorrect", hashed)
    assert not verify_password("a" * 73, hashed)
    with pytest.raises(ValueError):
        hash_password("a" * 73)
    with pytest.raises(ValueError):
        LoginRequest(username="tester", password="ả" * 30)


def test_audio_fallback_url_is_relative_and_preserves_unicode():
    translation = SimpleNamespace(
        id="translation-id", language_code="vi", title="Hiện vật", transcript="Lịch sử Sài Gòn",
        audio_url=None, audio_duration=None,
    )
    audio = AudioService.__new__(AudioService)._resolve_audio(translation)
    assert audio.audio_url.startswith("/api/tts/synthesize?text=")
    assert "localhost" not in audio.audio_url
    assert "%" in audio.audio_url
    assert audio.audio_source == "tts"


def mock_upstream(monkeypatch, handler):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(tts.httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    monkeypatch.setattr(tts, "_limiter", RequestLimiter(100, 60))


def test_tts_proxy_returns_mp3_from_fixed_internal_upstream(client, monkeypatch):
    def handler(request):
        assert request.url.host in {"localhost", "127.0.0.1"}
        assert request.url.path == "/synthesize"
        assert request.url.params["text"] == "Xin chào"
        return httpx.Response(200, content=b"ID3-test-audio", headers={"Content-Type": "audio/mpeg"})
    mock_upstream(monkeypatch, handler)
    response = client.get("/api/tts/synthesize", params={"text": "Xin chào", "lang": "vi"})
    assert response.status_code == 200
    assert response.content == b"ID3-test-audio"
    assert response.headers["content-type"] == "audio/mpeg"


def test_tts_proxy_hides_internal_failure_details(client, monkeypatch):
    def handler(request):
        raise httpx.ConnectError("secret localhost stack trace", request=request)
    mock_upstream(monkeypatch, handler)
    response = client.get("/api/tts/synthesize", params={"text": "hello"})
    assert response.status_code == 502
    assert "localhost" not in response.text
    assert "secret" not in response.text


def test_tts_proxy_rejects_non_audio_and_oversized_input(client, monkeypatch):
    mock_upstream(monkeypatch, lambda request: httpx.Response(200, text="private debug output"))
    assert client.get("/api/tts/synthesize", params={"text": "hello"}).status_code == 502
    assert client.get("/api/tts/synthesize", params={"text": "x" * 2001}).status_code == 422
    assert client.get("/api/tts/synthesize", params={"text": "hello", "lang": "unsupported"}).status_code == 422
