# Ready.md — NotifyHub Interview Q&A (SDE-1)

Interview prep covering the project's architecture, libraries, design decisions, trade-offs, and practicality.

---

## 1. Project overview

**Q: What does NotifyHub do?**
A: It's a Python notification service. Client applications (payment, merchant, agent services in fintech/merchant use cases) submit notification requests via a REST API instead of each app implementing its own delivery, retry, and failure-handling logic. NotifyHub validates the request, stores it, and (planned) delivers it asynchronously via email/SMS channels with retries and a dead-letter path.

**Q: Why a separate notification service at all?**
A:
- **Separation of concerns** — business services don't carry delivery logic.
- **Reuse** — one delivery pipeline serves many client apps.
- **Independent scaling** — delivery workers scale separately from business APIs.
- **Centralized policy** — retries, preferences, rate limiting, and audit status live in one place.

**Q: What's implemented so far vs planned?**
A: Implemented — FastAPI REST API, API-key auth, Pydantic validation, idempotency, SQLAlchemy persistence (PostgreSQL in prod config, SQLite for tests/dev), Alembic migrations, recipient registry, channel factory skeleton, and a pytest suite. Planned — RabbitMQ publishing, Celery workers with separate transactional/promotional queues, email (SMTP/Mailpit) and SMS delivery, signed webhooks (HMAC-SHA256), rate limiting (Valkey), templates (Jinja2), and load testing (Locust).

---

## 2. Request flow (end to end)

**Q: Walk me through what happens when a client submits a notification.**
A:
1. Client sends `POST /api/v1/notifications` with an `X-API-Key` header and a JSON body containing `recipient_id`, `template_id`, `channel`, `category`, `idempotency_key`, and `data`.
2. The router-level dependency `get_client_id` validates the API key (constant-time comparison) and resolves a `client_id`.
3. Pydantic validates the payload (`NotificationRequest`): unknown fields rejected (`extra="forbid"`), enums enforced for channel/category, string lengths constrained. Failures → `422`.
4. `NotificationService.create_notification` computes a canonical SHA-256 hash of the request (excluding the idempotency key).
5. It checks the DB for an existing notification with the same `(client_id, idempotency_key)`:
   - Same hash → return the existing notification (duplicate request is a no-op).
   - Different hash → `409 Conflict` (key reuse with different payload).
6. Otherwise it creates a `Notification` row with status `QUEUED` and commits. If a concurrent insert hits the unique constraint, it rolls back, re-reads, and returns the existing row (or 409).
7. API responds `202 Accepted` with `notification_id` and `status: QUEUED`.
8. `GET /api/v1/notifications/{id}` reports status (planned to progress through PROCESSING → RETRYING → SENT/DELIVERED/FAILED/DEAD_LETTERED).

**Q: Why does the API return `202 Accepted` instead of `200 OK`?**
A: `202` means "valid and accepted for processing, but processing is not complete." Delivery happens asynchronously, so the request isn't fulfilled yet — semantic correctness matters in API design and interviews.

---

## 3. FastAPI & Pydantic

**Q: Why FastAPI over Flask/Django?**
A: Native async support, automatic OpenAPI/Swagger docs, Pydantic-based type-safe validation, dependency injection, and high performance (Starlette/uvicorn). Flask would need extensions for all of this; Django is heavier for a focused microservice.

**Q: How does dependency injection work here?**
A: Route functions declare `db: Session = Depends(get_db)` and `client_id: str = Depends(get_client_id)`. FastAPI resolves them per request: `get_db` opens a SQLAlchemy session and closes it in a `finally`; `get_client_id` reads the `X-API-Key` header. The router applies auth as a router-level dependency so every route is protected. In tests, `app.dependency_overrides[get_db]` swaps the DB with a test session.

**Q: What does `extra="forbid"` in Pydantic do and why?**
A: Rejects any field not in the schema with a 422. Prevents typos (e.g. `chanell`) from being silently ignored and protects against unexpected payloads. Strict-by-default is the right posture for an external API.

**Q: Pydantic validators used in this project?**
A: Field constraints via `Field(min_length=..., max_length=...)`, and a `model_validator(mode="after")` on `RecipientCreate` that requires at least one of email/phone. `mode="after"` runs once the whole model is built, so it can compare multiple fields.

**Q: What's a `StrEnum`?**
A: (Python 3.11+) An enum whose members are strings — serializes cleanly to JSON and compares directly with string values, used for `Channel`, `Category`, and `NotificationStatus`.

---

## 4. Authentication

