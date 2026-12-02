"""Review log domain entities."""

from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum
from uuid import UUID

from spaced_repetitions.domain.card import CardSchedule, CardState


class Rating(IntEnum):
    """User recall rating submitted during card review."""

    AGAIN = 1
    HARD = 2
    GOOD = 3
    EASY = 4


@dataclass(frozen=True, slots=True)
class ReviewOutcome:
    """Updated card schedule and computed interval produced by a scheduler."""

    schedule: CardSchedule
    scheduled_days: int


@dataclass(frozen=True, slots=True)
class ReviewLog:
    """Immutable audit record of a single card review."""

    id: UUID
    card_id: UUID
    rating: Rating
    reviewed_at: datetime
    state_before: CardState
    stability_before: float | None
    difficulty_before: float | None
    scheduled_days: int
    review_duration_ms: int | None = None


@dataclass(frozen=True, slots=True)
class ForgettingCurvePoint:
    """Single point on a card's FSRS forgetting curve."""

    day_offset: float
    timestamp: datetime
    retrievability: float


@dataclass(frozen=True, slots=True)
class ForgettingCurve:
    """Current FSRS forgetting curve and memory parameters for one card."""

    card_id: UUID
    stability: float | None
    difficulty: float | None
    desired_retention: float
    current_retrievability: float | None
    elapsed_days: float | None
    due_offset_days: float | None
    due_in_days: float | None
    horizon_days: float
    points: tuple[ForgettingCurvePoint, ...]
