"""Central settings. Process variables override the backend's private .env file."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy.engine import URL

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
load_dotenv(BACKEND_ROOT / ".env", override=False)


def _env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    DB_USER: str = os.getenv("DB_USER", "root")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_HOST: str = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_NAME: str = os.getenv("DB_NAME", "museum_audio_guide")

    @property
    def database_url(self) -> URL:
        # Passwords in .env are actual secrets, never pre-encoded URLs.
        return URL.create(
            "mysql+pymysql", username=self.DB_USER, password=self.DB_PASSWORD,
            host=self.DB_HOST, port=self.DB_PORT, database=self.DB_NAME,
            query={"charset": "utf8mb4"},
        )

    # --- JWT cho đăng nhập CMS (bảng admins/users) ---
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-me")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))

    # --- CORS: domain frontend được phép gọi API, cách nhau bởi dấu phẩy ---
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

    # Server-to-server only. Browsers always receive /api/tts/synthesize.
    TTS_SERVICE_URL: str = os.getenv("TTS_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
    TTS_TIMEOUT_SECONDS: float = float(os.getenv("TTS_TIMEOUT_SECONDS", "45"))
    TTS_MAX_CONCURRENT_REQUESTS: int = int(os.getenv("TTS_MAX_CONCURRENT_REQUESTS", "4"))
    LOGIN_MAX_ATTEMPTS: int = int(os.getenv("LOGIN_MAX_ATTEMPTS", "10"))
    LOGIN_WINDOW_SECONDS: int = int(os.getenv("LOGIN_WINDOW_SECONDS", "300"))

    ENV: str = os.getenv("ENV", "development").strip().lower()
    # Opaque, non-secret run identifier used by the Windows launcher to verify
    # its HTTP servers when Windows socket ownership queries are unavailable.
    DEMO_INSTANCE_ID: str = os.getenv("DEMO_INSTANCE_ID", "")
    SERVE_FRONTEND: bool = _env_bool("SERVE_FRONTEND")
    FRONTEND_DIST_DIR: Path = Path(os.getenv("FRONTEND_DIST_DIR", str(PROJECT_ROOT / "dist"))).resolve()
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")
    TRUSTED_HOSTS: str = os.getenv("TRUSTED_HOSTS", "localhost,127.0.0.1,[::1],testserver")

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def trusted_hosts_list(self) -> list[str]:
        hosts = [host.strip() for host in self.TRUSTED_HOSTS.split(",") if host.strip()]
        public_host = urlsplit(self.PUBLIC_BASE_URL).hostname
        if public_host and public_host not in hosts:
            hosts.append(public_host)
        return hosts

    def validate_production(self) -> None:
        if self.ENV != "production":
            return
        if len(self.SECRET_KEY.encode("utf-8")) < 32 or self.SECRET_KEY in {
            "dev-secret-change-me", "change-me", "change-this-secret-before-funnel",
        }:
            raise ValueError("Production requires a private, random SECRET_KEY of at least 32 bytes")
        if not self.DB_PASSWORD:
            raise ValueError("Production requires DB_PASSWORD in the private backend .env")
        if "*" in self.cors_origins_list or "*" in self.trusted_hosts_list:
            raise ValueError("Production CORS_ORIGINS and TRUSTED_HOSTS must use explicit origins/hosts")
        if self.PUBLIC_BASE_URL:
            public = urlsplit(self.PUBLIC_BASE_URL)
            if public.scheme != "https" or not public.hostname or public.path or public.query or public.fragment:
                raise ValueError("PUBLIC_BASE_URL must be an HTTPS origin without path/query")
        upstream = urlsplit(self.TTS_SERVICE_URL)
        if upstream.scheme != "http" or upstream.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Production TTS_SERVICE_URL must use a loopback HTTP service")
        if self.TTS_MAX_CONCURRENT_REQUESTS < 1 or self.TTS_TIMEOUT_SECONDS <= 0:
            raise ValueError("TTS timeout/concurrency must be positive")
        if self.ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive")


settings = Settings()
settings.validate_production()
