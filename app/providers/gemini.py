from __future__ import annotations

import json

from google import genai

from app.config import Settings
from app.providers.base import AIProvider, SchemaT


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, settings: Settings):
        self.model = settings.gemini_model
        self.client = genai.Client(api_key=settings.gemini_api_key)

    def generate_structured(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": schema,
            },
        )
        if response.parsed is not None:
            return schema.model_validate(response.parsed)
        return schema.model_validate(json.loads(response.text or "{}"))
