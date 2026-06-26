# Requirements Traceability

This maps the three required notes to implemented artifacts. External gates are
listed separately because they need real accounts, legal approval or clinic action.

## AI Bilan chat.txt

| Requirement area | Evidence |
|---|---|
| Closed registration and account chain | `app/routers/auth.py` has no register route; CEO/Admin/Doctor creation is in `ceo.py`, `admin.py`, `doctor.py` |
| CEO security | `require_ceo`, MFA in production, IP allowlist, audit, session timeout, rate limit |
| PostgreSQL schema | `app/models.py`, `models_quality.py`, `models_documents.py`, `models_security.py`, `models_integration.py` |
| Patient panel and safe AI advice | `app/routers/patient.py`, `web/assets/app.js`, `docs/AI_SAFETY_POLICY.md` |
| Doctor panel and image AI | `app/routers/doctor.py`, `app/tasks.py`, private upload storage |
| Clinic admin and CEO panels | `app/routers/admin.py`, `app/routers/ceo.py`, `web/assets/app.js` |
| Redis/Celery queue | `app/tasks.py`, `docker-compose.yml`, `docker-compose.override.yml` |
| Gemini now, OpenAI later | `app/providers/factory.py`, `gemini.py`, `openai.py`, `.env.production.example` |
| Upload security | `app/storage.py`, `app/antivirus.py`, ClamAV service |
| Audit and tamper resistance | `app/services.py` hash-chained `audit_logs` |
| Integration-ready SaaS/API | `clinic_integrations`, `clinic_api_keys`, `external_mappings`, `webhook_events`, `integration_logs`, `/integration/*` |
| AI evaluation/gold dataset | `models_quality.py`, `quality_service.py`, `app/routers/quality.py`, `web/assets/quality.js` |
| Backup/DR | `scripts/backup.sh`, `scripts/restore.sh`, `docs/BACKUP_RESTORE.md` |
| CI/CD/docs/UAT | `.github/workflows`, `docs/`, `docs/UAT.md` |

## SERVER.txt

| Requirement area | Evidence |
|---|---|
| Modular monolith, not premature microservices | `app/routers`, `app/repositories`, `app/domain_services`, `app/providers` |
| Stateless backend | Sessions are in DB, files in local private storage/MinIO, AI in Celery |
| Docker services | `docker-compose.yml` and override define nginx/frontend/backend/postgres/redis/minio/celery/monitoring |
| Service/repository boundaries | `app/services.py`, `app/repositories/*`, `app/domain_services/*` |
| Structured logs and health checks | `app/logging_config.py`, `app/main.py`, `app/routers/health*.py` |
| Monitoring | Prometheus, Grafana, Loki, Promtail, exporters and alert rules under `deploy/` |
| AI quality dashboard | `/private-ceo/ai-quality`, `web/assets/quality.js` |

## loyiha_xavfsizligi_sql_ddos_bruteforce.txt

| Requirement area | Evidence |
|---|---|
| SQL injection protection | ORM queries, bounded inputs, `tests/test_security_hardening.py` SQLi tests |
| Generic errors | `app/main.py`, `app/routers/auth.py` |
| DB least privilege | `deploy/postgres/01-create-roles.sh`, `docker-compose.yml` migrate/app/backup roles |
| Brute force | `app/security_controls.py`, `app/routers/auth.py`, security tests |
| MFA | `app/dependencies.py`, `app/routers/auth.py`, `web/assets/settings.js` |
| DDoS/rate limit | `app/security_controls.py`, `deploy/nginx/nginx.conf` |
| File upload | `app/storage.py`, `app/antivirus.py`, ClamAV service |
| RBAC/object auth | `app/dependencies.py`, tenant tests in `tests/test_security.py` |
| Logging/monitoring fields | `app/main.py`, `app/logging_config.py`, `deploy/prometheus/alerts.yml` |
| Encrypted backup | `scripts/backup.sh`, `scripts/restore.sh` |
| HTTPS/cookies/CSRF/XSS/CSP | `deploy/nginx/nginx.conf`, `app/main.py`, `web/assets/csrf.js` |
| API pagination/search/sort whitelist | `app/routers/doctor.py`, `admin.py`, `ceo.py`, `integration.py` |
| Sensitive destructive re-auth | `/auth/reauthenticate`, `ReauthenticatedUser`, delete routes |

## External Gates

The following cannot be truthfully completed from this local workspace:

- Real legal/privacy approval
- Real Cloudflare/WAF activation on a domain
- Production TLS certificate installation
- Live Gemini/OpenAI billing test because production API keys are empty
- Full production Docker deployment on real infrastructure
- Restore drill on production-like infrastructure
- Real clinic UAT/pilot and gold dataset approval

