# Data Retention Policy

Default technical settings are configurable and require legal approval before production.

- Audit logs: 5 years
- Clinical communication and care records: 3 years minimum placeholder
- AI request operational logs: 1 year
- Support tickets: 2 years
- Deleted accounts: soft-delete, then approved archival/deletion workflow

Privacy export and deletion requests enter the support workflow as `PRIVACY_REQUEST`.
Legal or clinical retention obligations override user deletion until the obligation ends.
