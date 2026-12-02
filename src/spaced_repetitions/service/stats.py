"""Application service for computing spaced repetition analytics."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Final
from uuid import UUID

from spaced_repetitions.domain.exceptions import NotFoundError, ValidationError
from spaced_repetitions.domain.ports import UnitOfWork, UnitOfWorkFactory
from spaced_repetitions.domain.stats import (
    CardStatsSnapshot,
    DailyCount,
    ReviewPeriodStats,
    StatsOverview,
)
from spaced_repetitions.service.common import resolve_utc_now

DEFAULT_PERIOD_DAYS: Final[int] = 30
DEFAULT_FORECAST_DAYS: Final[int] = 14
MIN_DAYS: Final[int] = 1
MAX_PERIOD_DAYS: Final[int] = 365
MAX_FORECAST_DAYS: Final[int] = 90
ONE_DAY: Final[int] = 1
RETENTION_PRECISION: Final[int] = 4


@dataclass(frozen=True, slots=True)
class _RawStatsBundle:
    card_snapshot: CardStatsSnapshot
    forecast_counts: dict[date, int]
    review_stats: ReviewPeriodStats
    active_days: list[date]


def _validate_windows(days: int, forecast_days: int) -> None:
    if not (MIN_DAYS <= days <= MAX_PERIOD_DAYS):
        raise ValidationError(
            f"days must be between {MIN_DAYS} and {MAX_PERIOD_DAYS}",
        )
    if not (MIN_DAYS <= forecast_days <= MAX_FORECAST_DAYS):
        raise ValidationError(
            f"forecast_days must be between {MIN_DAYS} and {MAX_FORECAST_DAYS}",
        )


def _compute_streak(active_days: list[date], today: date) -> int:
    day_set = set(active_days)
    yesterday = today - timedelta(days=ONE_DAY)
    if today in day_set:
        cursor_day = today
    elif yesterday in day_set:
        cursor_day = yesterday
    else:
        return 0

    streak = 0
    while cursor_day in day_set:
        streak += 1
        cursor_day -= timedelta(days=ONE_DAY)
    return streak


def _fill_daily_series(
    start_day: date,
    length: int,
    counts: dict[date, int],
) -> tuple[DailyCount, ...]:
    return tuple(
        DailyCount(
            day=start_day + timedelta(days=offset),
            count=counts.get(start_day + timedelta(days=offset), 0),
        )
        for offset in range(length)
    )


def _compute_retention(review_stats: ReviewPeriodStats) -> float | None:
    if review_stats.review_state_total == 0:
        return None
    ratio = review_stats.review_state_passed / review_stats.review_state_total
    return round(ratio, RETENTION_PRECISION)


async def _fetch_raw_bundle(
    uow: UnitOfWork,
    deck_id: UUID | None,
    utc_now: datetime,
    days: int,
    forecast_days: int,
) -> _RawStatsBundle:
    today = utc_now.date()
    since = datetime.combine(
        today - timedelta(days=days - ONE_DAY),
        time.min,
        tzinfo=UTC,
    )
    forecast_end = datetime.combine(
        today + timedelta(days=forecast_days),
        time.min,
        tzinfo=UTC,
    )
    return _RawStatsBundle(
        card_snapshot=await uow.stats.get_card_snapshot(deck_id, utc_now),
        forecast_counts=await uow.stats.get_forecast_counts(
            deck_id,
            today,
            forecast_end,
        ),
        review_stats=await uow.stats.get_review_period_stats(
            deck_id,
            since,
            utc_now,
        ),
        active_days=await uow.stats.get_active_review_days(deck_id, utc_now),
    )


class StatsService:
    """Computes study activity, forecast, retention, and maturity analytics."""

    def __init__(self, uow_factory: UnitOfWorkFactory) -> None:
        """Store transactional unit-of-work factory."""
        self._uow_factory = uow_factory

    async def get_overview(
        self,
        *,
        deck_id: UUID | None = None,
        days: int = DEFAULT_PERIOD_DAYS,
        forecast_days: int = DEFAULT_FORECAST_DAYS,
        now: datetime | None = None,
    ) -> StatsOverview:
        """Build a full statistics overview for all decks or a single deck."""
        _validate_windows(days, forecast_days)
        utc_now = resolve_utc_now(now)
        today = utc_now.date()

        async with self._uow_factory.begin() as uow:
            if deck_id is not None and await uow.decks.get_by_id(deck_id) is None:
                raise NotFoundError(f"Deck {deck_id} not found")
            bundle = await _fetch_raw_bundle(
                uow,
                deck_id,
                utc_now,
                days,
                forecast_days,
            )

        daily_reviews = _fill_daily_series(
            today - timedelta(days=days - ONE_DAY),
            days,
            bundle.review_stats.daily_counts,
        )
        return StatsOverview(
            days=days,
            forecast_days=forecast_days,
            total_cards=bundle.card_snapshot.total_cards,
            due_now=bundle.card_snapshot.due_now,
            reviews_in_period=sum(entry.count for entry in daily_reviews),
            reviews_today=bundle.review_stats.daily_counts.get(today, 0),
            current_streak_days=_compute_streak(bundle.active_days, today),
            retention_rate=_compute_retention(bundle.review_stats),
            average_duration_ms=bundle.review_stats.average_duration_ms,
            daily_reviews=daily_reviews,
            forecast=_fill_daily_series(
                today,
                forecast_days,
                bundle.forecast_counts,
            ),
            ratings=bundle.review_stats.ratings,
            maturity=bundle.card_snapshot.maturity,
        )
