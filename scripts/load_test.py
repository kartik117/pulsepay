"""Small async load test against a running docker-compose stack.

Not a substitute for a real load-testing tool (Locust, k6) -- this is
just enough to put a real, locally-measured number next to the
architecture instead of an invented one. Numbers are for a single
laptop running all ten containers at once (Postgres, Redis, Redpanda,
five app services, Prometheus, Grafana all sharing one machine's CPU),
not a provisioned cluster, so treat them as a lower bound, not a
production capacity claim.

Usage:
    python scripts/load_test.py --requests 500 --concurrency 50
"""

from __future__ import annotations

import argparse
import asyncio
import random
import time

import httpx

GATEWAY_URL = "http://localhost:8001"


async def send_one(client: httpx.AsyncClient, i: int) -> tuple[float, int]:
    payload = {
        "customer_id": f"loadtest-{i % 200}",
        "amount": f"{random.uniform(5, 500):.2f}",
        "currency": "USD",
        "merchant_id": "merch-loadtest",
    }
    start = time.perf_counter()
    response = await client.post(f"{GATEWAY_URL}/payments", json=payload)
    elapsed = time.perf_counter() - start
    return elapsed, response.status_code


async def run(total_requests: int, concurrency: int) -> None:
    latencies: list[float] = []
    statuses: list[int] = []
    semaphore = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(timeout=10.0) as client:

        async def bounded(i: int) -> None:
            async with semaphore:
                elapsed, status = await send_one(client, i)
                latencies.append(elapsed)
                statuses.append(status)

        start = time.perf_counter()
        await asyncio.gather(*(bounded(i) for i in range(total_requests)))
        wall_clock = time.perf_counter() - start

    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p95 = latencies[int(len(latencies) * 0.95)]
    p99 = latencies[int(len(latencies) * 0.99)]
    ok = sum(1 for s in statuses if s == 202)

    print(f"requests:      {total_requests}")
    print(f"concurrency:   {concurrency}")
    print(f"wall clock:    {wall_clock:.2f}s")
    print(f"throughput:    {total_requests / wall_clock:.1f} req/s")
    print(f"success rate:  {ok}/{total_requests}")
    print(f"latency p50:   {p50 * 1000:.1f}ms")
    print(f"latency p95:   {p95 * 1000:.1f}ms")
    print(f"latency p99:   {p99 * 1000:.1f}ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=int, default=500)
    parser.add_argument("--concurrency", type=int, default=50)
    args = parser.parse_args()
    asyncio.run(run(args.requests, args.concurrency))
