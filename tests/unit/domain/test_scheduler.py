"""Unit tests for FsrsScheduler."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from spaced_repetitions.domain.exceptions import ValidationError
from spaced_repetitions.domain.models import CardSchedule, CardState, Rating
from spaced_repetitions.domain.scheduler import FsrsScheduler

BASE_TIME = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)


def _make_deterministic_scheduler(
    *,
    desired_retention: float = 0.9,
    maximum_interval: int = 36500,
) -> FsrsScheduler:
    return FsrsScheduler(
        desired_retention=desired_retention,
        maximum_interval=maximum_interval,
        enable_fuzzing=False,
    )


def _graduate_card_to_review(
    scheduler: FsrsScheduler,
    start_at: datetime,
) -> CardSchedule:
    initial = scheduler.create_initial_schedule(start_at)
    outcome = scheduler.review(initial, Rating.EASY, start_at)
    assert outcome.schedule.state is CardState.REVIEW
    return outcome.schedule


def test_create_initial_schedule_defaults_and_utc_normalization() -> None:
    """New cards start in LEARNING at step 0 with UTC-normalized due_at."""
    scheduler = _make_deterministic_scheduler()
    plus_three = timezone(timedelta(hours=3))
    local_now = datetime(2026, 6, 1, 15, 0, tzinfo=plus_three)

    schedule = scheduler.create_initial_schedule(local_now)

    assert schedule == CardSchedule(
        state=CardState.LEARNING,
        step=0,
        stability=None,
        difficulty=None,
        due_at=BASE_TIME,
        last_review_at=None,
        reps=0,
        lapses=0,
    )
    assert schedule.due_at.tzinfo == UTC


def test_new_card_all_ratings_and_interval_ordering() -> None:
    """All four ratings populate FSRS fields with monotonically ordered dues."""
    scheduler = _make_deterministic_scheduler()
    initial = scheduler.create_initial_schedule(BASE_TIME)

    outcomes = {
        rating: scheduler.review(initial, rating, BASE_TIME)
        for rating in Rating
    }

    for outcome in outcomes.values():
        assert outcome.schedule.reps == 1
        assert outcome.schedule.lapses == 0
        assert outcome.schedule.last_review_at == BASE_TIME
        assert outcome.schedule.stability is not None
        assert outcome.schedule.stability > 0
        assert outcome.schedule.difficulty is not None
        assert outcome.schedule.due_at > BASE_TIME
        assert outcome.scheduled_days >= 0

    assert outcomes[Rating.AGAIN].schedule.state is CardState.LEARNING
    assert outcomes[Rating.HARD].schedule.state is CardState.LEARNING
    assert outcomes[Rating.GOOD].schedule.state is CardState.LEARNING
    assert outcomes[Rating.EASY].schedule.state is CardState.REVIEW
    assert outcomes[Rating.EASY].schedule.step is None
    assert outcomes[Rating.EASY].scheduled_days >= 1

    assert (
        outcomes[Rating.AGAIN].schedule.due_at
        < outcomes[Rating.HARD].schedule.due_at
        < outcomes[Rating.GOOD].schedule.due_at
        < outcomes[Rating.EASY].schedule.due_at
    )


def test_review_card_all_ratings() -> None:
    """Reviewing a graduated card handles all ratings and increments lapses."""
    scheduler = _make_deterministic_scheduler()
    review_schedule = _graduate_card_to_review(scheduler, BASE_TIME)
    review_time = review_schedule.due_at

    again_outcome = scheduler.review(review_schedule, Rating.AGAIN, review_time)
    hard_outcome = scheduler.review(review_schedule, Rating.HARD, review_time)
    good_outcome = scheduler.review(review_schedule, Rating.GOOD, review_time)
    easy_outcome = scheduler.review(review_schedule, Rating.EASY, review_time)

    assert again_outcome.schedule.state is CardState.RELEARNING
    assert again_outcome.schedule.step == 0
    assert again_outcome.schedule.lapses == 1
    assert again_outcome.schedule.reps == review_schedule.reps + 1
    assert again_outcome.scheduled_days == 0

    for passed in (hard_outcome, good_outcome, easy_outcome):
        assert passed.schedule.state is CardState.REVIEW
        assert passed.schedule.step is None
        assert passed.schedule.lapses == 0
        assert passed.schedule.reps == review_schedule.reps + 1
        assert passed.scheduled_days >= 1

    assert (
        again_outcome.schedule.due_at
        < hard_outcome.schedule.due_at
        < good_outcome.schedule.due_at
        < easy_outcome.schedule.due_at
    )


def test_intervals_and_stability_grow_across_successful_reviews() -> None:
    """Repeated GOOD ratings graduate a card and grow intervals and stability."""
    scheduler = _make_deterministic_scheduler()
    schedule = scheduler.create_initial_schedule(BASE_TIME)

    # First GOOD moves through learning steps; second GOOD graduates to REVIEW.
    first = scheduler.review(schedule, Rating.GOOD, BASE_TIME)
    assert first.schedule.state is CardState.LEARNING

    second = scheduler.review(
        first.schedule,
        Rating.GOOD,
        first.schedule.due_at,
    )
    assert second.schedule.state is CardState.REVIEW
    assert second.scheduled_days >= 1

    previous_days = second.scheduled_days
    previous_stability = second.schedule.stability
    assert previous_stability is not None
    current = second.schedule

    for _ in range(3):
        outcome = scheduler.review(current, Rating.GOOD, current.due_at)
        assert outcome.schedule.state is CardState.REVIEW
        assert outcome.schedule.lapses == 0
        assert outcome.schedule.reps == current.reps + 1
        assert outcome.scheduled_days > previous_days
        assert outcome.schedule.stability is not None
        assert outcome.schedule.stability > previous_stability
        previous_days = outcome.scheduled_days
        previous_stability = outcome.schedule.stability
        current = outcome.schedule


def test_lapse_and_recovery_from_relearning() -> None:
    """A lapse enters RELEARNING, increments lapses, then recovers to REVIEW."""
    scheduler = _make_deterministic_scheduler()
    review_schedule = _graduate_card_to_review(scheduler, BASE_TIME)
    # Build up a longer interval first.
    long_outcome = scheduler.review(
        review_schedule,
        Rating.GOOD,
        review_schedule.due_at,
    )
    assert long_outcome.scheduled_days > 10

    lapse_time = long_outcome.schedule.due_at
    lapsed = scheduler.review(long_outcome.schedule, Rating.AGAIN, lapse_time)
    assert lapsed.schedule.state is CardState.RELEARNING
    assert lapsed.schedule.lapses == 1
    assert lapsed.scheduled_days == 0
    assert lapsed.schedule.stability is not None
    assert long_outcome.schedule.stability is not None
    assert lapsed.schedule.stability < long_outcome.schedule.stability

    recovered = scheduler.review(
        lapsed.schedule,
        Rating.GOOD,
        lapsed.schedule.due_at,
    )
    assert recovered.schedule.state is CardState.REVIEW
    assert recovered.schedule.step is None
    assert recovered.schedule.lapses == 1
    assert recovered.schedule.reps == lapsed.schedule.reps + 1
    assert 1 <= recovered.scheduled_days < long_outcome.scheduled_days


def test_review_is_deterministic_for_fixed_now() -> None:
    """Two schedulers without fuzzing yield identical outcomes for the same now."""
    first_scheduler = _make_deterministic_scheduler()
    second_scheduler = _make_deterministic_scheduler()
    initial = first_scheduler.create_initial_schedule(BASE_TIME)

    first_outcome = first_scheduler.review(initial, Rating.GOOD, BASE_TIME)
    second_outcome = second_scheduler.review(initial, Rating.GOOD, BASE_TIME)

    assert first_outcome == second_outcome


def test_review_normalizes_non_utc_timezone() -> None:
    """Timezone-aware non-UTC timestamps produce the same schedule as UTC."""
    scheduler = _make_deterministic_scheduler()
    initial = scheduler.create_initial_schedule(BASE_TIME)
    plus_three = timezone(timedelta(hours=3))
    local_time = BASE_TIME.astimezone(plus_three)

    utc_outcome = scheduler.review(initial, Rating.EASY, BASE_TIME)
    local_outcome = scheduler.review(initial, Rating.EASY, local_time)

    assert local_outcome == utc_outcome
    assert local_outcome.schedule.due_at.tzinfo == UTC
    assert local_outcome.schedule.last_review_at == BASE_TIME


def test_maximum_interval_cap_is_respected() -> None:
    """Computed intervals never exceed the configured maximum_interval."""
    max_days = 10
    scheduler = _make_deterministic_scheduler(maximum_interval=max_days)
    schedule = _graduate_card_to_review(scheduler, BASE_TIME)

    for _ in range(4):
        outcome = scheduler.review(schedule, Rating.EASY, schedule.due_at)
        assert outcome.scheduled_days <= max_days
        schedule = outcome.schedule


@pytest.mark.parametrize(
    ("desired_retention", "maximum_interval"),
    [
        (0.0, 36500),
        (1.0, 36500),
        (-0.5, 36500),
        (1.2, 36500),
        (0.9, 0),
        (0.9, -10),
    ],
)
def test_invalid_scheduler_settings_raise_validation_error(
    desired_retention: float,
    maximum_interval: int,
) -> None:
    """Out-of-range FSRS settings fail fast with ValidationError."""
    with pytest.raises(ValidationError):
        FsrsScheduler(
            desired_retention=desired_retention,
            maximum_interval=maximum_interval,
        )


def test_naive_timestamps_raise_validation_error() -> None:
    """Naive datetimes are rejected across initial schedule and reviews."""
    scheduler = _make_deterministic_scheduler()
    naive_now = datetime(2026, 6, 1, 12, 0)
    valid_schedule = scheduler.create_initial_schedule(BASE_TIME)

    with pytest.raises(ValidationError):
        scheduler.create_initial_schedule(naive_now)

    with pytest.raises(ValidationError):
        scheduler.review(valid_schedule, Rating.GOOD, naive_now)

    naive_due_schedule = CardSchedule(
        state=CardState.LEARNING,
        step=0,
        stability=None,
        difficulty=None,
        due_at=naive_now,
        last_review_at=None,
    )
    with pytest.raises(ValidationError):
        scheduler.review(naive_due_schedule, Rating.GOOD, BASE_TIME)

    naive_last_review_schedule = CardSchedule(
        state=CardState.REVIEW,
        step=None,
        stability=5.0,
        difficulty=5.0,
        due_at=BASE_TIME,
        last_review_at=naive_now,
        reps=1,
    )
    with pytest.raises(ValidationError):
        scheduler.review(naive_last_review_schedule, Rating.GOOD, BASE_TIME)


@pytest.mark.parametrize(
    ("reps", "lapses"),
    [
        (-1, 0),
        (0, -1),
    ],
)
def test_negative_counters_raise_validation_error(
    reps: int,
    lapses: int,
) -> None:
    """Negative reps or lapses counters are rejected with ValidationError."""
    scheduler = _make_deterministic_scheduler()
    invalid_schedule = CardSchedule(
        state=CardState.LEARNING,
        step=0,
        stability=None,
        difficulty=None,
        due_at=BASE_TIME,
        last_review_at=None,
        reps=reps,
        lapses=lapses,
    )

    with pytest.raises(ValidationError):
        scheduler.review(invalid_schedule, Rating.GOOD, BASE_TIME)


def test_get_retrievability_for_new_and_reviewed_cards() -> None:
    """Retrievability is None for new cards and decays monotonically after review."""
    scheduler = _make_deterministic_scheduler(desired_retention=0.9)
    assert scheduler.desired_retention == 0.9

    initial = scheduler.create_initial_schedule(BASE_TIME)
    assert scheduler.get_retrievability(initial, BASE_TIME) is None

    reviewed = scheduler.review(initial, Rating.EASY, BASE_TIME).schedule
    at_review = scheduler.get_retrievability(reviewed, BASE_TIME)
    at_due = scheduler.get_retrievability(reviewed, reviewed.due_at)
    at_late = scheduler.get_retrievability(
        reviewed,
        reviewed.due_at + timedelta(days=30),
    )

    assert at_review is not None
    assert at_review == pytest.approx(1.0)
    assert at_due is not None
    assert at_late is not None
    assert 0.85 <= at_due <= 0.95
    assert at_late < at_due < at_review

    with pytest.raises(ValidationError):
        scheduler.get_retrievability(reviewed, datetime(2026, 6, 2, 12, 0))
