from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from app import events, models, models_quality, models_security  # noqa: F401
from app.config import BASE_DIR, get_settings
from app.db import Base, SessionLocal, engine
from app.logging_config import configure_logging
from app.routers import (
    admin,
    auth,
    ceo,
    doctor,
    health,
    health_extended,
    integration,
    patient,
    quality,
    support,
)
from app.security_controls import (
    csrf_token,
    global_api_limit,
    limiter,
    validate_csrf,
)
from app.services import ensure_bootstrap_data
from app.storage import storage


settings = get_settings()
configure_logging()
logger = logging.getLogger("endoscan.http")
REQUEST_COUNT = Counter(
    "endoscan_http_requests_total",
    "HTTP request count",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "endoscan_http_request_duration_seconds",
    "HTTP request duration",
    ["method", "path"],
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env != "production":
        Base.metadata.create_all(bind=engine)
    storage.ensure_ready()
    with SessionLocal() as db:
        ensure_bootstrap_data(db)
    logger.info("application_started", extra={"service": "backend", "status": "ready"})
    yield
    logger.info("application_stopped", extra={"service": "backend"})


app = FastAPI(
    title=settings.app_name,
    version="1.1.0",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    lifespan=lifespan,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_hosts)
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-API-Key",
        "X-Request-ID",
        "X-CSRF-Token",
        "X-Reauth-Token",
    ],
)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _secure_headers(response: Response) -> None:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'; object-src 'none'"
    )
    if settings.cookie_secure:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains; preload"
        )


@app.middleware("http")
async def security_metrics_and_logging(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()
    response: Response
    try:
        if request.url.path.startswith(settings.api_prefix):
            result = limiter.consume(
                f"api-ip:{_client_ip(request)}",
                global_api_limit(),
                60,
            )
            if not result.allowed:
                response = JSONResponse(
                    status_code=429,
                    content={"detail": "Request limit exceeded. Try again later."},
                    headers={"Retry-After": str(result.retry_after)},
                )
            else:
                validate_csrf(request)
                response = await call_next(request)
        else:
            response = await call_next(request)
    except HTTPException as exc:
        response = JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=exc.headers,
        )
    except Exception:
        logger.exception(
            "request_failed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "error_code": "UNHANDLED_ERROR",
            },
        )
        response = JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error",
                "request_id": request_id,
            },
        )
    duration = time.perf_counter() - started
    duration_ms = round(duration * 1000, 2)
    REQUEST_LATENCY.labels(request.method, request.url.path).observe(duration)
    REQUEST_COUNT.labels(
        request.method, request.url.path, str(response.status_code)
    ).inc()
    logger.info(
        "request_completed",
        extra={
            "request_id": request_id,
            "user_id": getattr(request.state, "user_id", None),
            "user_role": getattr(request.state, "user_role", None),
            "ip_address": _client_ip(request),
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "user_agent": request.headers.get("user-agent", "")[:500],
            "request_size": request.headers.get("content-length"),
            "error_code": None
            if response.status_code < 400
            else f"HTTP_{response.status_code}",
        },
    )
    response.headers["X-Request-ID"] = request_id
    _secure_headers(response)
    if not request.cookies.get("csrf_token"):
        response.set_cookie(
            "csrf_token",
            csrf_token(),
            httponly=False,
            secure=settings.cookie_secure,
            samesite=settings.cookie_samesite,
            path="/",
        )
    return response


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.error(
        "database_request_failed",
        extra={
            "request_id": getattr(request.state, "request_id", None),
            "method": request.method,
            "path": request.url.path,
            "status": 500,
            "error_code": "DATABASE_ERROR",
        },
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "request_id": getattr(request.state, "request_id", None),
        },
    )


api_prefix = settings.api_prefix
app.include_router(auth.router, prefix=api_prefix)
app.include_router(ceo.router, prefix=api_prefix)
app.include_router(admin.router, prefix=api_prefix)
app.include_router(doctor.router, prefix=api_prefix)
app.include_router(patient.router, prefix=api_prefix)
app.include_router(support.router, prefix=api_prefix)
app.include_router(integration.router, prefix=api_prefix)
app.include_router(quality.doctor_router, prefix=api_prefix)
app.include_router(quality.ceo_router, prefix=api_prefix)
app.include_router(health.router)
app.include_router(health_extended.router)


@app.get("/metrics", include_in_schema=False)
def metrics():
    if not settings.prometheus_enabled:
        return Response(status_code=404)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


web_dir = BASE_DIR / "web"
if web_dir.exists():
    app.mount("/assets", StaticFiles(directory=web_dir / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def web_app():
    index = web_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"name": settings.app_name, "status": "ready"})


@app.get("/{path:path}", include_in_schema=False)
def spa_fallback(path: str):
    if path.startswith(("api/", "health/", "metrics")):
        return JSONResponse(status_code=404, content={"detail": "Not found"})
    index = web_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse(status_code=404, content={"detail": "Not found"})
