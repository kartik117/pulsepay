"""Regenerates .github/assets/architecture.png.

Not part of the app -- a one-off documentation tool. Run with:
    pip install diagrams && python scripts/architecture_diagram.py
(requires graphviz: `brew install graphviz` / `apt install graphviz`)
"""

from diagrams import Cluster, Diagram, Edge
from diagrams.onprem.client import Client
from diagrams.onprem.database import PostgreSQL
from diagrams.onprem.inmemory import Redis
from diagrams.onprem.monitoring import Grafana, Prometheus
from diagrams.onprem.queue import Kafka
from diagrams.programming.language import Python

graph_attr = {"fontsize": "14", "bgcolor": "white", "pad": "0.4", "nodesep": "0.6", "ranksep": "0.9"}

with Diagram(
    "PulsePay Architecture",
    filename=".github/assets/architecture",
    show=False,
    direction="LR",
    graph_attr=graph_attr,
):
    client = Client("client")
    gateway = Python("gateway\n(FastAPI)")

    broker = Kafka("redpanda\n(payments.* topics)")

    with Cluster("Payment processing"):
        payment = Python("payment\n(consumer)")
        fraud = Python("fraud\n(FastAPI)")
        redis = Redis("redis\n(idempotency +\nvelocity)")

        payment >> Edge(label="POST /score\n(circuit breaker)", style="dashed") >> fraud
        fraud >> Edge(label="velocity INCR", style="dashed") >> redis

    with Cluster("Downstream consumers"):
        notification = Python("notification\n(consumer)")
        audit = Python("audit\n(consumer)")

    postgres = PostgreSQL("postgres\n(payments, notifications,\naudit_log)")

    with Cluster("Observability"):
        prometheus = Prometheus("prometheus")
        grafana = Grafana("grafana")
        prometheus >> grafana

    client >> Edge(label="POST /payments") >> gateway
    gateway >> Edge(style="dashed") >> redis
    gateway >> Edge(label="payments.requested") >> broker
    broker >> Edge() >> payment

    payment >> Edge(label="payments.processed /\npayments.flagged") >> broker
    broker >> notification
    broker >> audit

    gateway >> Edge(style="dotted") >> postgres
    payment >> Edge(style="dotted") >> postgres
    notification >> Edge(style="dotted") >> postgres
    audit >> Edge(label="hash-chained rows", style="dotted") >> postgres

    [gateway, fraud, payment, notification, audit] >> Edge(style="dotted", color="gray") >> prometheus
