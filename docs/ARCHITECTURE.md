# Architecture

EndoScan is a distributed-ready modular monolith. It runs on one server today, while
stateful dependencies are externalized and addressable through environment variables.

## Runtime services

- `nginx`: public edge and rate limiting
- `frontend`: static role-based application
- `backend`: stateless FastAPI API
- `celery_worker`: CLIP and generative AI execution
- `postgres`: primary data store
- `redis`: task broker and transient state
- `minio`: private binary object storage
- `prometheus`, `grafana`, `loki`, `promtail`: observability

## Module boundaries

HTTP routers call application services. Services enforce business rules and call
repositories. Repositories own persistence queries. Domain actions create an audit
record and an outbox-style domain event.

The first extraction candidates are AI workers, chat/notifications and integration
adapters. Moving them to another host changes service URLs, not domain rules.

## State

The backend does not use local sessions or public uploads. Sessions are hashed in the
database. Images and reports are object-store keys. Redis contains only transient work.
