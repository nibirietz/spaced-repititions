"""Unit tests for StatsService analytics calculations."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from spaced_repetitions.domain.exceptions import NotFoundError, ValidationError
from spaced_repetitions.domain.models import (
    CardRecord,
    CardSchedule,
    CardState,
    Rating,
    ReviewLog,
)
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.service.cards import CardService, CreateCardCommand
from spaced_repetitions.service.decks import DeckService
from spaced_repetitions.service.review import ReviewService
from spaced_repetitions.service.stats import StatsService
from tests.unit.service.fakes import FakeUnitOfWorkFactory, InMemoryCardStorage

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)


def _make_services() -> tuple[
    DeckService,
    CardService,
    ReviewService,
    StatsService,
    FakeUnitOfWorkFactory,
]:
    uow_factory = FakeUnitOfWorkFactory()
    storage = InMemoryCardStorage()
    scheduler = FsrsScheduler(enable_fuzzing=False)
    return (
        DeckService(uow_factory, storage),
        CardService(uow_factory, storage, scheduler),
        ReviewService(uow_factory, storage, scheduler),
        StatsService(uow_factory),
        uow_factory,
    )


async def test_stats_overview_on_empty_store() -> None:
    """Empty store produces zeroed series of exact requested lengths."""
    _, _, _, stats_service, _ = _make_services()

    overview = await stats_service.get_overview(
        days=14,
        forecast_days=7,
        now=NOW,
    )

    assert overview.total_cards == 0
    assert overview.due_now == 0
    assert overview.reviews_in_period == 0
    assert overview.reviews_today == 0
    assert overview.current_streak_days == 0
    assert overview.retention_rate is None
    assert overview.average_duration_ms is None
    assert len(overview.daily_reviews) == 14
    assert len(overview.forecast) == 7
    assert overview.daily_reviews[-1].day == date(2026, 6, 15)
    assert overview.forecast[0].day == date(2026, 6, 15)


async def test_stats_streak_retention_maturity_and_forecast() -> None:
    """StatsService aggregates streak, retention, ratings, maturity, and forecast."""
    deck_service, card_service, _, stats_service, uow_factory = _make_services()
    deck = await deck_service.create_deck("Python", now=NOW - timedelta(days=10))
    other_deck = await deck_service.create_deck("SQL", now=NOW - timedelta(days=10))

    # 1. New card (overdue -> clamped into today's forecast bucket)
    await card_service.create_card(
        CreateCardCommand(deck_id=deck.id, name="New", front="Q", back="A"),
        now=NOW - timedelta(days=2),
    )

    # 2. Mature card due in 3 days
    mature_id = uuid4()
    uow_factory.state.cards[mature_id] = CardRecord(
        id=mature_id,
        deck_id=deck.id,
        name="Mature",
        file_path=f"{deck.id}/{mature_id}.md",
        tags=(),
        schedule=CardSchedule(
            state=CardState.REVIEW,
            step=None,
            stability=35.0,
            difficulty=4.0,
            due_at=NOW + timedelta(days=3),
            last_review_at=NOW,
            reps=5,
            lapses=0,
        ),
        created_at=NOW - timedelta(days=30),
        updated_at=NOW,
    )

    # 3. Young card in other deck (should be excluded when filtering by deck.id)
    other_id = uuid4()
    uow_factory.state.cards[other_id] = CardRecord(
        id=other_id,
        deck_id=other_deck.id,
        name="Other Young",
        file_path=f"{other_deck.id}/{other_id}.md",
        tags=(),
        schedule=CardSchedule(
            state=CardState.REVIEW,
            step=None,
            stability=8.0,
            difficulty=5.0,
            due_at=NOW + timedelta(days=1),
            last_review_at=NOW,
            reps=2,
            lapses=0,
        ),
        created_at=NOW - timedelta(days=5),
        updated_at=NOW,
    )

    # 3-day streak ending today: 2 days ago (GOOD), yesterday (AGAIN), today (EASY)
    uow_factory.state.reviews.extend(
        [
            ReviewLog(
                id=uuid4(),
                card_id=mature_id,
                rating=Rating.GOOD,
                reviewed_at=NOW - timedelta(days=2),
                state_before=CardState.REVIEW,
                stability_before=20.0,
                difficulty_before=4.0,
                scheduled_days=25,
                review_duration_ms=2000,
            ),
            ReviewLog(
                id=uuid4(),
                card_id=mature_id,
                rating=Rating.AGAIN,
                reviewed_at=NOW - timedelta(days=1),
                state_before=CardState.REVIEW,
                stability_before=25.0,
                difficulty_before=4.0,
                scheduled_days=0,
                review_duration_ms=4000,
            ),
            ReviewLog(
                id=uuid4(),
                card_id=mature_id,
                rating=Rating.EASY,
                reviewed_at=NOW,
                state_before=CardState.REVIEW,
                stability_before=10.0,
                difficulty_before=5.0,
                scheduled_days=35,
                review_duration_ms=3000,
            ),
        ],
    )

    scoped = await stats_service.get_overview(
        deck_id=deck.id,
        days=7,
        forecast_days=5,
        now=NOW,
    )

    assert scoped.total_cards == 2
    assert scoped.due_now == 1
    assert scoped.reviews_in_period == 3
    assert scoped.reviews_today == 1
    assert scoped.current_streak_days == 3
    assert scoped.retention_rate == round(2 / 3, 4)
    assert scoped.average_duration_ms == 3000
    assert scoped.ratings.again == 1
    assert scoped.ratings.good == 1
    assert scoped.ratings.easy == 1
    assert scoped.maturity.new == 1
    assert scoped.maturity.mature == 1
    assert scoped.maturity.young == 0
    assert scoped.forecast[0].count == 1
    assert scoped.forecast[3].count == 1

    global_stats = await stats_service.get_overview(days=7, now=NOW)
    assert global_stats.total_cards == 3
    assert global_stats.maturity.young == 1


async def test_stats_validation_and_missing_deck() -> None:
    """Invalid window sizes and unknown deck IDs raise domain errors."""
    _, _, _, stats_service, _ = _make_services()

    with pytest.raises(ValidationError):
        await stats_service.get_overview(days=0, now=NOW)

    with pytest.raises(ValidationError):
        await stats_service.get_overview(forecast_days=120, now=NOW)

    with pytest.raises(NotFoundError):
        await stats_service.get_overview(deck_id=uuid4(), now=NOW)
