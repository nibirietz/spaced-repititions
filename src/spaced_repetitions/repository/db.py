"""PostgreSQL connection pool and yoyo migration helpers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Final

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool
from yoyo import get_backend, read_migrations

DEFAULT_MIN_POOL_SIZE: Final[int] = 1
DEFAULT_MAX_POOL_SIZE: Final[int] = 10
PG_PLAIN_PREFIX: Final[str] = "postgresql://"
PG_PSYCOPG_PREFIX: Final[str] = "postgresql+psycopg://"


def to_yoyo_dsn(database_url: str) -> str:
    """Convert a standard PostgreSQL URI to yoyo's psycopg v3 backend URI."""
    if database_url.startswith(PG_PSYCOPG_PREFIX):
        return database_url
    if database_url.startswith(PG_PLAIN_PREFIX):
        suffix = database_url.removeprefix(PG_PLAIN_PREFIX)
        return f"{PG_PSYCOPG_PREFIX}{suffix}"
    return database_url


def apply_migrations(database_url: str, migrations_dir: Path) -> None:
    """Apply all pending SQL migrations from ``migrations_dir``."""
    backend = get_backend(to_yoyo_dsn(database_url))
    migrations = read_migrations(str(migrations_dir))
    with closing(backend.connection), backend.lock():
        backend.apply_migrations(backend.to_apply(migrations))


class Database:
    """Async PostgreSQL connection pool built on psycopg v3."""

    def __init__(
        self,
        dsn: str,
        min_size: int = DEFAULT_MIN_POOL_SIZE,
        max_size: int = DEFAULT_MAX_POOL_SIZE,
    ) -> None:
        """Configure the connection pool without opening it immediately."""
        self._pool: AsyncConnectionPool[AsyncConnection[DictRow]] = (
            AsyncConnectionPool(
                conninfo=dsn,
                min_size=min_size,
                max_size=max_size,
                open=False,
                connection_class=AsyncConnection[DictRow],
                kwargs={"row_factory": dict_row},
            )
        )

    async def open(self) -> None:
        """Open the connection pool and wait until ready."""
        await self._pool.open(wait=True)

    async def close(self) -> None:
        """Close all pooled connections."""
        await self._pool.close()

    @asynccontextmanager
    async def connection(self) -> AsyncIterator[AsyncConnection[DictRow]]:
        """Yield a single pooled connection."""
        async with self._pool.connection() as conn:
            yield conn

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncConnection[DictRow]]:
        """Yield a pooled connection wrapped in an explicit DB transaction."""
        async with self._pool.connection() as conn, conn.transaction():
            yield conn