**Q: How is the API authenticated?**
A: Static API keys sent as an `X-API-Key` header. A config maps key → `client_id`. `get_client_id` uses `secrets.compare_digest` for comparison.

**Q: Why `secrets.compare_digest` instead of `==`?**
A: Constant-time comparison prevents timing attacks — string `==` short-circuits on the first differing byte, letting an attacker infer key characters by measuring response times.

**Q: What are the limitations of static API keys, and what would you use in production?**
A: No rotation, no per-key scopes/quotas, keys stored in env/config, and revocation means redeploying. Production would use OAuth2 client-credentials, JWTs, or a secrets manager with short-lived tokens — plus TLS everywhere.

---

## 5. Idempotency (most-asked topic)

**Q: What is idempotency and why does this service need it?**
A: Making the same request multiple times has the same effect as making it once. Clients retry after timeouts — without idempotency, a retried "payment received" notification could be sent twice. Here, a client-supplied `idempotency_key` scopes the request per `client_id`.

**Q: How is it implemented?**
A: Three layers:
1. **Check-then-act:** look up by `(client_id, idempotency_key)` before inserting.
2. **Hash check:** a canonical-JSON SHA-256 hash of the payload (excluding the key) detects key reuse with a *different* payload → 409. This also makes the hash deterministic regardless of dict ordering.
3. **Race safety:** a DB unique constraint on `(client_id, idempotency_key)`; on `IntegrityError` it rolls back, re-reads, and returns the winner's row (or 409 on hash mismatch).

**Q: Why is the unique constraint needed if you check first?**
A: Between the check and the insert, another request can commit the same key (check-then-act race condition). The DB constraint is the source of truth; the application code converts the constraint violation into a friendly duplicate response.

**Q: Why `sort_keys=True` in the hash?**
A: Canonicalization — `{"a":1,"b":2}` and `{"b":2,"a":1}` are logically the same request. Sorting keys makes the hash deterministic.

**Q: Idempotency vs exactly-once delivery?**
A: Idempotency here deduplicates *logical requests* (dedup at ingestion). It does **not** guarantee exactly-once external delivery — the worker could crash after the provider accepts the message but before status is updated. True exactly-once is essentially impossible in distributed systems; you aim for at-least-once with dedup, or effectively-once via outbox patterns.

**Q: Is the fast path (same key, same hash) doing a duplicate delivery check on every request?**
A: One indexed lookup per request — cheap, and returning the existing notification keeps the API idempotent from the caller's perspective.

---

## 6. Database & SQLAlchemy

**Q: Why the repository pattern instead of queries in route handlers?**
A: Separates persistence from business logic: routes stay thin, services testable without HTTP, and DB details can change without touching business rules. Repositories (`NotificationRepository`, `RecipientRepository`) encapsulate all SQLAlchemy access.

**Q: What are `DeclarativeBase`, `Mapped`, and `mapped_column`?**
A: SQLAlchemy 2.0 style. `Base(DeclarativeBase)` is the class registry all models inherit; `Mapped[str]` uses type annotations to define column types; `mapped_column(...)` configures constraints. The type map also enables static type checkers like mypy.

**Q: Why is `data` stored as JSON?**
A: Template payloads vary per notification type (amount, transaction_id, etc.). A JSON column avoids schema churn; the trade-off is no relational querying into `data` — acceptable since it's write-once render-data.

**Q: Why `server_default=func.now()` for `created_at`?**
A: The DB generates the timestamp, so it's consistent even if rows are inserted outside the app and immune to clock skew between app servers.

**Q: SQLite in tests vs PostgreSQL in production — trade-offs?**
A: SQLite is fast, file-local, zero-setup — ideal for unit tests. But its locking and SQL dialect differ from Postgres (e.g., transaction behavior, JSON types), so it can't prove everything. That's why integration tests against Postgres (via Docker Compose) are also planned. The engine config handles the differences (`check_same_thread` for SQLite, `pool_pre_ping` for Postgres).

**Q: What does `pool_pre_ping=True` do?**
A: SQLAlchemy tests each pooled connection with a cheap ping before use and transparently reconnects if the DB restarted or a connection was dropped. Avoids "server closed the connection" errors.

**Q: Why Alembic?**
A: Versioned schema migrations (`001_create_notifications`, `002_create_recipients`) checked into source control — repeatable, reviewable schema evolution, with `downgrade()` paths to roll back. Manual DDL doesn't scale across environments.

**Q: Why is `get_db` a generator dependency?**
A: `yield` in a dependency gives you setup + teardown around the request: the session is closed in `finally` even if the handler raises, preventing connection leaks.

