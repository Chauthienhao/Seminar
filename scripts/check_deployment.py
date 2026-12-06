"""Local deployment checks; never prints credentials or database connection strings."""
from __future__ import annotations

import argparse
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend-thuyet-minh"
sys.path.insert(0, str(BACKEND))


def configure_env(public_url: str | None, tts_port: int) -> None:
    from dotenv import dotenv_values, set_key

    env_path = BACKEND / ".env"
    if not env_path.is_file():
        raise ValueError("Create backend-thuyet-minh/.env from its .env.example and set your existing DB credentials first")
    values = dotenv_values(env_path)
    updates = {
        "ENV": "production", "SERVE_FRONTEND": "true", "CORS_ORIGINS": "",
        "TTS_SERVICE_URL": f"http://127.0.0.1:{tts_port}",
        "TRUSTED_HOSTS": "localhost,127.0.0.1,[::1]",
    }
    key = values.get("SECRET_KEY") or ""
    if len(key.encode("utf-8")) < 32 or key in {
        "dev-secret-change-me", "change-me", "change-this-secret-before-funnel",
    }:
        updates["SECRET_KEY"] = secrets.token_urlsafe(48)
    if public_url:
        parsed = urlsplit(public_url)
        hostname = parsed.hostname or ""
        if (parsed.scheme != "https" or not hostname.endswith(".ts.net")
                or parsed.username or parsed.password or parsed.port not in (None, 443)
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment
                or not re.fullmatch(r"[a-z0-9.-]+", hostname)):
            raise ValueError("PublicUrl must be the real HTTPS .ts.net origin from Tailscale (no path/query)")
        updates["PUBLIC_BASE_URL"] = f"https://{hostname}"
    for name, value in updates.items():
        set_key(str(env_path), name, value, quote_mode="always")
    print("Private production environment updated; DB credentials preserved; no secrets printed.")


def check(publish: bool) -> None:
    from sqlalchemy import text
    from core.config import settings
    from core.database import SessionLocal, engine

    if settings.ENV != "production" or not settings.SERVE_FRONTEND:
        raise ValueError("Run Initialize-LocalDemo.ps1 to enable production frontend serving")
    if settings.cors_origins_list:
        raise ValueError("Same-origin demo requires empty CORS_ORIGINS")
    settings.validate_production()
    if not (settings.FRONTEND_DIST_DIR / "index.html").is_file():
        raise ValueError("Frontend build missing; run npm run build")
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    print("PASS: production settings, frontend build and local database connection.")
    if not publish:
        return
    from core.security import verify_password
    from domain.entities import User

    with SessionLocal() as session:
        admins = session.query(User).all()
        if not admins or not any(admin.role == "SUPER_ADMIN" for admin in admins):
            raise ValueError("Create a SUPER_ADMIN account with create_admin.py before publishing")
        defaults = ("Admin@123", "admin123", "admin", "123456", "password")
        for admin in admins:
            if admin.role not in {"SUPER_ADMIN", "STAFF"}:
                raise ValueError("An admin account has an unsupported role; fix it before publishing")
            if not re.fullmatch(r"\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}", admin.password_hash or ""):
                raise ValueError("An admin account has a placeholder/invalid password hash; reset it before publishing")
            if any(verify_password(password, admin.password_hash) for password in defaults):
                raise ValueError("A default admin password is still active. Run create_admin.py interactively with a unique password before publishing")
    print("PASS: protected admin accounts have valid roles and no known default passwords.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configure-env", action="store_true")
    parser.add_argument("--public-url")
    parser.add_argument("--tts-port", type=int, default=8001)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    try:
        if not 1 <= args.tts_port <= 65535:
            raise ValueError("TTS port must be between 1 and 65535")
        if args.configure_env:
            configure_env(args.public_url, args.tts_port)
        else:
            check(args.publish)
        return 0
    except Exception as exc:
        # SQLAlchemy/PyMySQL errors can include SQL/connection details. Never echo them.
        safe_types = (ValueError, FileNotFoundError)
        if type(exc) in safe_types:
            print(f"FAIL: {exc}", file=sys.stderr)
        else:
            print(f"FAIL: {type(exc).__name__}; inspect private local configuration/database service (details suppressed)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
