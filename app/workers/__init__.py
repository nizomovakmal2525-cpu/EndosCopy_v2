from app.tasks import celery_app
from app import event_tasks  # noqa: F401


celery_app.conf.beat_schedule = {
    "process-domain-events-every-10-seconds": {
        "task": "app.event_tasks.process_domain_events",
        "schedule": 10.0,
    }
}

__all__ = ["celery_app"]
