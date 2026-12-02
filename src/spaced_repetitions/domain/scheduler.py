"""FSRS spaced repetition scheduler built on top of ``py-fsrs``."""

from collections.abc import Mapping
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Final

import fsrs

from spaced_repetitions.domain.exceptions import ValidationError
from spaced_repetitions.domain.models import (
    CardSchedule,
    CardState,
    Rating,
    ReviewOutcome,
)

DEFAULT_DESIRED_RETENTION: Final[float] = 0.9
DEFAULT_MAXIMUM_INTERVAL: Final[int] = 36500
MIN_DESIRED_RETENTION: Final[int] = 0
MAX_DESIRED_RETENTION: Final[int] = 1
MIN_MAXIMUM_INTERVAL: Final[int] = 1
INITIAL_STEP: Final[int] = 0
MIN_COUNTER: Final[int] = 0
COUNTER_INCREMENT: Final[int] = 1

DOMAIN_TO_FSRS_STATE: Final[Mapping[CardState, fsrs.State]] = MappingProxyType(
    {
        CardState.LEARNING: fsrs.State.Learning,
        CardState.REVIEW: fsrs.State.Review,
        CardState.RELEARNING: fsrs.State.Relearning,
    },
)

FSRS_TO_DOMAIN_STATE: Final[Mapping[fsrs.State, CardState]] = MappingProxyType(
    {
        fsrs.State.Learning: CardState.LEARNING,
        fsrs.State.Review: CardState.REVIEW,
        fsrs.State.Relearning: CardState.RELEARNING,
    },
)

DOMAIN_TO_FSRS_RATING: Final[Mapping[Rating, fsrs.Rating]] = MappingProxyType(
    {
        Rating.AGAIN: fsrs.Rating.Again,
        Rating.HARD: fsrs.Rating.Hard,
        Rating.GOOD: fsrs.Rating.Good,
        Rating.EASY: fsrs.Rating.Easy,
    },
)


def _ensure_utc(timestamp: datetime, field_name: str) -> datetime:
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValidationError(f"{field_name} must be timezone-aware")
    return timestamp.astimezone(UTC)


def _validate_scheduler_settings(
    desired_retention: float,
    maximum_interval: int,
) -> None:
    is_valid_retention = (
        MIN_DESIRED_RETENTION < desired_retention < MAX_DESIRED_RETENTION
    )
    if not is_valid_retention:
        raise ValidationError(
            "desired_retention must be strictly between 0 and 1",
        )
    if maximum_interval < MIN_MAXIMUM_INTERVAL:
        raise ValidationError("maximum_interval must be at least 1 day")


def _to_fsrs_card(schedule: CardSchedule) -> fsrs.Card:
    if schedule.reps < MIN_COUNTER or schedule.lapses < MIN_COUNTER:
        raise ValidationError("schedule counters must be non-negative")
    due_utc = _ensure_utc(schedule.due_at, "schedule.due_at")
    last_review_utc = (
        None
        if schedule.last_review_at is None
        else _ensure_utc(schedule.last_review_at, "schedule.last_review_at")
    )
    return fsrs.Card(
        state=DOMAIN_TO_FSRS_STATE[schedule.state],
        step=schedule.step,
        stability=schedule.stability,
        difficulty=schedule.difficulty,
        due=due_utc,
        last_review=last_review_utc,
    )


def _to_domain_schedule(
    updated_card: fsrs.Card,
    previous: CardSchedule,
    rating: Rating,
) -> CardSchedule:
    is_lapse = previous.state is CardState.REVIEW and rating is Rating.AGAIN
    lapse_delta = COUNTER_INCREMENT if is_lapse else MIN_COUNTER
    return CardSchedule(
        state=FSRS_TO_DOMAIN_STATE[updated_card.state],
        step=updated_card.step,
        stability=updated_card.stability,
        difficulty=updated_card.difficulty,
        due_at=updated_card.due,
        last_review_at=updated_card.last_review,
        reps=previous.reps + COUNTER_INCREMENT,
        lapses=previous.lapses + lapse_delta,
    )


class FsrsScheduler:
    """Domain scheduler wrapping ``py-fsrs`` with strict UTC normalization."""

    def __init__(
        self,
        desired_retention: float = DEFAULT_DESIRED_RETENTION,
        maximum_interval: int = DEFAULT_MAXIMUM_INTERVAL,
        *,
        enable_fuzzing: bool = True,
    ) -> None:
        """Configure the underlying ``py-fsrs`` scheduler."""
        _validate_scheduler_settings(desired_retention, maximum_interval)
        self._desired_retention = desired_retention
        self._scheduler = fsrs.Scheduler(
            desired_retention=desired_retention,
            maximum_interval=maximum_interval,
            enable_fuzzing=enable_fuzzing,
        )

    @property
    def desired_retention(self) -> float:
        """Return configured target retention probability."""
        return self._desired_retention

    def create_initial_schedule(self, now: datetime) -> CardSchedule:
        """Create the initial FSRS schedule for a newly created card."""
        utc_now = _ensure_utc(now, "now")
        return CardSchedule(
            state=CardState.LEARNING,
            step=INITIAL_STEP,
            stability=None,
            difficulty=None,
            due_at=utc_now,
            last_review_at=None,
            reps=MIN_COUNTER,
            lapses=MIN_COUNTER,
        )

    def review(
        self,
        schedule: CardSchedule,
        rating: Rating,
        now: datetime,
    ) -> ReviewOutcome:
        """Recalculate the card schedule for a review submitted at ``now``."""
        utc_now = _ensure_utc(now, "now")
        updated_card, _review_log = self._scheduler.review_card(
            _to_fsrs_card(schedule),
            DOMAIN_TO_FSRS_RATING[rating],
            review_datetime=utc_now,
        )
        next_schedule = _to_domain_schedule(updated_card, schedule, rating)
        scheduled_days = max(MIN_COUNTER, (updated_card.due - utc_now).days)
        return ReviewOutcome(
            schedule=next_schedule,
            scheduled_days=scheduled_days,
        )

    def get_retrievability(
        self,
        schedule: CardSchedule,
        at: datetime,
    ) -> float | None:
        """Compute predicted recall probability at ``at``, or None if new."""
        utc_at = _ensure_utc(at, "at")
        if schedule.stability is None or schedule.last_review_at is None:
            return None
        fsrs_card = _to_fsrs_card(schedule)
        return float(
            self._scheduler.get_card_retrievability(
                fsrs_card,
                current_datetime=utc_at,
            ),
        )
