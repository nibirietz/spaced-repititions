"""Integration test fixtures backed by PostgreSQL 18 in testcontainers."""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from testcontainers.community.postgres import PostgresContainer

from spaced_repetitions.repository.db import Database, apply_migrations

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Start an ephemeral PostgreSQL 18 container and apply SQL migrations."""
    with PostgresContainer("postgres:18-alpine", driver=None) as container:
        raw_url = container.get_connection_url()
        dsn = raw_url.replace("postgresql+psycopg2://", "postgresql://")
        apply_migrations(dsn, MIGRATIONS_DIR)
        yield dsn


@pytest.fixture
async def database(postgres_url: str) -> AsyncIterator[Database]:
    """Provide an open Database pool and clean tables after each test."""
    db = Database(dsn=postgres_url, min_size=1, max_size=4)
    await db.open()
    try:
        yield db
    finally:
        async with db.transaction() as conn:
            await conn.execute(
                "TRUNCATE TABLE review_logs, cards, decks CASCADE",
            )
        await db.close()
