from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.providers.base import AIProvider
from app.providers.gemini import GeminiProvider
from app.providers.openai import OpenAIProvider


@lru_cache
def get_ai_provider() -> AIProvider | None:
    settings = get_settings()
    if settings.ai_provider == "gemini":
        return GeminiProvider(settings) if settings.gemini_api_key else None
    return OpenAIProvider(settings) if settings.openai_api_key else None
