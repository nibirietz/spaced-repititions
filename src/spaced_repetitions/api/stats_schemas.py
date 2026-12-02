"""Pydantic v2 response schemas for statistics endpoints."""

from datetime import date
from typing import Self

from pydantic import BaseModel

from spaced_repetitions.domain.stats import (
    CardMaturityBreakdown,
    DailyCount,
    RatingBreakdown,
    StatsOverview,
)


class DailyCountResponse(BaseModel):
    """Single day bucket in a time-series chart."""

    day: date
    count: int

    @classmethod
    def from_domain(cls, entry: DailyCount) -> Self:
        """Build a DTO from a domain ``DailyCount``."""
        return cls(day=entry.day, count=entry.count)


class RatingBreakdownResponse(BaseModel):
    """Counts of submitted ratings."""

    again: int
    hard: int
    good: int
    easy: int

    @classmethod
    def from_domain(cls, ratings: RatingBreakdown) -> Self:
        """Build a DTO from a domain ``RatingBreakdown``."""
        return cls(
            again=ratings.again,
            hard=ratings.hard,
            good=ratings.good,
            easy=ratings.easy,
        )


class CardMaturityResponse(BaseModel):
    """Counts of cards by FSRS learning/maturity stage."""

    new: int
    learning: int
    young: int
    mature: int
    relearning: int

    @classmethod
    def from_domain(cls, maturity: CardMaturityBreakdown) -> Self:
        """Build a DTO from a domain ``CardMaturityBreakdown``."""
        return cls(
            new=maturity.new,
            learning=maturity.learning,
            young=maturity.young,
            mature=maturity.mature,
            relearning=maturity.relearning,
        )


class StatsOverviewResponse(BaseModel):
    """Full statistics payload for the frontend charts dashboard."""

    days: int
    forecast_days: int
    total_cards: int
    due_now: int
    reviews_in_period: int
    reviews_today: int
    current_streak_days: int
    retention_rate: float | None
    average_duration_ms: int | None
    daily_reviews: list[DailyCountResponse]
    forecast: list[DailyCountResponse]
    ratings: RatingBreakdownResponse
    maturity: CardMaturityResponse

    @classmethod
    def from_domain(cls, overview: StatsOverview) -> Self:
        """Build a DTO from a domain ``StatsOverview``."""
        return cls(
            days=overview.days,
            forecast_days=overview.forecast_days,
            total_cards=overview.total_cards,
            due_now=overview.due_now,
            reviews_in_period=overview.reviews_in_period,
            reviews_today=overview.reviews_today,
            current_streak_days=overview.current_streak_days,
            retention_rate=overview.retention_rate,
            average_duration_ms=overview.average_duration_ms,
            daily_reviews=[
                DailyCountResponse.from_domain(entry)
                for entry in overview.daily_reviews
            ],
            forecast=[
                DailyCountResponse.from_domain(entry)
                for entry in overview.forecast
            ],
            ratings=RatingBreakdownResponse.from_domain(overview.ratings),
            maturity=CardMaturityResponse.from_domain(overview.maturity),
        )
