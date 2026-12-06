"""
Điểm khởi chạy FastAPI. Chạy dev: uvicorn main:app --reload --port 8000
"""
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.routers import admin, tts, visitor
from core.config import settings
from core.database import engine
from services.upload_service import UPLOAD_ROOT

logger = logging.getLogger(__name__)
is_production = settings.ENV == "production"

app = FastAPI(
    title="Museum Audio Guide API",
    description="Backend cho hệ thống thuyết minh tự động đa ngôn ngữ — Bảo tàng TP.HCM",
    version="0.1.0",
    docs_url=None if is_production else "/docs",
    redoc_url=None if is_production else "/redoc",
    openapi_url=None if is_production else "/openapi.json",
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts_list)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(visitor.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(tts.router, prefix="/api")


@app.middleware("http")
async def response_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.DEMO_INSTANCE_ID and request.url.path in {"/api/health", "/api/ready"}:
        response.headers["X-Demo-Instance"] = settings.DEMO_INSTANCE_ID
    if request.url.path.startswith("/api/"):
        # Each device reads current shared database values, including after CMS edits.
        response.headers.setdefault("Cache-Control", "no-store")
    if is_production and request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    # SQLAlchemy exceptions can contain SQL parameters and connection details.
    logger.error("Database operation failed (%s)", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Database temporarily unavailable"})

# Ảnh admin tải lên: file trong backend-thuyet-minh/uploads/ được mở qua đường dẫn /uploads/...
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_ROOT), name="uploads")


@app.get("/api/health", tags=["health"])
def health_check():
    """Dùng cho load balancer / CI health-check sau khi deploy."""
    return {"status": "ok"}


@app.get("/api/ready", tags=["health"])
def readiness_check():
    """Read-only readiness; never returns database credentials or account details."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        if settings.SERVE_FRONTEND and not (settings.FRONTEND_DIST_DIR / "index.html").is_file():
            return JSONResponse(status_code=503, content={"status": "not_ready"})
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "not_ready"})
    return {"status": "ready"}


class FrontendFiles(StaticFiles):
    """Serve only the production build, with React Router deep-link fallback."""

    async def get_response(self, path, scope):
        path = path.replace("\\", "/")
        if path == ".":
            path = ""
        parts = path.strip("/").split("/")
        # Missing API/media and sensitive paths must never return index.html.
        if parts[0] in {"api", "uploads", "docs", "redoc", "openapi.json"} or any(
            part.startswith(".") for part in parts if part
        ):
            raise HTTPException(status_code=404)
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            response = None
        if response is None or response.status_code == 404:
            accepts_html = "text/html" in dict(scope.get("headers", [])).get(b"accept", b"").decode()
            # POI codes may include dots; route shape, not file suffix, decides
            # whether a missing resource is a React Router navigation.
            spa_route = (
                path.strip("/") in {"", "tra-cuu-hien-vat", "ban-do", "bo-suu-tap"}
                or parts[0] == "admin"
                or (len(parts) == 2 and parts[0] in {"q", "diem", "hien-vat"})
            )
            if scope["method"] not in {"GET", "HEAD"} or not spa_route or not accepts_html:
                raise HTTPException(status_code=404)
            response = await super().get_response("index.html", scope)
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers["Cache-Control"] = "no-cache"
        return response


if settings.SERVE_FRONTEND:
    # A missing build is a startup error instead of an apparently healthy empty demo.
    if not (settings.FRONTEND_DIST_DIR / "index.html").is_file():
        raise RuntimeError("Frontend build missing. Run npm run build before starting the demo.")
    app.mount("/", FrontendFiles(directory=settings.FRONTEND_DIST_DIR, html=True), name="frontend")
