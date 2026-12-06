import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)


class Settings:
    CORS_ORIGINS: str = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000",
    )
    CACHE_MAX_ITEMS: int = int(os.getenv("CACHE_MAX_ITEMS", "200"))
    CACHE_MAX_BYTES: int = int(os.getenv("CACHE_MAX_BYTES", str(32 * 1024 * 1024)))
    NETWORK_TIMEOUT_SECONDS: float = float(os.getenv("TTS_NETWORK_TIMEOUT_SECONDS", "15"))
    ENV: str = os.getenv("ENV", "development")
    DEMO_INSTANCE_ID: str = os.getenv("DEMO_INSTANCE_ID", "")

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
