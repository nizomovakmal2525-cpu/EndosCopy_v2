# Clinic Integration

Default mode is `STANDALONE`. CEO can prepare a clinic for `API`, `IFRAME`, `SSO` or
`ON_PREMISE` mode without enabling it.

The REST integration uses one-time API keys stored as hashes, explicit scopes, optional
IP allowlists, external ID mappings and webhook event records. Internal IDs must never
be treated as identifiers owned by the clinic system.

Recommended rollout:

1. Standalone pilot
2. REST API and signed webhooks
3. OIDC/SAML SSO
4. FHIR mapping when a clinic contract requires it
5. Private/on-premise deployment for strict data residency

Contracts must define data ownership, hosting, backup, AI subprocessors, SLA, support,
export/deletion and final clinical responsibility.
