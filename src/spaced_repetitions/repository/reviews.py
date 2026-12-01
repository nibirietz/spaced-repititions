"""PostgreSQL repository for card review logs."""

from typing import Final
from uuid import UUID

from psycopg import AsyncConnection, errors
from psycopg.rows import DictRow

from spaced_repetitions.domain.exceptions import NotFoundError
from spaced_repetitions.domain.models import CardState, Rating, ReviewLog

REVIEW_COLUMNS: Final[str] = (
    "id, card_id, rating, reviewed_at, state_before, stability_before, "
    "difficulty_before, scheduled_days, review_duration_ms"
)

INSERT_REVIEW_SQL: Final[str] = (
    f"INSERT INTO review_logs ({REVIEW_COLUMNS}) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
    f"RETURNING {REVIEW_COLUMNS}"
)

SELECT_REVIEWS_BY_CARD_SQL: Final[str] = (
    f"SELECT {REVIEW_COLUMNS} FROM review_logs "
    "WHERE card_id = %s ORDER BY reviewed_at DESC, id DESC"
)


def _row_to_review_log(row: DictRow) -> ReviewLog:
    return ReviewLog(
        id=row["id"],
        card_id=row["card_id"],
        rating=Rating(int(row["rating"])),
        reviewed_at=row["reviewed_at"],
        state_before=CardState(row["state_before"]),
        stability_before=row["stability_before"],
        difficulty_before=row["difficulty_before"],
        scheduled_days=int(row["scheduled_days"]),
        review_duration_ms=row["review_duration_ms"],
    )


class PostgresReviewLogRepository:
    """Raw SQL repository for persisting and reading review history."""

    def __init__(self, conn: AsyncConnection[DictRow]) -> None:
        """Bind repository to an active async psycopg connection."""
        self._conn = conn

    async def create(self, review_log: ReviewLog) -> ReviewLog:
        """Insert a review log entry."""
        query_params = (
            review_log.id,
            review_log.card_id,
            int(review_log.rating),
            review_log.reviewed_at,
            review_log.state_before.value,
            review_log.stability_before,
            review_log.difficulty_before,
            review_log.scheduled_days,
            review_log.review_duration_ms,
        )
        try:
            cursor = await self._conn.execute(INSERT_REVIEW_SQL, query_params)
        except errors.ForeignKeyViolation as exc:
            raise NotFoundError(
                f"Card {review_log.card_id} not found",
            ) from exc
        row = await cursor.fetchone()
        if row is None:
            raise RuntimeError("INSERT review_log did not return a row")
        return _row_to_review_log(row)

    async def list_by_card(self, card_id: UUID) -> list[ReviewLog]:
        """Return review history for a card, newest first."""
        cursor = await self._conn.execute(
            SELECT_REVIEWS_BY_CARD_SQL,
            (card_id,),
        )
        rows = await cursor.fetchall()
        return [_row_to_review_log(row) for row in rows]
