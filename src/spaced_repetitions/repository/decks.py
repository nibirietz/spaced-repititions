"""PostgreSQL repository for decks."""

from datetime import datetime
from typing import Final
from uuid import UUID

from psycopg import AsyncConnection, errors
from psycopg.rows import DictRow

from spaced_repetitions.domain.exceptions import ConflictError
from spaced_repetitions.domain.models import Deck, DeckStats

INSERT_DECK_SQL: Final[str] = """
INSERT INTO decks (id, name, description, created_at, updated_at)
VALUES (%s, %s, %s, %s, %s)
RETURNING id, name, description, created_at, updated_at
"""

SELECT_DECK_BY_ID_SQL: Final[str] = """
SELECT id, name, description, created_at, updated_at
FROM decks
WHERE id = %s
"""

SELECT_DECK_BY_NAME_SQL: Final[str] = """
SELECT id, name, description, created_at, updated_at
FROM decks
WHERE name = %s
"""

SELECT_DECKS_WITH_STATS_SQL: Final[str] = """
SELECT
    d.id,
    d.name,
    d.description,
    d.created_at,
    d.updated_at,
    COUNT(c.id) AS total_cards,
    COUNT(c.id) FILTER (WHERE c.due_at <= %s) AS due_cards
FROM decks AS d
LEFT JOIN cards AS c ON c.deck_id = d.id
GROUP BY d.id
ORDER BY d.created_at ASC, d.id ASC
"""

UPDATE_DECK_SQL: Final[str] = """
UPDATE decks
SET name = %s, description = %s, updated_at = %s
WHERE id = %s
RETURNING id, name, description, created_at, updated_at
"""

DELETE_DECK_SQL: Final[str] = """
DELETE FROM decks
WHERE id = %s
RETURNING id
"""


def _row_to_deck(row: DictRow) -> Deck:
    return Deck(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_deck_stats(row: DictRow) -> DeckStats:
    return DeckStats(
        deck=_row_to_deck(row),
        total_cards=int(row["total_cards"]),
        due_cards=int(row["due_cards"]),
    )


class PostgresDeckRepository:
    """Raw SQL repository for managing decks in PostgreSQL."""

    def __init__(self, conn: AsyncConnection[DictRow]) -> None:
        """Bind repository to an active async psycopg connection."""
        self._conn = conn

    async def create(self, deck: Deck) -> Deck:
        """Insert a new deck and return the persisted record."""
        query_params = (
            deck.id,
            deck.name,
            deck.description,
            deck.created_at,
            deck.updated_at,
        )
        try:
            cursor = await self._conn.execute(INSERT_DECK_SQL, query_params)
        except errors.UniqueViolation as exc:
            raise ConflictError(
                f"Deck with name '{deck.name}' already exists",
            ) from exc
        row = await cursor.fetchone()
        if row is None:
            raise RuntimeError("INSERT deck did not return a row")
        return _row_to_deck(row)

    async def get_by_id(self, deck_id: UUID) -> Deck | None:
        """Fetch a deck by its primary key."""
        cursor = await self._conn.execute(SELECT_DECK_BY_ID_SQL, (deck_id,))
        row = await cursor.fetchone()
        if row is None:
            return None
        return _row_to_deck(row)

    async def get_by_name(self, name: str) -> Deck | None:
        """Fetch a deck by its unique name."""
        cursor = await self._conn.execute(SELECT_DECK_BY_NAME_SQL, (name,))
        row = await cursor.fetchone()
        if row is None:
            return None
        return _row_to_deck(row)

    async def list_with_stats(self, now: datetime) -> list[DeckStats]:
        """List all decks together with total and due card counts."""
        cursor = await self._conn.execute(SELECT_DECKS_WITH_STATS_SQL, (now,))
        rows = await cursor.fetchall()
        return [_row_to_deck_stats(row) for row in rows]

    async def update(
        self,
        deck_id: UUID,
        name: str,
        description: str,
        updated_at: datetime,
    ) -> Deck | None:
        """Update deck fields and return the updated deck, or None."""
        query_params = (name, description, updated_at, deck_id)
        try:
            cursor = await self._conn.execute(UPDATE_DECK_SQL, query_params)
        except errors.UniqueViolation as exc:
            raise ConflictError(
                f"Deck with name '{name}' already exists",
            ) from exc
        row = await cursor.fetchone()
        if row is None:
            return None
        return _row_to_deck(row)

    async def delete(self, deck_id: UUID) -> bool:
        """Delete a deck by ID and return whether a row was removed."""
        cursor = await self._conn.execute(DELETE_DECK_SQL, (deck_id,))
        row = await cursor.fetchone()
        return row is not None
