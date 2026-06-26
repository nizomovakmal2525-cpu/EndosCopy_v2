# EndoScan AI

Closed, multi-clinic medical SaaS for doctor-assisted endoscopy analysis, secure
doctor-patient communication, patient safety guidance and clinical AI quality monitoring.

## Architecture

- Modular FastAPI monolith with versioned APIs
- PostgreSQL in production, SQLite for local development
- Redis and Celery for asynchronous AI work
- MinIO for private images and generated documents
- Gemini active by default, OpenAI available through the same provider interface
- Nginx TLS reverse proxy plus Prometheus, Alertmanager, Grafana and Loki
- CEO -> Clinic Admin -> Doctor -> Patient account hierarchy
- No public registration

## Local Development

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload
```

Development defaults use SQLite, local private storage and eager Celery tasks.

## Production

1. Copy `.env.production.example` to `.env.production`.
2. Generate strong secrets, database role passwords and `AGE_RECIPIENT`.
3. Put TLS certs in `deploy/nginx/certs`.
4. Set Gemini or OpenAI credentials.
5. Run `docker compose --env-file .env.production up -d --build`.
6. Complete `docs/PRODUCTION_CHECKLIST.md`.

Do not use real patient data until legal/privacy review, restore testing, security
testing and clinical pilot acceptance are complete.
