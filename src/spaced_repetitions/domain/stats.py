"""Domain models and repository port for spaced repetition statistics."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class DailyCount:
    """Count of reviews or due cards for a single UTC calendar day."""

    day: date
    count: int


@dataclass(frozen=True, slots=True)
class RatingBreakdown:
    """Distribution of FSRS ratings submitted during a period."""

    again: int
    hard: int
    good: int
    easy: int


@dataclass(frozen=True, slots=True)
class CardMaturityBreakdown:
    """Counts of cards grouped by learning stage and FSRS maturity."""

    new: int
    learning: int
    young: int
    mature: int
    relearning: int


@dataclass(frozen=True, slots=True)
class ReviewPeriodStats:
    """Aggregated review metrics returned by the persistence layer."""

    daily_counts: dict[date, int]
    ratings: RatingBreakdown
    review_state_total: int
    review_state_passed: int
    average_duration_ms: int | None


@dataclass(frozen=True, slots=True)
class CardStatsSnapshot:
    """Aggregated card counts and maturity distribution at a point in time."""

    total_cards: int
    due_now: int
    maturity: CardMaturityBreakdown


@dataclass(frozen=True, slots=True)
class StatsOverview:
    """Full statistics snapshot rendered by the Statistics dashboard."""

    days: int
    forecast_days: int
    total_cards: int
    due_now: int
    reviews_in_period: int
    reviews_today: int
    current_streak_days: int
    retention_rate: float | None
    average_duration_ms: int | None
    daily_reviews: tuple[DailyCount, ...]
    forecast: tuple[DailyCount, ...]
    ratings: RatingBreakdown
    maturity: CardMaturityBreakdown


class StatsRepository(Protocol):
    """Read-only analytics contract for card and review aggregations."""

    async def get_card_snapshot(
        self,
        deck_id: UUID | None,
        now: datetime,
    ) -> CardStatsSnapshot:
        """Compute total, due-now, and maturity counts for cards."""

    async def get_forecast_counts(
        self,
        deck_id: UUID | None,
        today: date,
        end_exclusive: datetime,
    ) -> dict[date, int]:
        """Count due cards per UTC day up to ``end_exclusive``."""

    async def get_review_period_stats(
        self,
        deck_id: UUID | None,
        since: datetime,
        until: datetime,
    ) -> ReviewPeriodStats:
        """Aggregate review logs within ``[since, until]``."""

    async def get_active_review_days(
        self,
        deck_id: UUID | None,
        until: datetime,
    ) -> list[date]:
        """Return distinct UTC review days up to ``until``, newest first."""
