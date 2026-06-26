from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_openai_can_be_selected_without_code_changes():
    settings = Settings(
        ai_provider="openai",
        openai_api_key="test-key",
        openai_model="gpt-5-mini",
    )
    assert settings.ai_provider == "openai"
    assert settings.active_ai_model == "gpt-5-mini"


def test_unknown_provider_is_rejected():
    with pytest.raises(ValidationError):
        Settings(ai_provider="unknown")
