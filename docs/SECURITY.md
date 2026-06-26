# Security

- Passwords use Argon2id through `pwdlib`.
- Access and refresh JWTs are also stored as SHA-256 token hashes.
- CEO and Clinic Admin accounts require TOTP MFA before privileged API use.
- Temporary passwords expire after 24 hours and require first-login replacement.
- Repeated failed logins create a timed lock.
- Cookies are HttpOnly, SameSite Strict and Secure in production.
- CORS and trusted hosts are explicit.
- Chat, support and patient AI text is encrypted at rest.
- Uploads require size, MIME, decode and image-format validation.
- Files remain private in MinIO and are referenced by random object keys.
- Every important action enters a tamper-evident audit hash chain.
- Audit rows also create outbox domain events.
- API keys are shown once and only hashes are stored.
- Integration access requires clinic enablement, scopes and optional IP allowlists.

Run dependency, SAST, authorization and tenant-isolation tests before every release.
Do not put credentials, patient data or production exports in Git.
