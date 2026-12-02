"""PostgreSQL Unit of Work combining repositories under one transaction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from spaced_repetitions.repository.cards import PostgresCardRepository
from spaced_repetitions.repository.db import Database
from spaced_repetitions.repository.decks import PostgresDeckRepository
from spaced_repetitions.repository.reviews import PostgresReviewLogRepository
from spaced_repetitions.repository.stats import PostgresStatsRepository


class PostgresUnitOfWork:
    """Transactional bundle of PostgreSQL repositories."""

    def __init__(self, conn: AsyncConnection[DictRow]) -> None:
        """Bind all repositories to a single transactional connection."""
        self.decks = PostgresDeckRepository(conn)
        self.cards = PostgresCardRepository(conn)
        self.reviews = PostgresReviewLogRepository(conn)
        self.stats = PostgresStatsRepository(conn)


class PostgresUnitOfWorkFactory:
    """Factory creating transactional ``PostgresUnitOfWork`` scopes."""

    def __init__(self, database: Database) -> None:
        """Store the database connection pool."""
        self._database = database

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[PostgresUnitOfWork]:
        """Open a DB transaction and yield bound repositories."""
        async with self._database.transaction() as conn:
            yield PostgresUnitOfWork(conn)
