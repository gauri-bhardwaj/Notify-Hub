# NotifyHub

NotifyHub is a Python-based notification service designed to accept notification requests from multiple applications and process them asynchronously through email and simulated SMS channels.

The project uses fintech and merchant operations as example use cases, including payment alerts, merchant onboarding updates and agent task assignments. All recipient information and business events are synthetic.

## Problem statement

Applications should not have to implement their own notification delivery, retry and failure-handling mechanisms. NotifyHub provides a common API that separates notification delivery from the business logic of client applications.

## Planned features

- [x] Push-based REST API for notification requests
- [x] API key authentication and request validation
- [x] Recipient registry and notification preferences
- [x] Template-based message generation
- [x] Asynchronous delivery using RabbitMQ and Celery
- [x] Separate transactional and promotional queues
- [x] Local email delivery and simulated SMS delivery
- [x] Idempotency and retry handling
- [x] Dead-letter queue for exhausted delivery attempts
- [ ] Signed webhooks for SMS delivery status updates
- [x] Unit and integration tests
- [ ] Rate limiting using Valkey (stretch goal)
- [ ] Load testing using Locust (stretch goal)
- [x] Stale status update suppression (stretch goal)

## Architecture

```mermaid
flowchart TD
    P[Payment client] -->|HTTP POST| A[FastAPI]
    M[Merchant client] -->|HTTP POST| A
    G[Agent client] -->|HTTP POST| A
    A --> S[Notification service]
    A -. Optional rate limiting .-> V[Valkey]
    S -->|Persist request| DB[(PostgreSQL)]
    S -->|Publish task| R[RabbitMQ]
    R --> T[Transactional queue]
    R --> Q[Promotional queue]
    T --> W1[Celery worker]
    Q --> W2[Celery worker]
    W1 --> F[Channel factory]
    W2 --> F
    F --> E[Mailpit / SMTP]
    F --> SMS[Mock SMS provider]
    W1 -->|Exhausted retries| D[Dead-letter queue]
    W2 -->|Exhausted retries| D
    W1 -->|Update status| DB
    W2 -->|Update status| DB
    SMS -->|Signed webhook| A
```

Both worker pools use the same delivery task implementation, but consume different queues to isolate transactional and promotional workloads.

## Technology stack

| Component | Technology |
| --- | --- |
| Language | Python |
| API | FastAPI, Pydantic, Uvicorn |
| Database | PostgreSQL, SQLAlchemy, Alembic, Psycopg |
| Message broker | RabbitMQ |
| Background tasks | Celery |
| Templates | Jinja2 |
| Email | SMTP, Mailpit |
| SMS | Local mock HTTP provider, HTTPX |
| Authentication | API keys, HMAC-SHA256 for webhooks |
| Testing | Pytest |
| Containerization | Docker Compose |
| Optional extensions | Valkey, Locust |

## Project structure

Proposed structure; files will be introduced as their features are implemented. Python package directories will include `__init__.py` where needed.

```text
notifyhub/
├── src/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── api/
│   │   └── notification_routes.py
│   ├── auth/
│   │   └── api_auth.py
│   ├── rate_limiting/
│   │   └── limiter.py
│   ├── database/
│   │   ├── connection.py
│   │   ├── models.py
│   │   └── repository.py
│   ├── messaging/
│   │   └── rabbitmq.py
│   ├── workers/
│   │   ├── celery_app.py
│   │   └── delivery_tasks.py
│   ├── notifications/
│   │   ├── service.py
│   │   ├── schemas.py
│   │   ├── idempotency.py
│   │   ├── preferences.py
│   │   ├── factory.py
│   │   ├── channels/
│   │   │   ├── base.py
│   │   │   ├── email.py
│   │   │   └── sms.py
│   │   └── templates/
│   └── webhooks/
│       ├── routes.py
│       └── signature.py
├── clients/
│   ├── payment_client.py
│   ├── merchant_client.py
│   └── agent_client.py
├── simulators/
│   └── sms_provider.py
├── tests/
├── migrations/
├── Dockerfile
├── compose.yaml
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## API design

Proposed endpoints:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/v1/notifications` | Submit a notification |
| GET | `/api/v1/notifications/{id}` | Retrieve notification status |
| POST | `/api/v1/recipients` | Register a synthetic recipient |
| PUT | `/api/v1/recipients/{id}/preferences` | Update preferences |
| POST | `/api/v1/webhooks/sms` | Receive SMS delivery receipts |
| GET | `/health` | Application health check |

