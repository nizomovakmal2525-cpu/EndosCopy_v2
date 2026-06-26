from __future__ import annotations

import time
from datetime import datetime, timezone

from celery import Celery

from app.ai import doctor_support
from app.config import get_settings
from app.db import SessionLocal
from app.models import AIRequest, Analysis, AnalysisStatus, ImageAsset, WebhookEvent
from app.providers import get_ai_provider
from app.storage import storage


settings = get_settings()
celery_app = Celery("endoscan", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_always_eager=settings.celery_task_always_eager,
    task_eager_propagates=True,
    task_track_started=True,
    task_time_limit=settings.ai_timeout_seconds + 15,
    task_soft_time_limit=settings.ai_timeout_seconds,
)


@celery_app.task(
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    max_retries=3,
)
def run_doctor_analysis(
    self,
    analysis_id: int,
    age: int | None = None,
    gender: str | None = None,
):
    started = time.perf_counter()
    db = SessionLocal()
    request_log: AIRequest | None = None
    try:
        analysis = db.get(Analysis, analysis_id)
        if not analysis:
            return
        image = db.get(ImageAsset, analysis.image_id)
        if not image:
            raise RuntimeError("Analysis image is missing")
        provider = get_ai_provider()
        analysis.status = AnalysisStatus.PROCESSING
        request_log = AIRequest(
            clinic_id=analysis.clinic_id,
            requested_by=analysis.doctor_id,
            patient_id=analysis.patient_id,
            analysis_id=analysis.id,
            ai_type="DOCTOR_IMAGE_ANALYSIS",
            provider=provider.name if provider else "SAFE_FALLBACK",
            model_name=provider.model if provider else settings.active_ai_model,
            status="PROCESSING",
            prompt_version="doctor-v1",
        )
        db.add(request_log)
        db.commit()
        with storage.materialize(image.storage_key) as image_path:
            from trained_model.search import search

            clip_result = search(image_path)
        if "error" in clip_result:
            raise RuntimeError(clip_result["error"])
        result = doctor_support(clip_result, age, gender)
        analysis.ai_label = str(clip_result.get("disease"))
        analysis.ai_confidence = float(clip_result.get("confidence", 0))
        analysis.ai_result = result.model_dump(mode="json")
        analysis.risk_level = result.risk_level
        analysis.status = AnalysisStatus.COMPLETED
        request_log.status = "SUCCESS"
        request_log.response_received_at = datetime.now(timezone.utc)
        request_log.latency_ms = int((time.perf_counter() - started) * 1000)
        db.add(
            WebhookEvent(
                clinic_id=analysis.clinic_id,
                event_type="analysis.completed",
                payload={
                    "analysis_id": analysis.id,
                    "external_id": analysis.external_id,
                },
            )
        )
        db.commit()
    except Exception as exc:
        analysis = db.get(Analysis, analysis_id)
        if analysis:
            analysis.status = AnalysisStatus.FAILED
            analysis.failure_reason = str(exc)[:1000]
            db.add(
                WebhookEvent(
                    clinic_id=analysis.clinic_id,
                    event_type="analysis.failed",
                    payload={"analysis_id": analysis.id, "error": str(exc)[:500]},
                )
            )
        if request_log:
            request_log.status = "FAILED"
            request_log.error_message = str(exc)[:1000]
            request_log.response_received_at = datetime.now(timezone.utc)
            request_log.latency_ms = int((time.perf_counter() - started) * 1000)
        db.commit()
        raise
    finally:
        db.close()
