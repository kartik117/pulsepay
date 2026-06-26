from __future__ import annotations

from contextlib import asynccontextmanager
from decimal import Decimal

import redis.asyncio as redis
from fastapi import FastAPI
from prometheus_client import make_asgi_app
from pydantic import BaseModel
from starlette.responses import JSONResponse

from pulsepay.config import settings
from pulsepay.metrics import fraud_checks_total
from pulsepay.services.fraud import scoring
from pulsepay.services.fraud.velocity import VelocityTracker


class ScoreRequest(BaseModel):
    payment_id: str
    customer_id: str
    amount: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = redis.from_url(settings.redis_url, decode_responses=True)
    app.state.velocity = VelocityTracker(app.state.redis)
    yield
    await app.state.redis.aclose()


app = FastAPI(title="pulsepay-fraud", lifespan=lifespan)
app.mount("/metrics", make_asgi_app())


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/score")
async def score(request: ScoreRequest) -> JSONResponse:
    velocity_count = await app.state.velocity.record_and_count(request.customer_id)
    risk_score, reasons = scoring.score(Decimal(request.amount), velocity_count)
    flagged = scoring.is_flagged(risk_score)

    fraud_checks_total.labels(outcome="flagged" if flagged else "clear").inc()

    return JSONResponse(
        {
            "payment_id": request.payment_id,
            "risk_score": risk_score,
            "flagged": flagged,
            "reasons": reasons,
        }
    )
