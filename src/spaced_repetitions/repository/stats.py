"""PostgreSQL repository for spaced repetition statistics queries."""

from datetime import date, datetime
from typing import Final
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from spaced_repetitions.domain.stats import (
    CardMaturityBreakdown,
    CardStatsSnapshot,
    RatingBreakdown,
    ReviewPeriodStats,
)

MATURE_STABILITY_DAYS: Final[float] = 21.0

SELECT_CARD_SNAPSHOT_SQL: Final[str] = """
SELECT
    COUNT(*) AS total_cards,
    COUNT(*) FILTER (WHERE due_at <= %s) AS due_now,
    COUNT(*) FILTER (WHERE reps = 0) AS new_cards,
    COUNT(*) FILTER (WHERE state = 'learning' AND reps > 0) AS learning_cards,
    COUNT(*) FILTER (
        WHERE state = 'review' AND COALESCE(stability, 0) < %s
    ) AS young_cards,
    COUNT(*) FILTER (
        WHERE state = 'review' AND COALESCE(stability, 0) >= %s
    ) AS mature_cards,
    COUNT(*) FILTER (WHERE state = 'relearning') AS relearning_cards
FROM cards
WHERE (%s::uuid IS NULL OR deck_id = %s::uuid)
"""

SELECT_FORECAST_SQL: Final[str] = """
SELECT
    GREATEST((due_at AT TIME ZONE 'UTC')::date, %s::date) AS forecast_day,
    COUNT(*) AS due_count
FROM cards
WHERE due_at < %s
  AND (%s::uuid IS NULL OR deck_id = %s::uuid)
GROUP BY forecast_day
ORDER BY forecast_day ASC
"""

SELECT_DAILY_REVIEWS_SQL: Final[str] = """
SELECT
    (rl.reviewed_at AT TIME ZONE 'UTC')::date AS review_day,
    COUNT(*) AS review_count
FROM review_logs AS rl
JOIN cards AS c ON c.id = rl.card_id
WHERE rl.reviewed_at >= %s
  AND rl.reviewed_at <= %s
  AND (%s::uuid IS NULL OR c.deck_id = %s::uuid)
GROUP BY review_day
ORDER BY review_day ASC
"""

SELECT_REVIEW_SUMMARY_SQL: Final[str] = """
SELECT
    COUNT(*) FILTER (WHERE rl.rating = 1) AS rating_again,
    COUNT(*) FILTER (WHERE rl.rating = 2) AS rating_hard,
    COUNT(*) FILTER (WHERE rl.rating = 3) AS rating_good,
    COUNT(*) FILTER (WHERE rl.rating = 4) AS rating_easy,
    COUNT(*) FILTER (WHERE rl.state_before = 'review') AS review_state_total,
    COUNT(*) FILTER (
        WHERE rl.state_before = 'review' AND rl.rating > 1
    ) AS review_state_passed,
    ROUND(AVG(rl.review_duration_ms)) AS avg_duration_ms
FROM review_logs AS rl
JOIN cards AS c ON c.id = rl.card_id
WHERE rl.reviewed_at >= %s
  AND rl.reviewed_at <= %s
  AND (%s::uuid IS NULL OR c.deck_id = %s::uuid)
"""

SELECT_ACTIVE_DAYS_SQL: Final[str] = """
SELECT DISTINCT (rl.reviewed_at AT TIME ZONE 'UTC')::date AS review_day
FROM review_logs AS rl
JOIN cards AS c ON c.id = rl.card_id
WHERE rl.reviewed_at <= %s
  AND (%s::uuid IS NULL OR c.deck_id = %s::uuid)
ORDER BY review_day DESC
"""


def _row_to_card_snapshot(row: DictRow) -> CardStatsSnapshot:
    maturity = CardMaturityBreakdown(
        new=int(row["new_cards"]),
        learning=int(row["learning_cards"]),
        young=int(row["young_cards"]),
        mature=int(row["mature_cards"]),
        relearning=int(row["relearning_cards"]),
    )
    return CardStatsSnapshot(
        total_cards=int(row["total_cards"]),
        due_now=int(row["due_now"]),
        maturity=maturity,
    )


def _row_to_review_period(
    summary_row: DictRow,
    daily_counts: dict[date, int],
) -> ReviewPeriodStats:
    avg_raw = summary_row["avg_duration_ms"]
    ratings = RatingBreakdown(
        again=int(summary_row["rating_again"]),
        hard=int(summary_row["rating_hard"]),
        good=int(summary_row["rating_good"]),
        easy=int(summary_row["rating_easy"]),
    )
    return ReviewPeriodStats(
        daily_counts=daily_counts,
        ratings=ratings,
        review_state_total=int(summary_row["review_state_total"]),
        review_state_passed=int(summary_row["review_state_passed"]),
        average_duration_ms=None if avg_raw is None else int(avg_raw),
    )


async def _fetch_daily_counts(
    conn: AsyncConnection[DictRow],
    query_params: tuple[datetime, datetime, UUID | None, UUID | None],
) -> dict[date, int]:
    cursor = await conn.execute(SELECT_DAILY_REVIEWS_SQL, query_params)
    rows = await cursor.fetchall()
    return {row["review_day"]: int(row["review_count"]) for row in rows}


class PostgresStatsRepository:
    """Raw SQL repository for dashboard statistics and FSRS analytics."""

    def __init__(self, conn: AsyncConnection[DictRow]) -> None:
        """Bind repository to an active async psycopg connection."""
        self._conn = conn

    async def get_card_snapshot(
        self,
        deck_id: UUID | None,
        now: datetime,
    ) -> CardStatsSnapshot:
        """Compute total, due-now, and maturity counts for cards."""
        query_params = (
            now,
            MATURE_STABILITY_DAYS,
            MATURE_STABILITY_DAYS,
            deck_id,
            deck_id,
        )
        cursor = await self._conn.execute(
            SELECT_CARD_SNAPSHOT_SQL,
            query_params,
        )
        row = await cursor.fetchone()
        if row is None:
            raise RuntimeError("Card stats query did not return a row")
        return _row_to_card_snapshot(row)

    async def get_forecast_counts(
        self,
        deck_id: UUID | None,
        today: date,
        end_exclusive: datetime,
    ) -> dict[date, int]:
        """Count due cards per UTC day up to ``end_exclusive``."""
        query_params = (today, end_exclusive, deck_id, deck_id)
        cursor = await self._conn.execute(SELECT_FORECAST_SQL, query_params)
        rows = await cursor.fetchall()
        return {row["forecast_day"]: int(row["due_count"]) for row in rows}

    async def get_review_period_stats(
        self,
        deck_id: UUID | None,
        since: datetime,
        until: datetime,
    ) -> ReviewPeriodStats:
        """Aggregate review logs within ``[since, until]``."""
        query_params = (since, until, deck_id, deck_id)
        daily_counts = await _fetch_daily_counts(self._conn, query_params)
        summary_cursor = await self._conn.execute(
            SELECT_REVIEW_SUMMARY_SQL,
            query_params,
        )
        summary_row = await summary_cursor.fetchone()
        if summary_row is None:
            raise RuntimeError("Review summary query did not return a row")
        return _row_to_review_period(summary_row, daily_counts)

    async def get_active_review_days(
        self,
        deck_id: UUID | None,
        until: datetime,
    ) -> list[date]:
        """Return distinct UTC review days up to ``until``, newest first."""
        cursor = await self._conn.execute(
            SELECT_ACTIVE_DAYS_SQL,
            (until, deck_id, deck_id),
        )
        rows = await cursor.fetchall()
        return [row["review_day"] for row in rows]
