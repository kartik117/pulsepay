import fakeredis
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from pulsepay.storage.db import init_db


@pytest.fixture
def session_factory():
    """An in-memory SQLite engine with the real schema, shared across a
    single connection (StaticPool) so every session in a test sees the
    same data -- the default SQLite-in-memory behavior is one database
    *per connection*, which silently breaks any test that opens more
    than one session.
    """
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    init_db(bind_engine=engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
async def fake_redis():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    yield client
    await client.aclose()