---

## 7. Design patterns

**Q: Which design patterns are used?**
A:
- **Strategy** — `NotificationChannel` ABC defines `send(RenderedMessage) -> DeliveryResult`; `EmailChannel`/`SmsChannel` are interchangeable implementations.
- **Factory** — `get_channel(Channel)` maps an enum to a concrete class; callers never `import` a specific channel, and adding a channel (push, WhatsApp) means one registry entry.
- **Repository** — persistence behind `NotificationRepository`/`RecipientRepository`.
- **Adapter (planned)** — provider-specific SMTP/SMS HTTP calls hidden behind the channel interface.
- **Dependency Injection** — FastAPI `Depends` for DB sessions, auth, and (later) rate limiting.

**Q: Why an abstract base class for channels instead of if/else?**
A: Open/closed principle — new channels don't modify the delivery task; the worker stays generic. Also gives a single contract to test against (`RenderedMessage`/`DeliveryResult` are frozen dataclasses — immutable value objects).

**Q: Why is `RenderedMessage` a frozen dataclass rather than a Pydantic model?**
A: It's an internal, already-validated value passed between layers — a frozen dataclass is lightweight, hashable, and immutable, whereas Pydantic's cost is justified at the external boundary.

---

## 8. Async processing (RabbitMQ + Celery) — as implemented

The delivery pipeline is now real: `POST /notifications` persists the row, publishes a `tasks.deliver_notification` message, and the Celery worker consumes it, renders the template, sends via the channel factory, and drives the status machine `QUEUED → PROCESSING → SENT` (or `RETRYING → DEAD_LETTERED`).

