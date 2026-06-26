from __future__ import annotations

from openai import OpenAI

from app.config import Settings
from app.providers.base import AIProvider, SchemaT


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, settings: Settings):
        self.model = settings.openai_model
        self.client = OpenAI(
            api_key=settings.openai_api_key,
            organization=settings.openai_organization or None,
            project=settings.openai_project or None,
            timeout=settings.ai_timeout_seconds,
        )

    def generate_structured(self, prompt: str, schema: type[SchemaT]) -> SchemaT:
        response = self.client.responses.parse(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": "Return only data matching the requested structured schema.",
                },
                {"role": "user", "content": prompt},
            ],
            text_format=schema,
        )
        if response.output_parsed is None:
            raise RuntimeError("OpenAI returned no structured output")
        return schema.model_validate(response.output_parsed)
