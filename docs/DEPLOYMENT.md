# Deployment

## Production Topology

Single-server production runs:

- Nginx TLS reverse proxy
- Frontend
- FastAPI backend
- Celery worker and beat
- PostgreSQL
- Redis
- MinIO
- ClamAV
- Prometheus, Alertmanager, Grafana, Loki and Promtail
- Node, PostgreSQL, Redis and Celery exporters

PostgreSQL, Redis and MinIO are not published to the public internet.

## Required Setup

1. Install Docker Engine and Docker Compose.
2. Copy `.env.production.example` to `.env.production`.
3. Generate strong values for all passwords, `SECRET_KEY`, `FIELD_ENCRYPTION_KEY` and `AGE_RECIPIENT`.
4. Place TLS files at:
   - `deploy/nginx/certs/fullchain.pem`
   - `deploy/nginx/certs/privkey.pem`
5. Configure either Gemini or OpenAI credentials.
6. Run:

```sh
docker compose --env-file .env.production up -d --build
```

## Database Roles

The PostgreSQL init script creates:

- `endoscan_owner`: bootstrap owner only
- `endoscan_migrator`: Alembic migrations
- `endoscan_app`: backend and workers, least-privilege runtime user
- `endoscan_backup`: read-only dump user

The backend and Celery services use `APP_DATABASE_URL`. The `migrate` service uses
`MIGRATION_DATABASE_URL`.

## Verification

Run after deploy:

```sh
docker compose --env-file .env.production ps
docker compose --env-file .env.production logs backend --tail=100
curl -f https://your-domain.example/health/full
```

Then complete the restore drill and UAT checklist before real patient data is used.

## Scaling Order

1. Move PostgreSQL to a private managed database.
2. Move AI Celery workers to dedicated CPU/GPU hosts.
3. Move MinIO to replicated object storage.
4. Scale stateless backend replicas.
5. Put static frontend assets behind CDN while keeping API protected by WAF.
