from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone

from app.config import get_settings


settings = get_settings()
LOG_FIELDS = (
    "request_id",
    "clinic_id",
    "actor_id",
    "user_id",
    "user_role",
    "action",
    "status",
    "method",
    "path",
    "duration_ms",
    "ip_address",
    "user_agent",
    "request_size",
    "error_code",
)


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": getattr(record, "service", "backend"),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in LOG_FIELDS:
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            if settings.app_env == "production":
                payload["exception"] = record.exc_info[0].__name__
            else:
                payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=True, default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


logger = logging.getLogger("endoscan")
