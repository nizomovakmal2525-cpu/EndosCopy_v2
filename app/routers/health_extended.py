from __future__ import annotations

from fastapi import APIRouter, Depends
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.storage import storage
from app.tasks import celery_app


router = APIRouter(prefix="/health", tags=["health"])
settings = get_settings()


def result(status: str, **details):
    return {"status": status, **details}


@router.get("/db")
def database_health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return result(
        "ok",
        service="postgresql"
        if settings.database_url.startswith("postgres")
        else "sqlite",
    )


@router.get("/redis")
def redis_health():
    client = Redis.from_url(
        settings.redis_url, socket_connect_timeout=2, socket_timeout=2
    )
    client.ping()
    return result("ok", service="redis")


@router.get("/storage")
def storage_health():
    storage.ensure_ready()
    return result("ok", service=settings.storage_backend)


@router.get("/worker")
def worker_health():
    if settings.celery_task_always_eager:
        return result("ok", service="celery", mode="eager")
    replies = celery_app.control.ping(timeout=2)
    return result(
        "ok" if replies else "degraded", service="celery", workers=len(replies or [])
    )


@router.get("/full")
def full_health(db: Session = Depends(get_db)):
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "failed"
    try:
        Redis.from_url(
            settings.redis_url, socket_connect_timeout=2, socket_timeout=2
        ).ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "failed"
    try:
        storage.ensure_ready()
        checks["storage"] = "ok"
    except Exception:
        checks["storage"] = "failed"
    checks["worker"] = "eager" if settings.celery_task_always_eager else "external"
    return result(
        "ok" if all(value != "failed" for value in checks.values()) else "degraded",
        checks=checks,
    )