### Example notification request

`POST /api/v1/notifications`

```json
{
  "recipient_id": "merchant_001",
  "template_id": "payment_received",
  "channel": "sms",
  "category": "transactional",
  "idempotency_key": "payment_123_sms",
  "data": {
    "amount": 500,
    "transaction_id": "payment_123"
  }
}
```

Expected response: `202 Accepted` after successful persistence and task publication.

```json
{
  "notification_id": "ntf_001",
  "status": "QUEUED"
}
```

## Design decisions

- **Push API:** Clients submit events when they occur instead of waiting for NotifyHub to poll them.
- **RabbitMQ and Celery:** Delivery runs outside the HTTP request lifecycle, allowing workers to process tasks and retry temporary failures independently.
- **PostgreSQL:** Stores recipient details, preferences, notification state and unique idempotency keys.
- **Factory and Strategy patterns:** Select a channel implementation without coupling delivery tasks to email or SMS details.
- **Adapter pattern:** Keep provider-specific communication behind a common channel interface.
- **Separate queues:** Prevent promotional tasks from occupying all transactional worker capacity.
- **Webhooks:** Receive asynchronous SMS status updates without continuously polling the provider.

## Local development without Docker

For local development the Celery app defaults to a **filesystem broker** (no RabbitMQ install needed) with a SQLite database. Run each piece in a separate terminal from the project root:

```bash
# 1. API
.venv/bin/python -m uvicorn src.main:app --port 8000

# 2. Worker (consume both queues; add -Q flags per queue to isolate pools)
.venv/bin/python -m celery -A src.workers.celery_app worker --loglevel=INFO -Q transactional,promotional

# 3. Mock SMS provider (only for SMS notifications)
.venv/bin/python -m uvicorn simulators.sms_provider:app --port 9000
```

Email in local dev requires an SMTP sink on `localhost:1025` (Mailpit, or any debug SMTP server). Switch to RabbitMQ by setting `CELERY_BROKER_URL=amqp://...`.

## Local setup

The following commands describe the intended setup once the application and Compose configuration are implemented.

Prerequisites: Python, Git, Docker Engine or Docker Desktop with Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

Apply database migrations using the configured application environment. With the API and database running, the intended command is:

```bash
docker compose exec api alembic upgrade head
```

Planned local interfaces (assuming the corresponding ports are mapped in Compose):

- Swagger UI: http://localhost:8000/docs
- Mailpit inbox: http://localhost:8025
- RabbitMQ management: http://localhost:15672

Run tests in the configured development environment:

```bash
pytest
```

## Testing scenarios

- Valid and invalid notification requests
- Duplicate requests with the same idempotency key
- Promotional notification for an opted-out recipient
- Temporary provider failure followed by a successful retry
- Exhausted retries and dead-letter routing
- Invalid webhook signatures and duplicate delivery receipts
- Transactional and promotional queue isolation

## Limitations

- This is a local learning project, not a production-ready financial notification system.
- No real merchant information, payments or external SMS delivery is involved. Email is captured locally by Mailpit.
- Business dependencies are managed by client applications. NotifyHub does not guarantee strict delivery ordering.
- Idempotency prevents duplicate logical requests; it does not guarantee exactly-once external delivery.
- Database persistence and broker publication are separate operations. A crash between them may leave a notification unpublished. A transactional outbox is a possible future improvement.
- Performance targets will be based on measured local benchmarks rather than assumed throughput.

## Development status

Planned / under development. Feature checkboxes will be updated as implementation and testing progress.
