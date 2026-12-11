"""Configuration des tests.

Les tests marqués « db » utilisent une vraie base PostgreSQL/PostGIS :
TEST_DATABASE_URL (par défaut postgresql+psycopg://immo:immo@localhost:5432/immo_test).
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://immo:immo@localhost:5432/immo_test"
)
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "DATABASE_URL": TEST_DB_URL,
        "SECRET_KEY": "test-secret-key-test-secret-key-0123456789",
        "COOKIE_SECURE": "false",
        "LOG_JSON": "false",
        "LOG_LEVEL": "WARNING",
        "STATIC_DIR": "/nonexistent",
        "IMAP_HOST": "",
    }
)

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def _ensure_database() -> None:
    url = make_url(TEST_DB_URL)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[None]:
    from alembic import command

    from recherches_immo.cli import _alembic_config

    _ensure_database()
    command.upgrade(_alembic_config(), "head")
    yield


TABLES = (
    "price_history, listings, raw_listings, processed_emails, job_runs, job_requests, searches, "
    "sources, users, app_settings, properties, property_prices, property_status_changes, "
    "property_notes, search_matches, geo_places, trusted_devices"
)


@pytest.fixture
def db(migrated_db: None) -> Iterator[Session]:
    from recherches_immo.core.db import get_engine, get_sessionmaker

    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    from recherches_immo.core.security import login_throttle

    login_throttle._failures.clear()
    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES
