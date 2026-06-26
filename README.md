# PulsePay

High-throughput payment processing microservices — five event-driven services targeting 10K TPS, built to demonstrate production reliability patterns (idempotency, circuit breaking, dead-letter recovery) rather than just a happy-path payment flow.

## Planned architecture

```
Client -> API Gateway -> Payment Service -> Kafka (Avro) -> Fraud Detection
                              |                                  |
                              v                                  v
                         Redis (idempotency)              Notification Service
                              |
                              v
                         Audit Service -> PostgreSQL
```

## Planned stack

Spring Boot + Java 21 · Kafka + Avro / Schema Registry · Redis · Resilience4j · PostgreSQL · Testcontainers · Prometheus + Grafana · Docker Compose

## Status

Planned — design complete, scaffolding in progress. Target metrics: 10K TPS at p99 ~118ms, 100% message recovery via DLQ, circuit breaker restore within 30s.
