# Production Checklist

## Code Gates

- [x] Public registration removed
- [x] CEO -> Clinic Admin -> Doctor -> Patient account chain
- [x] RBAC and object/tenant isolation
- [x] Argon2 password hashing and strong password policy
- [x] Hashed DB sessions and API keys
- [x] Admin/CEO/Doctor MFA enforcement in production
- [x] HttpOnly/Secure/SameSite cookies in production
- [x] CSRF token for cookie-authenticated unsafe methods
- [x] Login brute-force per-IP and per-account limits with cooldown and alerts
- [x] Upload validation, MIME validation, image decode and ClamAV support
- [x] Doctor-only image analysis; patient AI chat is text guidance only
- [x] AI safety guardrails and doctor final evaluation
- [x] PostgreSQL, Redis, Celery, MinIO and Docker Compose
- [x] Least-privilege database roles and statement timeout
- [x] Nginx TLS, request body limits, endpoint rate limits and timeouts
- [x] Prometheus/Grafana/Loki/Alertmanager configuration
- [x] Encrypted backup/restore scripts
- [x] Integration API keys, scopes, external mappings and integration logs
- [x] Security, tenant isolation, upload, provider and workflow tests

## External Gates

- [ ] Qualified legal/privacy approval for Uzbekistan medical and personal data handling
- [ ] Patient consent text approved by legal/medical counsel
- [ ] Cloudflare/domain/WAF rules activated on the real domain
- [ ] TLS certificate installed for the production domain
- [ ] Live Gemini/OpenAI credential tested with billing and consent policy
- [ ] Restore drill completed on real infrastructure
- [ ] Clinical gold dataset and blind review protocol approved
- [ ] Pilot/UAT signed off by a real clinic before real patient data