**Q: Walk me through the delivery task.**
A: The task receives `(notification_id, channel, category)`. It opens its own DB session (workers don't share sessions with the API process), loads the notification, checks staleness (a redelivered task must not regress a finished notification), resolves the recipient's contact for the channel, renders the template, sends through the factory-selected channel, and updates status. Every failure path is deliberate: `PermanentDeliveryError` (unknown template, missing contact, unknown recipient) → `FAILED` immediately, no retry; everything else → Celery `autoretry_for` with exponential backoff + jitter; retries exhausted → `DEAD_LETTERED`.

**Q: Why distinguish permanent from transient failures?**
A: Retrying a malformed request is wasted work and delays the dead-letter signal. A missing template or contact will never succeed on retry — fail fast. A provider 500 or timeout might — retry with backoff. Production systems classify errors before choosing a retry policy.

**Q: How did you implement the two queues?**
A: The publisher routes by category — `queue="transactional"` if category is transactional else `"promotional"` — via `apply_async`. Two worker processes consume one queue each (see compose: `worker-transactional`, `worker-promotional`). A promotional blast fills the promotional queue only; transactional workers stay free. This is the bulkhead pattern.

**Q: Why `task_acks_late=True` and `task_reject_on_worker_lost=True`?**
A: With early ack (default), a worker crash mid-task loses the message. Late ack means the broker redelivers the un-acked message — at-least-once semantics. The cost: tasks must be idempotent, which is why the task's first action is a staleness check.

**Q: What does the staleness check do exactly?**
A: `_is_stale()` returns true if status is outside `{QUEUED, PROCESSING, RETRYING}` — the task then skips instead of re-sending. This handles the redelivery race: broker thinks the task failed (lost ack), but the send actually succeeded. Without it, a redelivered task would email the customer twice. This is the "stale status update suppression" requirement.

**Q: Why did you need exponential backoff with jitter?**
A: When a provider outage recovers, thousands of in-flight retries firing simultaneously can knock it back down (thundering herd). Backoff spaces retries out (2s × 4^n here); jitter randomizes them so retries don't synchronize.

**Q: The dual-write problem — where is it and what's the fix?**
A: In the route handler: `create_notification` commits, then `apply_async` publishes. A crash between the two leaves a `QUEUED` row that no worker will ever process. Fixes: (1) transactional outbox — write a publish-intent row in the same transaction; a relay publishes and marks it; (2) poller — scan for stale `QUEUED` rows and re-publish. Both are future work; the API's `QUEUED` status makes the gap detectable, which is the prerequisite for either fix.

**Q: Why does the worker open its own session per task?**
A: SQLAlchemy sessions aren't thread-safe or process-safe. The API process and worker are separate processes with separate engines; inside the task, a fresh session per execution keeps transactions short and avoids stale identity-map state across redeliveries.

**Q: How do you run this without RabbitMQ installed?**
A: Celery's `filesystem://` transport: published messages are files in a directory, consumers poll it. Kombu quirk worth knowing: the transport writes published messages to `data_folder_out` and reads consumed ones from `data_folder_in` — so publisher and consumer sharing one config must point both at the same directory, or messages pile up unread. Great for local development and tests; not for production (no ack store semantics, no clustering).

**Q: Why is the mock SMS provider a separate FastAPI app rather than a stub in the channel?**
A: It exercises the real HTTP path — timeouts, connection errors, JSON parsing — exactly like a real provider (Twilio, MSG91). Swapping to production means changing one URL in config, not channel code.

**Q: Why deliver asynchronously with a queue instead of sending inline?**
A:
- **Latency** — the API returns `202` immediately; users don't wait on slow SMTP/SMS providers.
- **Reliability** — the broker buffers work; if a worker dies, messages persist and are redelivered.
- **Retries with backoff** — Celery retries transient provider failures independently of the API.
- **Load leveling** — a burst of notifications queues up instead of overwhelming providers.

**Q: Why RabbitMQ over Kafka?**
A: RabbitMQ is a classic message broker: per-message routing, acknowledgments, dead-letter exchanges, and fine-grained retry behavior — a natural fit for task workloads like delivery. Kafka is a high-throughput log for stream processing/event sourcing; it's overkill here and its "retry" semantics (no per-message ack/redelivery) don't model task retries well. For this scale, RabbitMQ is simpler to operate.

**Q: Why separate transactional and promotional queues?**
A: Isolation — a marketing blast shouldn't occupy the workers that send OTP/payment alerts. Different queues (with separate worker pools) mean promotional load can back up without touching transactional latency/SLOs. Classic bulkhead pattern.

**Q: What happens when retries are exhausted?**
A: The message goes to a dead-letter queue for inspection/replay instead of being lost — you get observability and manual recovery.

**Q: What's the dual-write problem? what's the fix?**
A: Persisting to the DB and publishing to the broker are two operations; a crash between them leaves a notification in `QUEUED` that's never published. Fix: the **transactional outbox pattern** — write the "to-send" record in the same DB transaction, then a relay publishes it to RabbitMQ. Documented in the README as a future improvement.

**Q: Why Celery over FastAPI's BackgroundTasks?**
A: `BackgroundTasks` runs in the API process — dies with the process, no retry policy, no broker, no separate scaling, and no dead-lettering. Celery gives persistence, exponential backoff retries, routing, and independently scalable worker pools. Fine for fire-and-forget; wrong for at-least-once delivery.

---

## 9. Webhooks (planned)

**Q: Why webhooks and why HMAC signing?**
A: SMS delivery receipts arrive asynchronously — the provider pushes status to `POST /api/v1/webhooks/sms` instead of NotifyHub polling. HMAC-SHA256 with a shared secret lets NotifyHub verify the sender and message integrity (the signature covers the payload, so tampering is detected). Constant-time comparison on verification, same reasoning as the API key.

**Q: Webhook payloads can be replayed — how do you handle that?**
A: A nonce/timestamp check to reject old messages, plus dedup on provider message ID so duplicate receipts don't double-update status.

---

## 10. Rate limiting & scaling (planned)

**Q: How would you rate limit?**
A: Token/sliding-window counters in Valkey (Redis-compatible) keyed by `client_id`, enforced as a FastAPI dependency before the service layer. Redis/Valkey works because counters are shared across API instances — in-memory limiters per instance drift under load balancing.

**Q: How does the system scale horizontally?**
A: API servers are stateless (state lives in Postgres/RabbitMQ) — add replicas behind a load balancer. Workers scale by consumer count per queue. Postgres scales with connection pooling (pgbouncer) before read replicas/sharding become necessary.

---

## 11. Testing

**Q: How is the API tested without a real database or broker?**
A: `conftest.py` builds a throwaway SQLite DB per test in `tmp_path`, creates tables via `Base.metadata.create_all`, and overrides the `get_db` dependency with `app.dependency_overrides` so the FastAPI `TestClient` hits the real app with a controlled session. Tests cover: validation (422s), auth (401s), duplicates returning the same notification, key-reuse-with-different-payload (409), 404 on unknown IDs, recipient registration and conflict handling, and factory behavior.

**Q: Why test the real app rather than mocks of handlers?**
A: It exercises the full stack — routing, validation, auth, service, repository, DB — catching wiring bugs that unit tests of isolated functions miss. The only substitutions are at the boundaries (DB), which is exactly where you want fakes.

**Q: What's a good next test to add?**
A: A concurrency test of idempotency: two threads submitting the same key simultaneously must both get the same notification_id and one row in the DB (verifies the unique-constraint recovery path, not just the fast path).

---

## 12. Practicality / trade-offs (frequently asked)

**Q: Biggest weaknesses you're aware of?**
A:
- No dual-write protection yet (outbox needed).
- Static API keys, no rotation/scopes.
- No ordering guarantees — clients must not depend on notification order.
- Idempotency records accumulate forever — needs a TTL/retention policy.
- SQLite tests can't verify Postgres-specific behavior.

Naming your system's weaknesses confidently is a strong interview signal.

**Q: A client reports "notification stuck in QUEUED" — how do you debug?**
A: Check worker liveness and queue depth in RabbitMQ management; check the notification row and worker logs; check whether the message was ever published (outbox gap); if published but unacked, inspect the consumer; then look for provider failures in retry state and the DLQ.

**Q: Throughput capacity?**
A: Unmeasured — the README deliberately avoids assumed numbers; production capacity should come from load tests (Locust) against a production-like environment.

---

## 13. Rapid-fire library cheat sheet

| Library | Role in project | One-liner |
| --- | --- | --- |
| FastAPI | Web framework | Async REST with DI, auto OpenAPI docs |
| Pydantic | Validation | Typed request/response schemas, `422` on bad input |
| Uvicorn | ASGI server | Runs the FastAPI app |
| SQLAlchemy 2.0 | ORM | Models, sessions, repositories, 2.0 typed mappings |
| Alembic | Migrations | Versioned schema evolution |
| Psycopg | PG driver | PostgreSQL connectivity |
| python-dotenv | Config | Loads `.env` for DB URL, API keys |
| RabbitMQ | Broker | Buffers delivery tasks (filesystem:// transport in local dev) |
| Celery | Task queue | Distributed workers with retries, backoff, DLQ |
| Jinja2 | Templates | Renders notification subjects/bodies |
| HTTPX | HTTP client | SmsChannel calls the mock provider |
| Valkey (planned) | Rate limiting | Shared counters across API replicas |
| Locust (planned) | Load testing | Measures real throughput |
| pytest | Testing | Fixtures, dependency overrides, SQLite-backed API tests |
| Docker Compose | Orchestration | API, workers, Postgres, RabbitMQ, Mailpit, SMS provider |

### Key classes in the codebase

| Class | File | Responsibility |
| --- | --- | --- |
| `NotificationService` | `src/notifications/service.py` | Idempotent creation, duplicate/conflict resolution |
| `RecipientService` | `src/notifications/service.py` | Recipient registration, duplicate handling |
| `NotificationRepository` / `RecipientRepository` | `src/database/repository.py` | All DB access |
| `Notification` / `Recipient` | `src/database/models.py` | SQLAlchemy ORM models |
| `NotificationRequest` / `RecipientCreate` | `src/notifications/schemas.py` | Pydantic validation contracts |
| `get_client_id` | `src/auth/api_auth.py` | API-key auth dependency |
| `get_channel` | `src/notifications/factory.py` | Channel factory (Strategy) |
| `deliver_notification` | `src/workers/delivery_tasks.py` | Celery task: load → render → send → status update, with retry/DLQ/staleness logic |
| `celery_app` | `src/workers/celery_app.py` | Celery config: queues, late ack, JSON-only serialization |
| `render_notification` | `src/notifications/rendering.py` | Jinja2 template pair renderer |
| `NotificationChannel` (ABC) | `src/notifications/channels/base.py` | Strategy interface |
| `RenderedMessage` / `DeliveryResult` | `src/notifications/channels/base.py` | Frozen value objects |
| `compute_request_hash` | `src/notifications/idempotency.py` | Canonical SHA-256 request hash |
| `get_db` | `src/database/connection.py` | Session lifecycle dependency |

---

## 14. Practice questions to answer out loud

1. Explain the lifecycle of a notification from HTTP POST to final status.
2. How exactly does your idempotency implementation handle two identical concurrent requests?
3. Why a unique constraint instead of a SELECT FOR UPDATE?
4. What breaks if the process dies after `db.commit()` but before publishing to RabbitMQ, and how does the outbox pattern fix it?
5. When would you choose Kafka over RabbitMQ?
6. How would you add a new channel (e.g., push) with minimal changes?
7. How do you test the race-condition path of idempotency?
8. What is the status state machine of a notification (QUEUED → PROCESSING → RETRYING → SENT/DELIVERED/FAILED/DEAD_LETTERED)?
