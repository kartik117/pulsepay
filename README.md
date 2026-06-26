# PulsePay

[![CI](https://github.com/kartik117/pulsepay/actions/workflows/ci.yml/badge.svg)](https://github.com/kartik117/pulsepay/actions/workflows/ci.yml)

Five small event-driven services that process a payment from request to terminal status — built to exercise the reliability patterns that actually separate a payment pipeline from a CRUD app: idempotent retries, a circuit breaker around the one synchronous dependency, and a tamper-evident audit trail. Not a real payment processor (there's no card network integration, no PCI scope) — a demonstration of the patterns one would sit on top of.

![Live Grafana dashboard during a load test: request rate, processed/flagged/manual-review split, fraud outcomes, circuit breaker state, and p50/p95/p99 latency](.github/assets/grafana-dashboard.png)

## How it works

```
client --POST /payments--> gateway --payments.requested--> redpanda
                              |                                |
                       idempotency (redis)                     v
                                                              payment ---POST /score (circuit breaker)---> fraud --velocity INCR--> redis
                                                                |
                                              payments.processed / payments.flagged
                                                                |
                                                                v
                                                            redpanda --> notification, audit (hash-chained)
```

![Architecture diagram](.github/assets/architecture.png)

Gateway is the only service with a public HTTP surface (`POST /payments`, `GET /payments/{id}`). The other four are Kafka consumers — except `fraud`, which `payment` calls synchronously over HTTP because the fraud decision has to gate the payment's terminal status before the next event fires; it can't be just another async consumer reacting after the fact.

## Reliability patterns

- **Idempotency** — `POST /payments` with an `Idempotency-Key` header is safe to retry. Redis `SETNX` claims the key atomically; the first request to claim it proceeds, every retry gets back the exact cached response instead of creating a second payment.
- **Circuit breaker** — `payment`'s call to `fraud` is wrapped in an [aiobreaker](https://github.com/arlyon/aiobreaker) `CircuitBreaker`. After 5 consecutive failures it trips open and stops calling out for 30s, so payments fall back to `pending_manual_review` immediately instead of queuing behind a dependency that isn't coming back soon.
- **Hash-chained audit log** — every event `audit` sees gets a row whose hash covers its payload *and* the previous row's hash. Editing or deleting a row breaks verification for every row recorded after it — the blockchain idea, minus distributed consensus, applied to one Postgres table. `AuditRepository.verify_chain()` walks the table and confirms it.
- **Rule-based fraud scoring, on purpose** — amount thresholds + a Redis velocity counter, not ML. There's no labeled fraud data for this project, so a trained model would be overfit noise dressed up as a probability. Every score comes with the reasons that produced it.

## Stack

Python 3.11 · FastAPI · aiokafka · Redpanda · SQLAlchemy + Postgres · Redis · aiobreaker · Prometheus + Grafana · pytest · Docker Compose

## Running it

```bash
docker compose up -d --build
curl -X POST http://localhost:8001/payments \
  -H "Content-Type: application/json" \
  -d '{"customer_id":"cust-1","amount":"150.00","currency":"USD","merchant_id":"merch-1"}'
# {"payment_id": "...", "status": "pending"}

curl http://localhost:8001/payments/<payment_id>
# status moves to "processed" / "flagged" / "pending_manual_review" within ~1s
```

Grafana is at `localhost:3000` (anonymous viewer access enabled), Prometheus at `localhost:9090`. The dashboard is provisioned automatically — no manual import.

**Local development (no Docker):**

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest        # 24 tests, all mocked -- no Postgres/Redis/Kafka needed
ruff check .
```

## Engineering notes

Two real bugs, both only found by actually running the stack, not from the unit tests:

**Schema creation race.** The first version had `gateway`, `payment`, `notification`, and `audit` each call `init_db()` from their own startup path. Against a brand-new Postgres, all four raced to `CREATE TABLE` at once — SQLAlchemy's `create_all()` checks which tables exist before creating the missing ones, but that check-then-create isn't atomic across processes. Three of the four died on a `pg_type` duplicate-key error the instant the first one's transaction committed. Fixed by pulling schema creation into a one-shot `migrate` service that runs to completion before any app service starts.

**Circuit breaker listener crashed on its first real trip.** `aiobreaker` hands its state-change listener `CircuitClosedState`/`CircuitOpenState` *objects*, not the `CircuitBreakerState` enum directly — calling `.name` on the object itself raises `AttributeError` (the enum is one level down, at `.state.name`). None of the circuit breaker unit tests caught this because none of them attached a listener; `make_fraud_breaker()` does, in production. Found by stopping the `fraud` container and watching `payment` crash instead of logging a clean state transition. Fixed, and a regression test now attaches the real listener so this class of bug can't go unnoticed again.

Both are visible in the commit history with the full story, not just the fix.

**Load test** (`scripts/load_test.py`, 500 requests at concurrency 50, against all ten containers running on one laptop — not a provisioned cluster, so read this as a floor, not a capacity claim): 355 req/s, 500/500 success, p50 132ms / p95 180ms / p99 200ms.

**Known simplifications:** velocity tracking is a fixed 60s window (Redis `INCR` + `EXPIRE`), not a true sliding window — cheaper (one round trip instead of a sorted-set pipeline) at the cost of undercounting a burst that straddles a window boundary. Notification "sending" is a log line plus a DB row; no real email/SMS provider is wired up. All five services share one Dockerfile and differ only by the command docker-compose gives them.
