"""PostgreSQL repository for card metadata and FSRS schedules."""

from datetime import datetime
from typing import Final
from uuid import UUID

from psycopg import AsyncConnection, errors
from psycopg.rows import DictRow

from spaced_repetitions.domain.exceptions import ConflictError, NotFoundError
from spaced_repetitions.domain.models import (
    CardFilter,
    CardRecord,
    CardSchedule,
    CardState,
)

CARD_COLUMNS: Final[str] = (
    "id, deck_id, name, file_path, tags, state, step, stability, "
    "difficulty, due_at, last_review_at, reps, lapses, created_at, updated_at"
)

CARD_ALIAS_COLUMNS: Final[str] = (
    "c.id, c.deck_id, c.name, c.file_path, c.tags, c.state, c.step, "
    "c.stability, c.difficulty, c.due_at, c.last_review_at, c.reps, "
    "c.lapses, c.created_at, c.updated_at"
)

INSERT_CARD_SQL: Final[str] = (
    f"INSERT INTO cards ({CARD_COLUMNS}) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    f"RETURNING {CARD_COLUMNS}"
)

SELECT_CARD_BY_ID_SQL: Final[str] = (
    f"SELECT {CARD_COLUMNS} FROM cards WHERE id = %s"
)

SELECT_NEXT_DUE_CARD_SQL: Final[str] = (
    f"SELECT {CARD_COLUMNS} FROM cards "
    "WHERE deck_id = %s AND due_at <= %s "
    "ORDER BY due_at ASC, created_at ASC LIMIT 1"
)

UPDATE_CARD_SQL: Final[str] = (
    "UPDATE cards "
    "SET deck_id = %s, name = %s, file_path = %s, tags = %s, "
    "state = %s, step = %s, stability = %s, difficulty = %s, "
    "due_at = %s, last_review_at = %s, reps = %s, lapses = %s, "
    "updated_at = %s "
    f"WHERE id = %s RETURNING {CARD_COLUMNS}"
)

DELETE_CARD_SQL: Final[str] = (
    f"DELETE FROM cards WHERE id = %s RETURNING {CARD_COLUMNS}"
)


def _row_to_card_record(row: DictRow) -> CardRecord:
    schedule = CardSchedule(
        state=CardState(row["state"]),
        step=row["step"],
        stability=row["stability"],
        difficulty=row["difficulty"],
        due_at=row["due_at"],
        last_review_at=row["last_review_at"],
        reps=int(row["reps"]),
        lapses=int(row["lapses"]),
    )
    return CardRecord(
        id=row["id"],
        deck_id=row["deck_id"],
        name=row["name"],
        file_path=row["file_path"],
        tags=tuple(row["tags"]),
        schedule=schedule,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _optional_row_to_card(row: DictRow | None) -> CardRecord | None:
    if row is None:
        return None
    return _row_to_card_record(row)


def _collect_filter_clauses(
    card_filter: CardFilter,
) -> tuple[list[str], list[object]]:
    conditions: list[str] = []
    bind_values: list[object] = []

    if card_filter.deck_name is not None:
        conditions.append("d.name = %s")
        bind_values.append(card_filter.deck_name)
    if card_filter.deck_id is not None:
        conditions.append("c.deck_id = %s")
        bind_values.append(card_filter.deck_id)
    if card_filter.name is not None:
        conditions.append("c.name ILIKE %s")
        bind_values.append(f"%{card_filter.name}%")
    if card_filter.tag is not None:
        conditions.append("%s = ANY(c.tags)")
        bind_values.append(card_filter.tag)

    return conditions, bind_values


def _build_filter_query(
    card_filter: CardFilter,
) -> tuple[str, list[object]]:
    conditions, bind_values = _collect_filter_clauses(card_filter)
    join_sql = (
        ""
        if card_filter.deck_name is None
        else "JOIN decks AS d ON d.id = c.deck_id"
    )
    joined = " AND ".join(conditions)
    where_sql = f"WHERE {joined}" if joined else ""
    return (
        f"SELECT {CARD_ALIAS_COLUMNS} FROM cards AS c {join_sql} "
        f"{where_sql} ORDER BY c.created_at ASC, c.id ASC",
        bind_values,
    )


class PostgresCardRepository:
    """Raw SQL repository for card metadata and scheduling state."""

    def __init__(self, conn: AsyncConnection[DictRow]) -> None:
        """Bind repository to an active async psycopg connection."""
        self._conn = conn

    async def create(self, record: CardRecord) -> CardRecord:
        """Insert a card record into PostgreSQL."""
        sched = record.schedule
        query_params = (
            record.id,
            record.deck_id,
            record.name,
            record.file_path,
            list(record.tags),
            sched.state.value,
            sched.step,
            sched.stability,
            sched.difficulty,
            sched.due_at,
            sched.last_review_at,
            sched.reps,
            sched.lapses,
            record.created_at,
            record.updated_at,
        )
        try:
            cursor = await self._conn.execute(INSERT_CARD_SQL, query_params)
        except errors.ForeignKeyViolation as exc:
            raise NotFoundError(f"Deck {record.deck_id} not found") from exc
        except errors.UniqueViolation as exc:
            raise ConflictError(
                f"Card with file_path '{record.file_path}' already exists",
            ) from exc
        row = await cursor.fetchone()
        if row is None:
            raise RuntimeError("INSERT card did not return a row")
        return _row_to_card_record(row)

    async def get_by_id(self, card_id: UUID) -> CardRecord | None:
        """Fetch a single card record by ID."""
        cursor = await self._conn.execute(SELECT_CARD_BY_ID_SQL, (card_id,))
        return _optional_row_to_card(await cursor.fetchone())

    async def list_by_filter(
        self,
        card_filter: CardFilter,
    ) -> list[CardRecord]:
        """List cards matching all provided filter criteria."""
        query, bind_values = _build_filter_query(card_filter)
        cursor = await self._conn.execute(query, bind_values)
        rows = await cursor.fetchall()
        return [_row_to_card_record(row) for row in rows]

    async def get_next_due(
        self,
        deck_id: UUID,
        now: datetime,
    ) -> CardRecord | None:
        """Fetch the earliest due card in a deck as of ``now``."""
        cursor = await self._conn.execute(
            SELECT_NEXT_DUE_CARD_SQL,
            (deck_id, now),
        )
        return _optional_row_to_card(await cursor.fetchone())

    async def update(self, record: CardRecord) -> CardRecord | None:
        """Persist updated card metadata and FSRS schedule."""
        sched = record.schedule
        query_params = (
            record.deck_id,
            record.name,
            record.file_path,
            list(record.tags),
            sched.state.value,
            sched.step,
            sched.stability,
            sched.difficulty,
            sched.due_at,
            sched.last_review_at,
            sched.reps,
            sched.lapses,
            record.updated_at,
            record.id,
        )
        try:
            cursor = await self._conn.execute(UPDATE_CARD_SQL, query_params)
        except errors.ForeignKeyViolation as exc:
            raise NotFoundError(f"Deck {record.deck_id} not found") from exc
        except errors.UniqueViolation as exc:
            raise ConflictError(
                f"Card with file_path '{record.file_path}' already exists",
            ) from exc
        return _optional_row_to_card(await cursor.fetchone())

    async def delete(self, card_id: UUID) -> CardRecord | None:
        """Delete a card by ID and return the deleted record, if any."""
        cursor = await self._conn.execute(DELETE_CARD_SQL, (card_id,))
        return _optional_row_to_card(await cursor.fetchone())
