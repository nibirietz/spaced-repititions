"""Unit tests for ReviewService."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from spaced_repetitions.domain.exceptions import NotFoundError, ValidationError
from spaced_repetitions.domain.models import CardContent, CardState, Rating
from spaced_repetitions.domain.scheduler import FsrsScheduler
from spaced_repetitions.service.cards import CardService, CreateCardCommand
from spaced_repetitions.service.decks import DeckService
from spaced_repetitions.service.review import ReviewService
from tests.unit.service.fakes import FakeUnitOfWorkFactory, InMemoryCardStorage

BASE_TIME = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _make_services() -> tuple[
    DeckService,
    CardService,
    ReviewService,
    FakeUnitOfWorkFactory,
    InMemoryCardStorage,
]:
    uow_factory = FakeUnitOfWorkFactory()
    storage = InMemoryCardStorage()
    scheduler = FsrsScheduler(enable_fuzzing=False)
    deck_service = DeckService(uow_factory, storage)
    card_service = CardService(uow_factory, storage, scheduler)
    review_service = ReviewService(uow_factory, storage, scheduler)
    return deck_service, card_service, review_service, uow_factory, storage


async def test_get_next_card_returns_earliest_due_with_markdown() -> None:
    """Next card returns the earliest due card with front/back loaded."""
    deck_service, card_service, review_service, _, _ = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)

    later_card = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Later",
            front="Later Q",
            back="Later A",
        ),
        now=BASE_TIME + timedelta(minutes=5),
    )
    earlier_card = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Earlier",
            front="Earlier Q",
            back="Earlier A",
        ),
        now=BASE_TIME,
    )

    next_card = await review_service.get_next_card(
        deck.id,
        now=BASE_TIME + timedelta(minutes=10),
    )

    assert next_card is not None
    assert next_card.record.id == earlier_card.record.id
    assert next_card.sides == CardContent(front="Earlier Q", back="Earlier A")
    assert later_card.record.id != next_card.record.id


async def test_get_next_card_returns_none_when_no_due_cards() -> None:
    """When all cards are scheduled in the future, get_next_card returns None."""
    deck_service, card_service, review_service, _, _ = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    card = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Future",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )
    await review_service.review_card(card.record.id, Rating.EASY, now=BASE_TIME)

    next_card = await review_service.get_next_card(
        deck.id,
        now=BASE_TIME + timedelta(hours=1),
    )

    assert next_card is None


async def test_get_next_card_missing_deck_raises_not_found() -> None:
    """Requesting the next card for a missing deck raises NotFoundError."""
    _, _, review_service, _, _ = _make_services()

    with pytest.raises(NotFoundError):
        await review_service.get_next_card(uuid4(), now=BASE_TIME)


async def test_review_card_reschedules_and_records_log() -> None:
    """Reviewing updates card FSRS schedule and appends a ReviewLog."""
    deck_service, card_service, review_service, _, _ = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="FSRS",
            front="What is FSRS?",
            back="Free Spaced Repetition Scheduler",
        ),
        now=BASE_TIME,
    )

    submission = await review_service.review_card(
        created.record.id,
        Rating.EASY,
        review_duration_ms=2500,
        now=BASE_TIME,
    )

    assert submission.card.schedule.state is CardState.REVIEW
    assert submission.card.schedule.reps == 1
    assert submission.card.schedule.lapses == 0
    assert submission.card.schedule.due_at > BASE_TIME
    assert submission.card.updated_at == BASE_TIME

    assert submission.review_log.card_id == created.record.id
    assert submission.review_log.rating is Rating.EASY
    assert submission.review_log.reviewed_at == BASE_TIME
    assert submission.review_log.state_before is CardState.LEARNING
    assert submission.review_log.stability_before is None
    assert submission.review_log.difficulty_before is None
    assert submission.review_log.scheduled_days >= 1
    assert submission.review_log.review_duration_ms == 2500

    history = await review_service.get_review_history(created.record.id)
    assert history == [submission.review_log]


async def test_review_card_rolls_back_schedule_on_log_failure() -> None:
    """If saving ReviewLog fails, the card schedule update is rolled back."""
    deck_service, card_service, review_service, uow_factory, _ = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Atomic",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )
    uow_factory.state.review_create_error = RuntimeError("log write failed")

    with pytest.raises(RuntimeError, match="log write failed"):
        await review_service.review_card(
            created.record.id,
            Rating.EASY,
            now=BASE_TIME,
        )

    stored_card = uow_factory.state.cards[created.record.id]
    assert stored_card == created.record
    assert uow_factory.state.reviews == []


async def test_review_card_validation_and_missing_card() -> None:
    """Negative review duration and missing cards raise expected errors."""
    _, _, review_service, _, _ = _make_services()

    with pytest.raises(ValidationError):
        await review_service.review_card(
            uuid4(),
            Rating.GOOD,
            review_duration_ms=-1,
            now=BASE_TIME,
        )

    with pytest.raises(NotFoundError):
        await review_service.review_card(uuid4(), Rating.GOOD, now=BASE_TIME)


async def test_get_review_history_returns_newest_first() -> None:
    """Review history is ordered newest-first and captures before-snapshots."""
    deck_service, card_service, review_service, _, _ = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="History",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )

    first = await review_service.review_card(
        created.record.id,
        Rating.EASY,
        now=BASE_TIME,
    )
    second_time = first.card.schedule.due_at
    second = await review_service.review_card(
        created.record.id,
        Rating.AGAIN,
        review_duration_ms=4200,
        now=second_time,
    )

    history = await review_service.get_review_history(created.record.id)

    assert [log.id for log in history] == [
        second.review_log.id,
        first.review_log.id,
    ]
    assert history[0].state_before is CardState.REVIEW
    assert history[0].stability_before == first.card.schedule.stability
    assert history[0].difficulty_before == first.card.schedule.difficulty
    assert second.card.schedule.lapses == 1


async def test_get_review_history_missing_card_raises_not_found() -> None:
    """Requesting review history for a missing card raises NotFoundError."""
    _, _, review_service, _, _ = _make_services()

    with pytest.raises(NotFoundError):
        await review_service.get_review_history(uuid4())


async def test_get_forgetting_curve_new_reviewed_and_errors() -> None:
    """Forgetting curve handles new cards, reviewed cards, and error cases."""
    deck_service, card_service, review_service, _, _ = _make_services()
    deck = await deck_service.create_deck("Python", now=BASE_TIME)
    created = await card_service.create_card(
        CreateCardCommand(
            deck_id=deck.id,
            name="Curve Card",
            front="Q",
            back="A",
        ),
        now=BASE_TIME,
    )

    new_curve = await review_service.get_forgetting_curve(
        created.record.id,
        now=BASE_TIME,
    )
    assert new_curve.points == ()
    assert new_curve.current_retrievability is None
    assert new_curve.desired_retention == 0.9

    await review_service.review_card(
        created.record.id,
        Rating.EASY,
        now=BASE_TIME,
    )
    later = BASE_TIME + timedelta(days=3)
    curve = await review_service.get_forgetting_curve(
        created.record.id,
        points_count=20,
        now=later,
    )

    assert len(curve.points) == 20
    assert curve.points[0].day_offset == 0.0
    assert curve.points[0].retrievability == pytest.approx(1.0)
    assert curve.points[-1].retrievability < curve.points[0].retrievability
    assert curve.elapsed_days == pytest.approx(3.0)
    assert curve.current_retrievability is not None
    assert curve.due_offset_days is not None
    assert curve.due_in_days is not None
    assert curve.horizon_days > curve.due_offset_days

    with pytest.raises(ValidationError):
        await review_service.get_forgetting_curve(
            created.record.id,
            points_count=1,
            now=later,
        )

    with pytest.raises(NotFoundError):
        await review_service.get_forgetting_curve(uuid4(), now=later)
