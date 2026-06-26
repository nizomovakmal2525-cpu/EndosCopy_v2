# AI Providers

The application uses a provider-neutral structured-output interface.

## Gemini

```env
AI_PROVIDER=gemini
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-2.5-flash
```

## OpenAI

After enabling billing and creating a project API key:

```env
AI_PROVIDER=openai
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-5-mini
OPENAI_ORGANIZATION=
OPENAI_PROJECT=
```

Restart backend and workers after changing the provider. Database schemas, prompt
versions, safety validation, quality evaluation and frontend APIs remain unchanged.
Every AI request stores provider, model and prompt version for comparison.
