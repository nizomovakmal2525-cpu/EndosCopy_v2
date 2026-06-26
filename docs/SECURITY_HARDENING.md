# Security Hardening

## Application

- SQLAlchemy ORM and parameterized queries are used instead of string-built SQL.
- Inputs use Pydantic and bounded query parameters.
- Login errors are generic.
- Runtime logs include timestamp, request ID, user ID, role, IP, method, path,
  status, latency, user-agent and request size, without passwords, tokens or PHI bodies.
- Cookie auth uses `HttpOnly`, `Secure` in production and `SameSite=strict`.
- Unsafe cookie-authenticated requests require `X-CSRF-Token`.
- Destructive admin/CEO actions require recent re-authentication.

## Brute Force

- Global API rate limit: `API_RATE_LIMIT_PER_MINUTE`
- Login per-IP and per-account limit: 10 attempts / 15 minutes
- Failed login alert threshold: 5 per IP/account and 50 global failures / 5 minutes
- Progressive account cooldown after repeated failures
- New privileged device and unknown CEO IP alerts

## DDoS

- Nginx limits:
  - general API: 5 requests/second with burst
  - login: 10 requests/minute with burst
  - doctor analysis: 10 requests/minute with small burst
  - body size: 6 MB
  - header/body/read/send timeouts configured
- AI analysis is queued through Celery so upload requests do not perform long AI work inline.
- Prometheus alerts track CPU, RAM, disk, 5xx rate, API spikes, upload/analyze spikes,
  AI endpoint errors, PostgreSQL connection pressure and Redis/Celery availability.

## Cloudflare Checklist

These require the real domain/account and cannot be activated locally:

1. Add the production domain to Cloudflare.
2. Enable proxied DNS records.
3. Set SSL/TLS to Full Strict.
4. Enable managed WAF rules.
5. Add challenge rules for `/api/v1/auth/login`, `/api/v1/private-ceo/*` and admin paths.
6. Add rate rules for login, upload/analyze and API spikes.
7. Enable bot protection only after confirming it does not block clinic users.
8. Keep origin ports closed except Cloudflare/VPN ingress.

## Incident Response

1. Preserve logs and backup current state.
2. Enable stricter WAF or Under Attack mode if needed.
3. Block abusive IPs temporarily.
4. Rotate exposed credentials and API keys.
5. Restore from encrypted backup if integrity is affected.
6. Document affected tenants/users and notify when legally or operationally required.
