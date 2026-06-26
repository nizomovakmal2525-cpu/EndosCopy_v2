# API Spec

All APIs are versioned under `/api/v1`.

## Auth

- `POST /auth/login`
- `POST /auth/refresh`
- `POST /auth/logout`
- `POST /auth/change-password`
- `POST /auth/reauthenticate`
- `GET /auth/me`
- `POST /auth/mfa/setup`
- `POST /auth/mfa/confirm`
- `POST /auth/consents`

Cookie-authenticated unsafe methods require `X-CSRF-Token`. Sensitive destructive
actions require `X-Reauth-Token` from `/auth/reauthenticate`.

## Role APIs

- `/private-ceo/*`: CEO platform operations
- `/admin/*`: clinic admin operations
- `/doctor/*`: doctor workflow, patient creation, image analysis, chat, treatment plans
- `/patient/*`: patient dashboard, chat, AI advice, timeline, support
- `/support/*`: support ticket workflow

List endpoints use bounded `limit` and `offset`; search inputs are length-limited and
sort fields are whitelisted.

## Integration API

API keys are sent in `X-API-Key` and stored only as SHA-256 hashes.

Supported scopes:

- `patients:read`
- `patients:write`
- `doctors:read`
- `doctors:write`
- `analyses:create`
- `analyses:read`
- `webhooks:write`
- `logs:read`

Endpoints:

- `GET /integration/doctors`
- `POST /integration/doctors/mappings`
- `GET /integration/patients`
- `POST /integration/patients`
- `POST /integration/analyses`
- `GET /integration/analyses/{analysis_id}`
- `PUT /integration/webhook`
- `GET /integration/logs`

Integration calls are rate-limited and recorded in `integration_logs`.
