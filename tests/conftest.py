import os
import uuid
from datetime import datetime, timezone

import psycopg
import pytest
from psycopg import sql

from nixvert.db import Database
from nixvert.providers import PrivateAssetStore
from nixvert.worker import Worker


@pytest.fixture
def db():
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.fail(
            "TEST_DATABASE_URL is required: acceptance tests need real disposable PostgreSQL"
        )
    schema = "test_" + uuid.uuid4().hex
    database = Database(dsn, schema)
    database.migrate()
    yield database
    with psycopg.connect(dsn) as conn:
        conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def clock():
    # Fixed local business hour; external provider signatures use real wall clock.
    return [datetime(2026, 11, 5, 10, tzinfo=timezone.utc)]


@pytest.fixture
def worker(db, tmp_path, clock):
    return Worker(
        db,
        founder_token="test-founder-separated-token",
        store=PrivateAssetStore(tmp_path / "media"),
        clock=lambda: clock[0],
    )


@pytest.fixture
def token():
    return "test-founder-separated-token"
