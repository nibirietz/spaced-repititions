"""Pydantic v2 request and response schemas for FSRS review endpoints."""

from datetime import datetime
from typing import Final, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from spaced_repetitions.api.card_schemas import CardSummaryResponse
from spaced_repetitions.domain.card import CardState
from spaced_repetitions.domain.review import (
    ForgettingCurve,
    ForgettingCurvePoint,
    Rating,
    ReviewLog,
)
from spaced_repetitions.service.review import ReviewSubmission

MIN_DURATION_MS: Final[int] = 0


class ReviewCreateRequest(BaseModel):
    """Payload for submitting a card review rating."""

    model_config = ConfigDict(extra="forbid")

    rating: Rating
    review_duration_ms: int | None = Field(default=None, ge=MIN_DURATION_MS)


class ReviewLogResponse(BaseModel):
    """Serialized historical review entry."""

    id: UUID
    card_id: UUID
    rating: Rating
    reviewed_at: datetime
    state_before: CardState
    stability_before: float | None
    difficulty_before: float | None
    scheduled_days: int
    review_duration_ms: int | None

    @classmethod
    def from_domain(cls, review_log: ReviewLog) -> Self:
        """Build a response DTO from a domain ``ReviewLog``."""
        return cls(
            id=review_log.id,
            card_id=review_log.card_id,
            rating=review_log.rating,
            reviewed_at=review_log.reviewed_at,
            state_before=review_log.state_before,
            stability_before=review_log.stability_before,
            difficulty_before=review_log.difficulty_before,
            scheduled_days=review_log.scheduled_days,
            review_duration_ms=review_log.review_duration_ms,
        )


class ReviewResultResponse(BaseModel):
    """Combined response containing updated card schedule and saved log."""

    card: CardSummaryResponse
    review_log: ReviewLogResponse

    @classmethod
    def from_submission(cls, submission: ReviewSubmission) -> Self:
        """Build a response DTO from a ``ReviewSubmission``."""
        return cls(
            card=CardSummaryResponse.from_record(submission.card),
            review_log=ReviewLogResponse.from_domain(submission.review_log),
        )


class ForgettingCurvePointResponse(BaseModel):
    """Single point on the FSRS forgetting curve."""

    day_offset: float
    timestamp: datetime
    retrievability: float

    @classmethod
    def from_domain(cls, point: ForgettingCurvePoint) -> Self:
        """Build a DTO from a domain ``ForgettingCurvePoint``."""
        return cls(
            day_offset=point.day_offset,
            timestamp=point.timestamp,
            retrievability=point.retrievability,
        )


class ForgettingCurveResponse(BaseModel):
    """Current FSRS forgetting curve and DSR metrics for one card."""

    card_id: UUID
    stability: float | None
    difficulty: float | None
    desired_retention: float
    current_retrievability: float | None
    elapsed_days: float | None
    due_offset_days: float | None
    due_in_days: float | None
    horizon_days: float
    points: list[ForgettingCurvePointResponse]

    @classmethod
    def from_domain(cls, curve: ForgettingCurve) -> Self:
        """Build a DTO from a domain ``ForgettingCurve``."""
        return cls(
            card_id=curve.card_id,
            stability=curve.stability,
            difficulty=curve.difficulty,
            desired_retention=curve.desired_retention,
            current_retrievability=curve.current_retrievability,
            elapsed_days=curve.elapsed_days,
            due_offset_days=curve.due_offset_days,
            due_in_days=curve.due_in_days,
            horizon_days=curve.horizon_days,
            points=[
                ForgettingCurvePointResponse.from_domain(point)
                for point in curve.points
            ],
        )
