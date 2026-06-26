"""One-shot schema creation, run once by the `migrate` service in
docker-compose before any of the five app services start.

This exists because of a real bug hit while first running the full
stack: gateway, payment, notification, and audit each called init_db()
from their own startup path, so against a brand-new Postgres they all
raced to CREATE TABLE at once. SQLAlchemy's create_all() checks which
tables exist before creating the missing ones, but that check-then-create
isn't atomic across processes -- four services all saw "no tables yet"
and four issued CREATE TABLE payments simultaneously, and three of them
died on a duplicate-key error from pg_type the instant the first one's
transaction committed. Moving schema creation into a single migration
step that runs to completion before any service starts removes the
race instead of papering over it with a retry.
"""

import logging

from pulsepay.storage.db import init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> None:
    init_db()
    logger.info("schema migration complete")


if __name__ == "__main__":
    main()
